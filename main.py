import argparse
import logging
from datetime import datetime
from pathlib import Path

from src.collector import Collector


def main():
    parser = argparse.ArgumentParser(
        description="Find and plan cleanup of duplicate music files.",
    )
    parser.add_argument("directory", help="Base directory to scan for duplicates.")
    parser.add_argument(
        "-e", "--extension",
        default=None,
        help="Limit search to files with this extension (e.g. .mp3, .flac).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only print duplicates and the operations plan without executing.",
    )
    parser.add_argument(
        "--backup-dir",
        default="./backup",
        help="Directory to back up files before operations (default: ./backup).",
    )
    parser.add_argument(
        "--converted-dir",
        default="./converted",
        help="Temp directory for WAV-to-FLAC conversions (default: ./converted).",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Also convert and tag all non-duplicate files.",
    )
    parser.add_argument(
        "--restore-tags",
        action="store_true",
        help="Overwrite existing FLAC tags with values guessed from filename/directory.",
    )
    parser.add_argument(
        "--genre",
        default=None,
        help="Set a constant genre tag value instead of guessing from the directory.",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Display detailed operation logs during execution.",
    )
    args = parser.parse_args()

    # --- Logging setup ---
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    console_level = logging.DEBUG if args.verbose else logging.WARNING

    console_handler = logging.StreamHandler()
    console_handler.setLevel(console_level)
    console_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s  %(levelname)-8s  %(name)s  %(message)s")
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    collector = Collector(
        args.directory,
        extension=args.extension,
        backup_dir=args.backup_dir,
        converted_dir=args.converted_dir,
        full=args.full,
        restore_tags=args.restore_tags,
        genre=args.genre,
    ).collect()
    collector.print_plan()

    if not args.dry_run:
        collector.execute()


if __name__ == "__main__":
    main()
