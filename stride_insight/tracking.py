"""Multi-person tracking on bounding boxes. No appearance or face data is used or stored."""

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

Box = tuple[float, float, float, float]  # x1, y1, x2, y2


def iou_matrix(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    top_left = np.maximum(first[:, None, :2], second[None, :, :2])
    bottom_right = np.minimum(first[:, None, 2:], second[None, :, 2:])
    intersection = np.clip(bottom_right - top_left, 0, None).prod(axis=2)
    area_first = (first[:, 2:] - first[:, :2]).prod(axis=1)
    area_second = (second[:, 2:] - second[:, :2]).prod(axis=1)
    union = area_first[:, None] + area_second[None, :] - intersection
    return intersection / np.maximum(union, 1e-9)


@dataclass
class Track:
    id: int
    box: np.ndarray
    last_seen: float
    velocity: np.ndarray = field(default_factory=lambda: np.zeros(4))
    # (seconds, foot x, foot y); feet locate a person on the floor plan better than the centre
    path: list[tuple[float, float, float]] = field(default_factory=list)

    def predict(self, time: float) -> np.ndarray:
        return self.box + self.velocity * (time - self.last_seen)

    def update(self, box: np.ndarray, time: float) -> None:
        elapsed = time - self.last_seen
        if elapsed > 0:
            self.velocity = 0.5 * self.velocity + 0.5 * (box - self.box) / elapsed
        self.box, self.last_seen = box, time
        self.path.append((time, float(box[0] + box[2]) / 2, float(box[3])))


class Tracker:
    """Constant-velocity prediction with optimal IoU matching. IDs last for one session only."""

    def __init__(self, min_iou: float = 0.2, max_gap: float = 1.5, min_points: int = 3):
        self.min_iou = min_iou
        self.max_gap = max_gap
        self.min_points = min_points
        self._active: list[Track] = []
        self._finished: list[Track] = []
        self._next_id = 1
        self._time = float("-inf")

    def update(self, time: float, boxes: list[Box]) -> list[Track]:
        if time <= self._time:
            raise ValueError("frames must be in increasing time order")
        self._time = time
        self._finished += [t for t in self._active if time - t.last_seen > self.max_gap]
        self._active = [t for t in self._active if time - t.last_seen <= self.max_gap]

        detections = np.asarray(boxes, dtype=float).reshape(-1, 4)
        matched: set[int] = set()
        if self._active and len(detections):
            overlap = iou_matrix(np.array([t.predict(time) for t in self._active]), detections)
            for row, column in zip(*linear_sum_assignment(-overlap)):
                if overlap[row, column] >= self.min_iou:
                    self._active[row].update(detections[column], time)
                    matched.add(int(column))

        for index, box in enumerate(detections):
            if index not in matched:
                track = Track(self._next_id, box, time)
                track.update(box, time)
                self._active.append(track)
                self._next_id += 1
        return [track for track in self._active if track.last_seen == time]

    def tracks(self) -> list[Track]:
        """All tracks long enough to be a person rather than a detector flicker."""
        everything = self._finished + self._active
        return sorted((t for t in everything if len(t.path) >= self.min_points), key=lambda t: t.id)
