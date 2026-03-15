"""Tests for src/collector.py."""

from unittest.mock import patch

from src.collector import Collector


class TestCollectDuplicates:
    def test_finds_duplicate_groups(self, music_tree):
        collector = Collector(str(music_tree)).collect()
        stems = {g.stem for g in collector.groups}
        assert "artist1 - song1" in stems

    def test_keeps_correctly_placed_copy(self, music_tree):
        collector = Collector(str(music_tree)).collect()
        group = next(g for g in collector.groups if g.stem == "artist1 - song1")
        # The copy in Artist1/ is correctly placed and should be kept
        assert group.keep is not None
        assert group.keep.parent.name == "Artist1"

    def test_marks_others_for_removal(self, music_tree):
        collector = Collector(str(music_tree)).collect()
        group = next(g for g in collector.groups if g.stem == "artist1 - song1")
        assert len(group.remove) == 2


class TestInvalidFilenames:
    def test_detects_invalid_filenames(self, music_tree):
        collector = Collector(str(music_tree), full=True).collect()
        invalid_stems = {p.stem for p in collector.invalid_filenames}
        assert "badname" in invalid_stems

    def test_valid_filenames_not_flagged(self, music_tree):
        collector = Collector(str(music_tree), full=True).collect()
        invalid_stems = {p.stem for p in collector.invalid_filenames}
        assert "Artist1 - Song1" not in invalid_stems


class TestOperationPlan:
    def test_remove_operations(self, music_tree):
        collector = Collector(str(music_tree)).collect()
        removes = [op for op in collector.operations if op.action == "remove"]
        assert len(removes) == 2

    def test_keep_operation(self, music_tree):
        collector = Collector(str(music_tree)).collect()
        keeps = [op for op in collector.operations if op.action == "keep"]
        assert len(keeps) >= 1
        kept_paths = {op.path.parent.name for op in keeps}
        assert "Artist1" in kept_paths

    def test_tag_operation_for_flac(self, music_tree):
        collector = Collector(str(music_tree)).collect()
        tags = [op for op in collector.operations if op.action == "tag"]
        # The kept flac should be tagged
        assert len(tags) >= 1


class TestFullMode:
    def test_unique_files_get_operations(self, music_tree):
        collector = Collector(str(music_tree), full=True).collect()
        unique_paths = {p for p in collector.unique}
        ops_for_unique = [op for op in collector.operations if op.path in unique_paths]
        assert len(ops_for_unique) > 0

    def test_misplaced_unique_gets_move(self, music_tree):
        collector = Collector(str(music_tree), full=True).collect()
        moves = [op for op in collector.operations if op.action == "move"]
        move_stems = {op.path.stem.lower() for op in moves}
        assert "artist1 - song2" in move_stems

    def test_wav_unique_gets_convert(self, music_tree):
        collector = Collector(str(music_tree), full=True).collect()
        converts = [op for op in collector.operations if op.action == "convert"]
        convert_stems = {op.path.stem.lower() for op in converts}
        assert "artist3 - song4" in convert_stems

    def test_wav_unique_gets_tag(self, music_tree):
        collector = Collector(str(music_tree), full=True).collect()
        tags = [op for op in collector.operations if op.action == "tag"]
        tag_stems = {op.path.stem.lower() for op in tags}
        assert "artist3 - song4" in tag_stems


class TestParseArtist:
    def test_valid_format(self):
        assert Collector.parse_artist("Artist1 - Song1") == "Artist1"

    def test_no_separator(self):
        assert Collector.parse_artist("badname") is None

    def test_multiple_separators(self):
        assert Collector.parse_artist("A - B - C") == "A"


class TestPrintPlan:
    def test_print_plan_no_error(self, music_tree, capsys):
        collector = Collector(str(music_tree), full=True).collect()
        collector.print_plan()
        captured = capsys.readouterr()
        assert "Plan:" in captured.out

    def test_print_plan_shows_invalid_warning(self, music_tree, capsys):
        collector = Collector(str(music_tree), full=True).collect()
        collector.print_plan()
        captured = capsys.readouterr()
        assert "Warning:" in captured.out

    def test_print_plan_empty(self, tmp_path, capsys):
        # Dir with no duplicates and not full mode -> no operations
        (tmp_path / "only.flac").touch()
        collector = Collector(str(tmp_path)).collect()
        collector.print_plan()
        captured = capsys.readouterr()
        assert "No operations to perform" in captured.out


class TestExecute:
    def test_execute_removes_duplicates(self, music_tree):
        collector = Collector(str(music_tree)).collect()
        # Mock ffmpeg and tagger to avoid external deps
        with patch("src.collector.convert_wav_to_flac"), \
             patch("src.collector.tag_flac", return_value={"artist": "a", "title": "t", "genre": "g"}):
            collector.execute()

        # The kept copy should still exist in Artist1/
        kept = music_tree / "Artist1" / "Artist1 - Song1.flac"
        assert kept.exists()

        # The duplicates in Rock/ and Pop/ should be removed
        assert not (music_tree / "Rock" / "Artist1 - Song1.flac").exists()
        assert not (music_tree / "Pop" / "Artist1 - Song1.flac").exists()

    def test_execute_cleans_empty_dirs(self, music_tree):
        collector = Collector(str(music_tree)).collect()
        with patch("src.collector.convert_wav_to_flac"), \
             patch("src.collector.tag_flac", return_value={"artist": "a", "title": "t", "genre": "g"}):
            collector.execute()

        assert not (music_tree / "empty_subdir").exists()
