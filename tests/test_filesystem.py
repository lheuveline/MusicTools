"""Tests for src/filesystem.py."""

from src.filesystem import find_files, find_empty_dirs


class TestFindFiles:
    def test_finds_duplicates(self, music_tree):
        result = find_files(str(music_tree))
        assert "artist1 - song1" in result.duplicates
        assert len(result.duplicates["artist1 - song1"]) == 3

    def test_unique_not_returned_by_default(self, music_tree):
        result = find_files(str(music_tree))
        assert result.unique == []

    def test_unique_returned_when_all(self, music_tree):
        result = find_files(str(music_tree), all=True)
        stems = {p.stem.lower() for p in result.unique}
        assert "artist2 - song3" in stems
        assert "artist1 - song2" in stems

    def test_extension_filter(self, music_tree):
        result = find_files(str(music_tree), extension=".wav", all=True)
        # Only the wav file should appear (unique, no duplicates with .wav)
        assert len(result.duplicates) == 0
        assert len(result.unique) == 1
        assert result.unique[0].suffix.lower() == ".wav"

    def test_extension_filter_flac(self, music_tree):
        result = find_files(str(music_tree), extension=".flac")
        # The 3 copies of "artist1 - song1" are still duplicates
        assert "artist1 - song1" in result.duplicates

    def test_invalid_dir_raises(self):
        import pytest
        with pytest.raises(ValueError):
            find_files("/nonexistent/path/xyz")


class TestFindEmptyDirs:
    def test_finds_empty_dirs(self, music_tree):
        empty = find_empty_dirs(str(music_tree))
        names = {d.name for d in empty}
        assert "empty_subdir" in names
        assert "Artist3" in names

    def test_no_false_positives(self, music_tree):
        empty = find_empty_dirs(str(music_tree))
        names = {d.name for d in empty}
        # Dirs with files should not be listed
        assert "Rock" not in names
        assert "Pop" not in names
        assert "misplaced" not in names
