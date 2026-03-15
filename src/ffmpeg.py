import subprocess
import platform
from pathlib import Path


def _to_windows_path(p: Path) -> str:
    """Convert a path to a Windows path using wslpath."""
    s = str(p.resolve())
    result = subprocess.run(
        ["wslpath", "-w", s],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        return result.stdout.strip()
    return s


def convert_wav_to_flac(input_path: Path, output_path: Path,
                        ffmpeg_bin: str = "ffmpeg.exe") -> Path:
    """Convert a WAV file to FLAC using ffmpeg.

    Args:
        input_path: Path to the source .wav file.
        output_path: Path for the resulting .flac file.
        ffmpeg_bin: Name or path of the ffmpeg executable.

    Returns:
        The output path on success.

    Raises:
        FileNotFoundError: If the input file does not exist.
        RuntimeError: If ffmpeg exits with a non-zero code.
    """
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # When using a Windows ffmpeg binary from WSL, convert paths
    is_windows_bin = ffmpeg_bin.endswith(".exe")
    if is_windows_bin and platform.system() != "Windows":
        in_str = _to_windows_path(input_path)
        out_str = _to_windows_path(output_path)
    else:
        in_str = str(input_path)
        out_str = str(output_path)

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i", in_str,
        "-c:a", "flac",
        out_str,
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg failed (exit {result.returncode}):\n{result.stderr}"
        )

    return output_path
