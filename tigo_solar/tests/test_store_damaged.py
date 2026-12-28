"""0.7.3: a damaged history doesn't stop the add-on starting."""
import pytest

from src.store import Store


@pytest.mark.parametrize("damage", ["not a database", "half", "middle"])
def test_a_damaged_history_is_started_again(tmp_path, damage):
    path = tmp_path / "tigo.db"
    store = Store(str(path))
    store.put_system_energy((f"20{y:02d}-{m:02d}-01", 1.0, 1.0, 0.0) for y in range(10, 99) for m in range(1, 13))
    store.close()
    raw = path.read_bytes()
    path.write_bytes({"not a database": b"x" * 5000, "half": raw[:len(raw) // 2],
                      "middle": raw[:8192] + b"\xff" * 8192 + raw[16384:]}[damage])
    store = Store(str(path))
    assert store.system_energy("2000-01-01", "2100-01-01") == []
    store.put_system_energy([("2026-12-01", 5.0, 4.0, 1.0)])
    assert len(store.system_energy("2000-01-01", "2100-01-01")) == 1 and (tmp_path / "tigo.db.damaged").exists()
    store.close()
    assert len(Store(str(path)).system_energy("2000-01-01", "2100-01-01")) == 1  # (and a good one is kept)
