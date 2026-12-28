"""0.3.4: the statistics are kept twice, so a damaged file doesn't lose your trips."""
import pytest

from src.evstats import EvStats


@pytest.mark.parametrize("damage", ["", "{\"trips\": [", "[]", "\0" * 50])
def test_a_damaged_file_is_read_from_its_backup(tmp_path, damage):
    s = EvStats(str(tmp_path))
    assert s.trip(1.8e9, {"km": 20.0, "kwh": 3.5, "odo_start": 100.0, "duration_s": 1200, "avg_kmh": 60.0})
    s.save()
    s.save()
    (tmp_path / "evstats.json").write_text(damage)
    again = EvStats(str(tmp_path))
    assert len(again.trips) == 1
    again.save()  # (the damaged one isn't kept as the backup)
    (tmp_path / "evstats.json").write_text(damage)
    assert len(EvStats(str(tmp_path)).trips) == 1


def test_starts_afresh_with_nothing_to_read(tmp_path):
    assert EvStats(str(tmp_path)).trips == []
    (tmp_path / "evstats.json").write_text("x")
    assert EvStats(str(tmp_path)).trips == []
