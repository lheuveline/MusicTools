"""Shared fixtures for MusicTools tests.

Builds a temporary filesystem tree that exercises every collector step:

    <tmp>/
    ├── Rock/
    │   ├── Artist1 - Song1.flac          # correctly placed duplicate
    │   └── Artist2 - Song3.flac          # unique, correctly placed
    ├── Pop/
    │   └── Artist1 - Song1.flac          # duplicate in wrong dir -> remove
    ├── misplaced/
    │   ├── Artist1 - Song2.flac          # unique, wrong dir -> move
    │   └── Artist3 - Song4.wav           # unique wav -> convert + move
    ├── Artist1/
    │   └── Artist1 - Song1.flac          # duplicate, correctly placed -> keep
    ├── Artist3/                          # (empty after convert+move)
    ├── badname.flac                      # invalid filename (no " - ")
    └── empty_subdir/                     # empty dir -> delete
"""

import struct
from pathlib import Path

import pytest


def _write_dummy_flac(path: Path) -> None:
    """Write a minimal valid FLAC file (empty stream, valid enough for mutagen)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # fLaC marker + minimal STREAMINFO metadata block
    # Block type 0 (STREAMINFO), last-block flag set (0x80), length 34
    streaminfo = (
        b"fLaC"               # FLAC marker
        b"\x80"               # last metadata block flag | block type 0
        b"\x00\x00\x22"       # block length = 34 bytes
        + b"\x00" * 34        # minimal STREAMINFO (zeroed)
    )
    path.write_bytes(streaminfo)


def _write_dummy_wav(path: Path) -> None:
    """Write a minimal valid WAV file header (PCM, 1 channel, 44100 Hz, 0 samples)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # RIFF header with empty data chunk
    sample_rate = 44100
    bits = 16
    channels = 1
    byte_rate = sample_rate * channels * bits // 8
    block_align = channels * bits // 8
    data_size = 0
    fmt_chunk = struct.pack(
        "<4sIHHIIHH",
        b"fmt ", 16, 1, channels, sample_rate, byte_rate, block_align, bits,
    )
    data_chunk = struct.pack("<4sI", b"data", data_size)
    riff_size = 4 + len(fmt_chunk) + len(data_chunk)
    riff_header = struct.pack("<4sI4s", b"RIFF", riff_size, b"WAVE")
    path.write_bytes(riff_header + fmt_chunk + data_chunk)


@pytest.fixture
def music_tree(tmp_path: Path) -> Path:
    """Build a test music directory tree and return its root path."""
    base = tmp_path / "Music"

    # --- Duplicates (same stem "artist1 - song1") ---
    _write_dummy_flac(base / "Rock" / "Artist1 - Song1.flac")
    _write_dummy_flac(base / "Pop" / "Artist1 - Song1.flac")
    _write_dummy_flac(base / "Artist1" / "Artist1 - Song1.flac")

    # --- Unique, correctly placed in genre dir ---
    _write_dummy_flac(base / "Rock" / "Artist2 - Song3.flac")

    # --- Unique, misplaced (should be moved to Artist1/) ---
    _write_dummy_flac(base / "misplaced" / "Artist1 - Song2.flac")

    # --- Unique WAV (should be converted + moved to Artist3/) ---
    _write_dummy_wav(base / "misplaced" / "Artist3 - Song4.wav")

    # --- Invalid filename (no " - " separator) ---
    _write_dummy_flac(base / "badname.flac")

    # --- Empty subdirectory ---
    (base / "empty_subdir").mkdir(parents=True, exist_ok=True)

    # --- Empty artist dir (for post-operation cleanup testing) ---
    (base / "Artist3").mkdir(parents=True, exist_ok=True)

    return base
