from pathlib import Path

from mutagen.flac import FLAC

ARTIST_SEPARATOR = " - "
ROOT_DIRS = {"music", "youtube-dl"}


def parse_filename(path: Path) -> tuple[str | None, str | None]:
    """Extract artist and track name from a ``<artist> - <trackname>`` stem."""
    stem = path.stem
    if ARTIST_SEPARATOR not in stem:
        return None, stem
    artist, title = stem.split(ARTIST_SEPARATOR, maxsplit=1)
    return artist.strip(), title.strip()


def guess_genre(path: Path) -> str | None:
    """Guess the genre from the parent directory name.

    If the immediate parent is not one of the known root directories
    (``Music``, ``youtube-dl``), it is assumed to be a genre folder.
    """
    parent_name = path.parent.name
    if parent_name.lower() in ROOT_DIRS:
        return None
    return parent_name


def guess_tags(path: Path, genre: str | None = None) -> dict[str, str | None]:
    """Return guessed tags from the filename and directory without reading the file."""
    artist, title = parse_filename(path)
    guessed_genre = genre or guess_genre(path)
    return {"artist": artist, "title": title, "genre": guessed_genre}


def read_tags(path: Path) -> dict[str, str | None]:
    """Read artist, title, and genre tags from a FLAC file."""
    audio = FLAC(path)
    return {
        "artist": _first(audio.get("artist")),
        "title": _first(audio.get("title")),
        "genre": _first(audio.get("genre")),
    }


def tag_flac(path: Path, dry_run: bool = False,
             genre: str | None = None) -> dict[str, str | None]:
    """Ensure artist, title, and genre tags are set on a FLAC file.

    Missing tags are inferred from the filename and directory structure.

    Args:
        path: Path to the .flac file.
        dry_run: If True, compute the tags but do not write them.
        genre: If set, use this value instead of guessing from the directory.

    Returns:
        A dict with the final tag values applied (or that would be applied).
    """
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    audio = FLAC(path)
    current_artist = _first(audio.get("artist"))
    current_title = _first(audio.get("title"))
    current_genre = _first(audio.get("genre"))

    parsed_artist, parsed_title = parse_filename(path)
    parsed_genre = genre or guess_genre(path)

    final_artist = current_artist or parsed_artist
    final_title = current_title or parsed_title
    final_genre = current_genre or parsed_genre

    changed = False
    if final_artist and final_artist != current_artist:
        audio["artist"] = [final_artist]
        changed = True
    if final_title and final_title != current_title:
        audio["title"] = [final_title]
        changed = True
    if final_genre and final_genre != current_genre:
        audio["genre"] = [final_genre]
        changed = True

    if changed and not dry_run:
        audio.save()

    return {
        "artist": final_artist,
        "title": final_title,
        "genre": final_genre,
    }


def restore_tags(path: Path, dry_run: bool = False,
                 genre: str | None = None) -> dict[str, str | None]:
    """Overwrite FLAC tags with values guessed from the path.

    Artist and title are derived from the filename
    (``<artist> - <trackname>``), and genre from the parent directory.
    Existing tags are overwritten when the guessed value differs.

    Args:
        path: Path to the .flac file.
        dry_run: If True, compute the tags but do not write them.
        genre: If set, use this value instead of guessing from the directory.

    Returns:
        A dict with the final tag values applied (or that would be applied).
    """
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    audio = FLAC(path)
    current_artist = _first(audio.get("artist"))
    current_title = _first(audio.get("title"))
    current_genre = _first(audio.get("genre"))

    parsed_artist, parsed_title = parse_filename(path)
    parsed_genre = genre or guess_genre(path)

    changed = False
    if parsed_artist and parsed_artist != current_artist:
        audio["artist"] = [parsed_artist]
        changed = True
    if parsed_title and parsed_title != current_title:
        audio["title"] = [parsed_title]
        changed = True
    if parsed_genre and parsed_genre != current_genre:
        audio["genre"] = [parsed_genre]
        changed = True

    if changed and not dry_run:
        audio.save()

    return {
        "artist": parsed_artist or current_artist,
        "title": parsed_title or current_title,
        "genre": parsed_genre or current_genre,
    }


def tag_directory(directory: str, dry_run: bool = False) -> list[dict]:
    """Tag all FLAC files found recursively under *directory*.

    Returns a list of dicts with ``path`` and ``tags`` for every file processed.
    """
    base = Path(directory)
    if not base.is_dir():
        raise ValueError(f"'{directory}' is not a valid directory")

    results: list[dict] = []
    for flac in sorted(base.rglob("*.flac")):
        if not flac.is_file():
            continue
        tags = tag_flac(flac, dry_run=dry_run)
        action = "would tag" if dry_run else "tagged"
        print(f"  {action}: {flac}  artist={tags['artist']}  "
              f"title={tags['title']}  genre={tags['genre']}")
        results.append({"path": flac, "tags": tags})
    return results


def _first(values: list[str] | None) -> str | None:
    """Return the first element of a tag value list, or None."""
    if values:
        return values[0]
    return None
