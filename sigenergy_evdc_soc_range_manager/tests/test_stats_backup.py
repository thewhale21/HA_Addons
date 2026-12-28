"""0.74.6: the statistics are kept twice, so a damaged file doesn't lose them."""
import pytest

from src.stats import Sample, StatsRecorder as Stats


@pytest.mark.parametrize("damage", ["", "{\"sessions\": [", "[]", "\0" * 50])
def test_a_damaged_file_is_read_from_its_backup(tmp_path, damage):
    s = Stats(str(tmp_path))
    s.started = 5.0
    s.save()
    s.save()
    (tmp_path / "stats.json").write_text(damage)
    again = Stats(str(tmp_path))
    assert again.started == 5.0
    again.save()  # (the damaged one isn't kept as the backup)
    (tmp_path / "stats.json").write_text(damage)
    assert Stats(str(tmp_path)).started == 5.0


def test_starts_afresh_with_nothing_to_read(tmp_path):
    assert Stats(str(tmp_path)).sessions == []
    (tmp_path / "stats.json").write_text("x")
    assert Stats(str(tmp_path)).sessions == []


def test_energy_while_the_counter_had_no_reading_still_counts():
    s = Stats()
    for n, e in enumerate((100.0, 100.5, None, None, 101.5, 102.0)):
        s.feed(Sample(now=1.8e9 + n * 30, direction="charge", e_in=e, e_out=50.0, car_kw=7.0, import_price=0.1, grid_kw=7.0))
    row = next(iter(s.days.values()))
    assert round(row["car_in_kwh"], 3) == 2.0 and round(row["in_cost"], 3) == 0.2
