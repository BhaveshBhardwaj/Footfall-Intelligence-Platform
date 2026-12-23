"""Turn tracks into zone visits, dwell times, transitions and occupancy."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .tracking import Track

ENGAGED_SECONDS = 10.0


@dataclass(frozen=True)
class Zone:
    name: str
    polygon: tuple[tuple[float, float], ...]

    def contains(self, x: float, y: float) -> bool:
        inside = False
        for (x1, y1), (x2, y2) in zip(self.polygon, self.polygon[1:] + self.polygon[:1]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
        return inside


@dataclass(frozen=True)
class Visit:
    track_id: int
    zone: str
    start: float
    end: float

    @property
    def seconds(self) -> float:
        return self.end - self.start


def load_zones(path: Path) -> list[Zone]:
    """Read {"zone name": [[x, y], ...]} in video pixels."""
    zones = [
        Zone(name, tuple((float(x), float(y)) for x, y in points))
        for name, points in json.loads(Path(path).read_text(encoding="utf-8")).items()
    ]
    for zone in zones:
        if len(zone.polygon) < 3:
            raise ValueError(f"Zone {zone.name!r} needs at least 3 points")
    return zones


def find_visits(track: Track, zones: list[Zone], min_seconds: float = 0.5) -> list[Visit]:
    """Split a path into zone visits. The first matching zone wins where zones overlap."""
    visits: list[Visit] = []
    current, start = None, 0.0
    for time, x, y in track.path:
        zone = next((zone.name for zone in zones if zone.contains(x, y)), None)
        if zone != current:
            if current is not None:
                visits.append(Visit(track.id, current, start, time))
            current, start = zone, time
    if current is not None:
        visits.append(Visit(track.id, current, start, track.path[-1][0]))
    return [visit for visit in visits if visit.seconds >= min_seconds]


def peak_occupancy(visits: list[Visit]) -> int:
    # Departures sort before arrivals at the same instant.
    events = sorted([(v.start, 1) for v in visits] + [(v.end, -1) for v in visits])
    count = peak = 0
    for _, change in events:
        count += change
        peak = max(peak, count)
    return peak


def summarise(tracks: list[Track], zones: list[Zone]) -> dict:
    by_zone: dict[str, list[Visit]] = defaultdict(list)
    transitions: Counter = Counter()
    for track in tracks:
        visits = find_visits(track, zones)
        for visit in visits:
            by_zone[visit.zone].append(visit)
        for origin, destination in zip(visits, visits[1:]):
            if origin.zone != destination.zone:
                transitions[(origin.zone, destination.zone)] += 1

    zone_report = {}
    for zone in zones:
        visits = by_zone[zone.name]
        dwell = np.array([visit.seconds for visit in visits])
        zone_report[zone.name] = {
            "unique_visitors": len({visit.track_id for visit in visits}),
            "visits": len(visits),
            "median_dwell_seconds": round(float(np.median(dwell)), 2) if len(dwell) else 0.0,
            "p90_dwell_seconds": round(float(np.percentile(dwell, 90)), 2) if len(dwell) else 0.0,
            "engaged_share": round(float((dwell >= ENGAGED_SECONDS).mean()), 3)
            if len(dwell)
            else 0.0,
            "peak_occupancy": peak_occupancy(visits),
        }
    return {
        "people": len(tracks),
        "zones": zone_report,
        "transitions": [
            {"from": origin, "to": destination, "count": count}
            for (origin, destination), count in transitions.most_common()
        ],
    }


def heatmap(tracks: list[Track], width: int, height: int, cell: int = 16) -> np.ndarray:
    """Person-seconds spent in each grid cell."""
    grid = np.zeros((-(-height // cell), -(-width // cell)))
    for track in tracks:
        for (start, x, y), (end, _, _) in zip(track.path, track.path[1:]):
            row = int(np.clip(y // cell, 0, grid.shape[0] - 1))
            column = int(np.clip(x // cell, 0, grid.shape[1] - 1))
            grid[row, column] += end - start
    return grid
