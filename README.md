# MusicTools

A batch audio file manager designed to organize music libraries for clean import into **Rekordbox**. It recursively scans a directory, deduplicates files, converts WAV to FLAC, enforces a consistent `<artist>/<artist> - <track>` folder structure, and auto-tags FLAC metadata — ensuring your collection is properly structured and tagged before importing.

## Requirements

- Python 3.12+
- [ffmpeg](https://ffmpeg.org/) (`ffmpeg.exe` available on `PATH`)
- Python dependencies (install with `pip install .` or `pip install mutagen`)

## Usage

```bash
python main.py <directory> [options]
```

### Arguments

| Argument | Description |
|---|---|
| `directory` | Base directory to scan recursively for files. |

### Options

| Option | Default | Description |
|---|---|---|
| `-e`, `--extension` | *(all files)* | Limit search to a specific file extension (e.g. `.flac`, `.mp3`). |
| `--dry-run` | `false` | Only print the operation plan without executing anything. |
| `--backup-dir` | `./backup` | Directory where files are backed up before any operation. |
| `--converted-dir` | `./converted` | Temp directory used for WAV-to-FLAC conversions. |
| `--full` | `false` | Also convert and tag all non-duplicate files. |
| `--restore-tags` | `false` | Overwrite existing FLAC tags with values guessed from filename/directory. |
| `--genre` | *(auto)* | Set a constant genre tag instead of guessing from the directory name. |
| `-v`, `--verbose` | `false` | Display detailed operation logs during execution. |

### Examples

```bash
# Dry-run: show duplicates and planned operations for .flac files
python main.py D:\Music -e .flac --dry-run

# Execute cleanup with a custom backup location
python main.py D:\Music -e .flac --backup-dir D:\Music\backups

# Process all file types
python main.py D:\Music

# Full mode: also convert and tag unique (non-duplicate) files
python main.py D:\Music -e .flac --full --dry-run
```

## How It Works

### 1. Scan filesystem (`src/filesystem.py`)

Recursively scans the base directory and groups files by their **basename** (stem, case-insensitive). Files that share the same stem are flagged as duplicates. An optional extension filter restricts the search.

When `--full` mode is enabled, unique (non-duplicate) files are also collected for processing.

### 2. Collect & plan operations (`src/collector.py`)

The `Collector` class processes duplicate groups and builds an ordered operation plan.

In **full mode** (`--full`), convert and tag operations are also generated for unique files.

| Operation | When |
|---|---|
| **convert** | The kept file is a `.wav` — convert it to `.flac` via ffmpeg. |
| **keep** | The kept file is already in the correct `<artist>/` subdirectory. |
| **move** | The kept file needs to be relocated to `<base_dir>/<artist>/`. |
| **tag** | Any kept `.flac` file (or newly converted) gets its tags verified. |
| **remove** | All other copies of a duplicate group are deleted. |
| **delete-empty** | Empty subdirectories are removed after all operations. |
| **validate** | A re-scan confirms no pending operations remain. |

**Resolution heuristic** — which copy to keep:

1. Prefer the copy already in the correct `<artist>/` subdirectory.
2. If several are correctly placed, keep the first alphabetically.
3. If none are correctly placed, keep the first path alphabetically.

Files are expected to follow the `<artist> - <track_name>` naming convention.

All files are **backed up** before any destructive operation (move or remove).

### 3. Convert WAV to FLAC (`src/ffmpeg.py`)

Calls `ffmpeg.exe` to transcode `.wav` files to `.flac`. Converted files are placed in the `--converted-dir` staging directory before being moved to their final location.

### 4. Auto-tag FLAC files (`src/tagger.py`)

Ensures three FLAC tags are set on every processed file:

| Tag | Source |
|---|---|
| **artist** | Parsed from the filename (`<artist> - <track>`). |
| **title** | Parsed from the filename (`<artist> - <track>`). |
| **genre** | Parent directory name, unless it is `Music` or `youtube-dl`. |

Existing tags are preserved — only missing tags are filled in.

### 5. Clean up empty directories

After all move and remove operations, the collector scans for empty subdirectories under the base directory and deletes them (deepest first).

### 6. Validate

A final validation step re-scans the base directory with the same settings and verifies the resulting operation plan is empty — confirming all files are correctly placed, converted, and tagged.

## Project Structure

```
MusicTools/
├── main.py              # CLI entrypoint
├── gui.py               # Windows GUI (tkinter)
├── MusicTools.spec      # PyInstaller build spec
├── pyproject.toml
├── README.md
├── src/
│   ├── collector.py     # Orchestrates duplicate resolution & execution
│   ├── filesystem.py    # Scans directories and finds duplicates
│   ├── ffmpeg.py        # WAV → FLAC conversion via ffmpeg
│   └── tagger.py        # FLAC metadata tagging
└── tests/
    ├── conftest.py      # Fixtures (dummy music tree)
    ├── test_collector.py
    └── test_filesystem.py
```
