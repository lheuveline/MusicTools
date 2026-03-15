import logging
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from tqdm import tqdm

from src.filesystem import find_files, find_empty_dirs
from src.ffmpeg import convert_wav_to_flac
from src.tagger import tag_flac, restore_tags, guess_tags, read_tags

logger = logging.getLogger(__name__)


ARTIST_SEPARATOR = " - "

# ANSI color codes
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_RED = "\033[31m"
_CYAN = "\033[36m"
_BLUE = "\033[34m"
_RESET = "\033[0m"

_ACTION_COLORS: dict[str, str] = {
    "keep": _GREEN,
    "tag": _YELLOW,
    "remove": _RED,
    "convert": _CYAN,
    "move": _BLUE,
}


@dataclass
class FileOperation:
    """A single file operation to perform during cleanup."""
    action: str          # "keep" or "remove"
    path: Path
    reason: str


@dataclass
class DuplicateGroup:
    """A group of duplicate files with a resolution plan."""
    stem: str
    keep: Path | None = None
    remove: list[Path] = field(default_factory=list)


class Collector:
    """Finds duplicate music files and prepares cleanup operations.

    Filenames are expected to follow the ``<artist> - <track_name>`` format.
    The correct location for a file is ``<base_dir>/<artist>/<filename>``.
    """

    def __init__(self, base_dir: str, extension: str | None = None,
                 backup_dir: str = "./backup",
                 converted_dir: str = "./converted",
                 full: bool = False,
                 restore_tags: bool = False,
                 genre: str | None = None) -> None:
        self.base_dir = Path(base_dir)
        self.extension = extension
        self.backup_dir = Path(backup_dir)
        self.converted_dir = Path(converted_dir)
        self.full = full
        self.restore_tags = restore_tags
        self.genre = genre
        self.duplicates: dict[str, list[Path]] = {}
        self.unique: list[Path] = []
        self.invalid_filenames: list[Path] = []
        self.groups: list[DuplicateGroup] = []
        self.operations: list[FileOperation] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def collect(self) -> "Collector":
        """Run the full pipeline: find duplicates, resolve, and plan ops."""
        result = find_files(str(self.base_dir), self.extension, all=self.full)
        self.duplicates = result.duplicates
        self.unique = result.unique
        self.invalid_filenames = self._find_invalid_filenames(result)
        self.groups = [self._resolve_group(stem, paths)
                       for stem, paths in self.duplicates.items()]
        self.operations = self._build_operations()
        return self

    # ------------------------------------------------------------------
    # Resolution logic
    # ------------------------------------------------------------------

    @staticmethod
    def parse_artist(stem: str) -> str | None:
        """Extract the artist portion from an ``artist - track`` stem."""
        if ARTIST_SEPARATOR not in stem:
            return None
        return stem.split(ARTIST_SEPARATOR, maxsplit=1)[0].strip()

    @staticmethod
    def _is_valid_filename(path: Path) -> bool:
        """Check whether the filename follows the ``<artist> - <trackname>`` format."""
        return ARTIST_SEPARATOR in path.stem

    def _find_invalid_filenames(self, result) -> list[Path]:
        """Collect all files that don't match the expected naming convention."""
        invalid: list[Path] = []
        for paths in result.duplicates.values():
            for p in paths:
                if not self._is_valid_filename(p):
                    invalid.append(p)
        for p in result.unique:
            if not self._is_valid_filename(p):
                invalid.append(p)
        return sorted(invalid)

    def _is_correctly_placed(self, path: Path) -> bool:
        """Check whether *path* sits inside an artist-named subdirectory."""
        artist = self.parse_artist(path.stem)
        if artist is None:
            return False
        return path.parent.name.lower() == artist.lower()

    def _resolve_group(self, stem: str, paths: list[Path]) -> DuplicateGroup:
        """Decide which file to keep within a duplicate group.

        Priority:
        1. The copy sitting in the correct ``<artist>/`` subdirectory.
        2. If several copies are correctly placed, keep the first one found.
        3. If none are correctly placed, keep the first path alphabetically.
        """
        correctly_placed = [p for p in paths if self._is_correctly_placed(p)]

        if correctly_placed:
            keep = sorted(correctly_placed)[0]
        else:
            keep = sorted(paths)[0]

        remove = [p for p in paths if p != keep]
        return DuplicateGroup(stem=stem, keep=keep, remove=remove)

    # ------------------------------------------------------------------
    # Operation planning
    # ------------------------------------------------------------------

    @staticmethod
    def _is_wav(path: Path) -> bool:
        return path.suffix.lower() == ".wav"

    def _needs_tagging(self, path: Path) -> bool:
        """Check whether a FLAC file has tags that would be changed."""
        if self._is_wav(path):
            return True  # will be converted; can't read tags from WAV
        try:
            current = read_tags(path)
        except Exception:
            return True
        guessed = guess_tags(path, genre=self.genre)
        if self.restore_tags:
            # restore_tags overwrites when guessed differs from current
            for key in ("artist", "title", "genre"):
                expected = guessed[key]
                if expected and current[key] != expected:
                    return True
        else:
            # tag_flac only fills missing tags, never overwrites existing ones
            for key in ("artist", "title", "genre"):
                expected = guessed[key]
                if expected and not current[key]:
                    return True
        return False

    def _build_operations(self) -> list[FileOperation]:
        """Translate resolved groups into a flat list of file operations."""
        ops: list[FileOperation] = []
        for group in self.groups:
            if group.keep:
                # If the kept file is a WAV, schedule conversion first
                if self._is_wav(group.keep):
                    flac_name = group.keep.stem + ".flac"
                    converted = self.converted_dir / flac_name
                    ops.append(FileOperation(
                        action="convert",
                        path=group.keep,
                        reason=f"convert wav to flac: {converted}",
                    ))

                if self._is_correctly_placed(group.keep):
                    if self._is_wav(group.keep):
                        # WAV was converted to FLAC in converted_dir;
                        # move the FLAC to the correct artist directory.
                        artist = self.parse_artist(group.keep.stem)
                        name = group.keep.stem + ".flac"
                        target = self.base_dir / artist / name
                        ops.append(FileOperation(
                            action="move",
                            path=group.keep,
                            reason=f"move to correct directory: {target}",
                        ))
                    else:
                        ops.append(FileOperation(
                            action="keep",
                            path=group.keep,
                            reason="correctly placed",
                        ))
                else:
                    artist = self.parse_artist(group.keep.stem)
                    if artist:
                        name = group.keep.stem + ".flac" if self._is_wav(group.keep) else group.keep.name
                        target = self.base_dir / artist / name
                        ops.append(FileOperation(
                            action="move",
                            path=group.keep,
                            reason=f"move to correct directory: {target}",
                        ))
                    else:
                        ops.append(FileOperation(
                            action="keep",
                            path=group.keep,
                            reason="cannot determine artist; kept in place",
                        ))

                # Tag any FLAC file (original or converted from WAV)
                if self._is_wav(group.keep) or group.keep.suffix.lower() == ".flac":
                    if self._needs_tagging(group.keep):
                        ops.append(FileOperation(
                            action="tag",
                            path=group.keep,
                            reason="ensure flac tags are set",
                        ))

            for path in group.remove:
                ops.append(FileOperation(
                    action="remove",
                    path=path,
                    reason=f"duplicate of '{group.stem}'",
                ))

        # In full mode, also process unique (non-duplicate) files
        if self.full:
            ops.extend(self._build_unique_operations())

        return ops

    def _build_unique_operations(self) -> list[FileOperation]:
        """Build convert, move, and tag operations for non-duplicate files."""
        ops: list[FileOperation] = []
        for path in self.unique:
            if self._is_wav(path):
                flac_name = path.stem + ".flac"
                converted = self.converted_dir / flac_name
                ops.append(FileOperation(
                    action="convert",
                    path=path,
                    reason=f"convert wav to flac: {converted}",
                ))
            if not self._is_correctly_placed(path) or self._is_wav(path):
                artist = self.parse_artist(path.stem)
                if artist:
                    name = path.stem + ".flac" if self._is_wav(path) else path.name
                    target = self.base_dir / artist / name
                    ops.append(FileOperation(
                        action="move",
                        path=path,
                        reason=f"move to correct directory: {target}",
                    ))
            if self._is_wav(path) or path.suffix.lower() == ".flac":
                if self._needs_tagging(path):
                    ops.append(FileOperation(
                        action="tag",
                        path=path,
                        reason="ensure flac tags are set",
                    ))
        return ops

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------

    def print_plan(self) -> None:
        """Print the planned operations in a human-readable format."""
        # Show invalid filenames before the plan
        if self.invalid_filenames:
            print(f"{_YELLOW}Warning: {len(self.invalid_filenames)} file(s) do not match "
                  f"the '<artist> - <trackname>' format:{_RESET}")
            for p in self.invalid_filenames:
                print(f"  {_YELLOW}{p}{_RESET}")
            print()

        if not self.operations:
            print("No operations to perform.")
            return

        converts = [op for op in self.operations if op.action == "convert"]
        keeps = [op for op in self.operations if op.action == "keep"]
        moves = [op for op in self.operations if op.action == "move"]
        tags = [op for op in self.operations if op.action == "tag"]
        removes = [op for op in self.operations if op.action == "remove"]

        print(f"Plan: convert {len(converts)}, keep {len(keeps)}, "
              f"move {len(moves)}, tag {len(tags)}, remove {len(removes)}\n")

        # Duplicate groups
        if self.groups:
            print("--- Duplicates ---")
            for group in sorted(self.groups, key=lambda g: g.stem):
                print(f"[{group.stem}]")
                if group.keep:
                    group_ops = [o for o in self.operations if o.path == group.keep]
                    # Compute the effective final path for display
                    effective_path = group.keep
                    for op in group_ops:
                        if op.action == "move" and ": " in op.reason:
                            effective_path = Path(op.reason.split(": ", 1)[1])

                    for op in group_ops:
                        color = _ACTION_COLORS.get(op.action, "")
                        label = f"{color}{op.action.upper()}{_RESET}"
                        if op.action in ("move", "convert"):
                            detail = f" -> {op.reason.split(': ', 1)[1]}"
                        elif op.action == "tag":
                            tags = guess_tags(effective_path, genre=self.genre)
                            detail = (f"  (artist={tags['artist']}, "
                                      f"title={tags['title']}, "
                                      f"genre={tags['genre']})")
                        else:
                            detail = ""
                        display_path = effective_path if op.action == "tag" else group.keep
                        print(f"  {label:18s} {display_path}{detail}")
                for p in sorted(group.remove):
                    print(f"  {_RED}REMOVE{_RESET}  {p}")
                print()

        # Unique files (full mode)
        unique_ops = [o for o in self.operations if o.path in set(self.unique)]
        if unique_ops:
            print("--- Unique files ---")
            current_path: Path | None = None
            effective_path: Path | None = None
            for op in unique_ops:
                if op.path != current_path:
                    current_path = op.path
                    effective_path = op.path
                    # Pre-compute move destination for this file
                    file_ops = [o for o in unique_ops if o.path == current_path]
                    for fo in file_ops:
                        if fo.action == "move" and ": " in fo.reason:
                            effective_path = Path(fo.reason.split(": ", 1)[1])
                    print(f"[{op.path.stem}]")
                color = _ACTION_COLORS.get(op.action, "")
                label = f"{color}{op.action.upper()}{_RESET}"
                if op.action in ("move", "convert"):
                    detail = f" -> {op.reason.split(': ', 1)[1]}"
                elif op.action == "tag":
                    tags = guess_tags(effective_path, genre=self.genre)
                    detail = (f"  (artist={tags['artist']}, "
                              f"title={tags['title']}, "
                              f"genre={tags['genre']})")
                else:
                    detail = ""
                display_path = effective_path if op.action == "tag" else op.path
                print(f"  {label:18s} {display_path}{detail}")
            print()

    def execute(self, progress_callback=None) -> None:
        """Execute all planned operations (converts, moves, tags, and removals).

        Args:
            progress_callback: Optional callable(current, total) invoked after
                each operation to report progress.
        """
        actionable = [op for op in self.operations if op.action != "keep"]
        if not actionable:
            logger.info("Nothing to execute.")
            return

        total = len(actionable)

        # Track WAV files that have been converted so move/keep uses the FLAC path
        converted_map: dict[Path, Path] = {}
        # Track the final resting place of files for tagging
        final_path_map: dict[Path, Path] = {}

        for i, op in enumerate(tqdm(actionable, desc="Executing operations", unit="op"), 1):
            if op.action == "convert":
                self._backup_file(op.path)
                converted = self._convert_file(op)
                if converted:
                    converted_map[op.path] = converted
                    # Remove the original WAV (already backed up)
                    try:
                        op.path.unlink()
                        logger.info("Removed original WAV: %s", op.path)
                    except OSError as e:
                        logger.error("Failed to remove original WAV %s: %s", op.path, e)
            elif op.action == "move":
                actual = converted_map.get(op.path, op.path)
                if actual == op.path:
                    self._backup_file(op.path)
                moved = self._move_file(op, source_override=actual)
                if moved:
                    final_path_map[op.path] = moved
            elif op.action == "tag":
                actual = final_path_map.get(op.path,
                         converted_map.get(op.path, op.path))
                self._tag_file(actual)
            elif op.action == "remove":
                self._backup_file(op.path)
                self._remove_file(op)

            if progress_callback:
                progress_callback(i, total)

        # Clean up empty directories after all operations
        self._delete_empty_dirs()

        # Validate: re-scan and ensure no operations remain
        self._validate()

    def _validate(self) -> None:
        """Re-scan the base directory and verify the operation plan is empty."""
        logger.info("Running validation...")
        check = Collector(
            str(self.base_dir),
            extension=self.extension,
            backup_dir=str(self.backup_dir),
            converted_dir=str(self.converted_dir),
            full=self.full,
            restore_tags=self.restore_tags,
            genre=self.genre,
        ).collect()

        remaining = [op for op in check.operations if op.action != "keep"]
        if not remaining:
            print(f"\n{_GREEN}Validation passed: no pending operations.{_RESET}")
        else:
            print(f"\n{_RED}Validation failed: {len(remaining)} operation(s) still pending:{_RESET}")
            for op in remaining:
                color = _ACTION_COLORS.get(op.action, "")
                print(f"  {color}{op.action.upper()}{_RESET}  {op.path}  ({op.reason})")

    def _backup_file(self, path: Path) -> None:
        """Copy a file into the backup directory, preserving its relative structure."""
        try:
            relative = path.relative_to(self.base_dir)
        except ValueError:
            relative = Path(path.name)
        dest = self.backup_dir / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(path, dest)
            logger.info("Backed up: %s -> %s", path, dest)
        except OSError as e:
            logger.error("Failed to back up %s: %s", path, e)

    def _convert_file(self, op: FileOperation) -> Path | None:
        """Convert a WAV file to FLAC in the converted directory."""
        flac_name = op.path.stem + ".flac"
        output = self.converted_dir / flac_name
        try:
            convert_wav_to_flac(op.path, output)
            logger.info("Converted: %s -> %s", op.path, output)
            return output
        except (FileNotFoundError, RuntimeError) as e:
            logger.error("Failed to convert %s: %s", op.path, e)
            return None

    def _move_file(self, op: FileOperation, source_override: Path | None = None) -> Path | None:
        """Move a file to the correct artist subdirectory."""
        source = source_override or op.path
        artist = self.parse_artist(op.path.stem)
        if artist is None:
            logger.warning("Skipped (no artist): %s", source)
            return None
        target_dir = self.base_dir / artist
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / source.name
        try:
            shutil.move(str(source), str(target))
            logger.info("Moved: %s -> %s", source, target)
            return target
        except OSError as e:
            logger.error("Failed to move %s: %s", op.path, e)
            return None

    def _tag_file(self, path: Path) -> None:
        """Apply FLAC tags to a file."""
        try:
            if self.restore_tags:
                tags = restore_tags(path, genre=self.genre)
            else:
                tags = tag_flac(path, genre=self.genre)
            logger.info("Tagged: %s  artist=%s  title=%s  genre=%s",
                        path, tags['artist'], tags['title'], tags['genre'])
        except Exception as e:
            logger.error("Failed to tag %s: %s", path, e)

    def _remove_file(self, op: FileOperation) -> None:
        """Remove a duplicate file."""
        try:
            op.path.unlink()
            logger.info("Removed: %s", op.path)
        except OSError as e:
            logger.error("Failed to remove %s: %s", op.path, e)

    def _delete_empty_dirs(self) -> None:
        """Remove all empty subdirectories under base_dir."""
        empty_dirs = find_empty_dirs(str(self.base_dir))
        if not empty_dirs:
            return
        logger.info("Removing %d empty directory(ies)", len(empty_dirs))
        for d in empty_dirs:
            try:
                d.rmdir()
                logger.info("Deleted: %s", d)
            except OSError as e:
                logger.error("Failed to delete %s: %s", d, e)
