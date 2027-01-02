"""Official LGD-backed India state/UT and district lookup + location categories."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

LOCATION_CATEGORIES: list[dict[str, str]] = [
    {"id": "college", "label": "College / University"},
    {"id": "school", "label": "School"},
    {"id": "office", "label": "Office / Workplace"},
    {"id": "hospital", "label": "Hospital / Clinic"},
    {"id": "airport", "label": "Airport"},
    {"id": "railway_station", "label": "Railway Station"},
    {"id": "metro_station", "label": "Metro Station"},
    {"id": "bus_station", "label": "Bus Station / Terminal"},
    {"id": "mall", "label": "Shopping Mall"},
    {"id": "hotel", "label": "Hotel / Lodge"},
    {"id": "restaurant", "label": "Restaurant / Cafe"},
    {"id": "park", "label": "Park / Garden"},
    {"id": "sports_ground", "label": "Sports Ground / Stadium"},
    {"id": "government_office", "label": "Government Office"},
    {"id": "residential_area", "label": "Residential Area"},
    {"id": "road", "label": "Road / Street / Highway"},
    {"id": "religious_or_community_venue", "label": "Religious or Community Venue"},
    {"id": "other", "label": "Other"},
]


@lru_cache(maxsize=1)
def _load_lgd_data() -> dict[str, Any]:
    path = Path(__file__).resolve().parent.parent / "data" / "india_lgd_locations.json"
    return json.loads(path.read_text(encoding="utf-8"))


def list_india_states() -> dict[str, Any]:
    data = _load_lgd_data()
    return {
        "source": data["source"],
        "state_count": data["state_count"],
        "district_count": data["district_count"],
        "states": [
            {
                "state_code": s["state_code"],
                "name": s["name"],
                "kind": s["kind"],
                "district_count": len(s["districts"]),
            }
            for s in data["states"]
        ],
    }


def list_india_districts(state_query: str) -> dict[str, Any]:
    data = _load_lgd_data()
    q = state_query.strip().lower()
    for s in data["states"]:
        if s["state_code"].lower() == q or s["name"].lower() == q:
            return {
                "state_code": s["state_code"],
                "state_name": s["name"],
                "allow_manual": True,
                "districts": s["districts"],
            }
    return {
        "state_code": None,
        "state_name": state_query,
        "allow_manual": True,
        "districts": [],
    }
