"""What the add-on is doing right now, pushed to the web page as it changes (/api/events) and
shown there by renderState() in static/index.html."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class SharedState:
    status: str = "Starting"
    house_version: int = 0  # goes up when the house or a setting changes: the page reads /api/house again
    lights: dict = field(default_factory=dict)  # entity id -> its state, trimmed (src/lights.py)
    climate: dict = field(default_factory=dict)  # thermostat -> its state, trimmed (src/controls.py)
    cars: dict = field(default_factory=dict)  # what says a car's home -> {"state"}
    things: dict = field(default_factory=dict)  # everything else shown -> its state, trimmed (src/links.py)
    appliances: dict = field(default_factory=dict)  # an appliance's key -> {"run", "since", "done"} (src/appliances.py)
    running: list = field(default_factory=list)  # names of the appliances and vacuums running
    finished: list = field(default_factory=list)  # and of those that have finished
    lit: list = field(default_factory=list)  # names of the rooms with a light on
    lit_outside: list = field(default_factory=list)  # and of the outside lights that are on
    lit_decor: list = field(default_factory=list)  # and of the decorations
    sun: dict = field(default_factory=dict)  # {"azimuth", "elevation"}
    weather: dict = field(default_factory=dict)  # the weather entity -> its state, trimmed (src/weather.py)
    card: dict = field(default_factory=dict)  # the dashboard card's setting-up (src/card_install.py)
    card_file_error: Optional[str] = None  # why the card's house file couldn't be written
    house_url: Optional[str] = None  # where the card reads the house: private, so not in to_dict()

    def to_dict(self) -> dict:
        out = asdict(self)
        out["card_file"] = bool(out.pop("house_url"))
        return out
