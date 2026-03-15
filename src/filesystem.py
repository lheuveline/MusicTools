from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ScanResult:
    """Result of a filesystem scan."""
    duplicates: dict[str, list[Path]] = field(default_factory=dict)
    unique: list[Path] = field(default_factory=list)


def find_files(base_dir: str, extension: str | None = None,
               all: bool = False) -> ScanResult:
    """Scan a directory for files, identifying duplicates by basename.

    Args:
        base_dir: Root directory to search recursively.
        extension: Optional file extension to filter by (e.g. ".mp3").
                   If provided, only files with this extension are considered.
        all: If True, also return unique (non-duplicate) files in the result.

    Returns:
        A ScanResult with duplicates and, when *all* is True, unique files.
    """
    base_path = Path(base_dir)
    if not base_path.is_dir():
        raise ValueError(f"'{base_dir}' is not a valid directory")

    # Normalise extension to include the leading dot
    if extension is not None:
        if not extension.startswith("."):
            extension = f".{extension}"
        extension = extension.lower()

    groups: dict[str, list[Path]] = defaultdict(list)

    pattern = f"*{extension}" if extension else "*"
    for file in base_path.rglob(pattern):
        if not file.is_file():
            continue
        if extension and file.suffix.lower() != extension:
            continue
        stem = file.stem.lower()
        groups[stem].append(file)

    duplicates = {stem: paths for stem, paths in groups.items() if len(paths) > 1}
    unique = [paths[0] for stem, paths in groups.items() if len(paths) == 1] if all else []

    return ScanResult(duplicates=duplicates, unique=sorted(unique))


def print_duplicates(duplicates: dict[str, list[Path]]) -> None:
    """Pretty-print the duplicate groups."""
    if not duplicates:
        print("No duplicates found.")
        return

    for stem, paths in sorted(duplicates.items()):
        print(f"\n'{stem}' ({len(paths)} copies):")
        for p in sorted(paths):
            print(f"  {p}")


def find_empty_dirs(base_dir: str) -> list[Path]:
    """Find all empty subdirectories under *base_dir* (deepest first).

    Directories are returned bottom-up so that removing them in order
    correctly handles nested empty directories.
    """
    base_path = Path(base_dir)
    if not base_path.is_dir():
        raise ValueError(f"'{base_dir}' is not a valid directory")

    empty: list[Path] = []
    # Walk bottom-up: sorted in reverse so deepest paths come first
    for d in sorted(base_path.rglob("*"), reverse=True):
        if d.is_dir() and not any(d.iterdir()):
            empty.append(d)
    return empty
