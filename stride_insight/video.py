"""Video reading, person detection and heatmap rendering with OpenCV."""

from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np

from .tracking import Box


class PersonDetector:
    """OpenCV's built-in HOG pedestrian detector: runs on a CPU and needs no model download."""

    def __init__(self, min_confidence: float = 0.5, max_width: int = 640):
        self.min_confidence = min_confidence
        self.max_width = max_width
        self._hog = cv2.HOGDescriptor()
        self._hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def __call__(self, frame: np.ndarray) -> list[Box]:
        scale = min(1.0, self.max_width / frame.shape[1])
        small = cv2.resize(frame, None, fx=scale, fy=scale) if scale < 1 else frame
        found, weights = self._hog.detectMultiScale(small, winStride=(8, 8), scale=1.05)
        if len(found) == 0:
            return []
        scores = np.asarray(weights).ravel().tolist()
        keep = cv2.dnn.NMSBoxes(found.tolist(), scores, self.min_confidence, 0.45)
        boxes = found[np.asarray(keep, dtype=int).ravel()] / scale
        return [(x, y, x + w, y + h) for x, y, w, h in boxes.tolist()]


def read_frames(path: Path, sample_fps: float) -> Iterator[tuple[float, np.ndarray]]:
    """Yield (seconds, frame), skipping frames to stay near sample_fps."""
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise ValueError(f"Cannot open video: {path}")
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        step = max(1, round(fps / sample_fps))
        index = 0
        while capture.grab():
            if index % step == 0:
                ok, frame = capture.retrieve()
                if ok:
                    yield index / fps, frame
            index += 1
    finally:
        capture.release()


def render_heatmap(grid: np.ndarray, background: np.ndarray) -> np.ndarray:
    height, width = background.shape[:2]
    scaled = np.log1p(grid)
    peak = scaled.max()
    normalised = (scaled / peak * 255 if peak > 0 else scaled).astype(np.uint8)
    smooth = cv2.resize(normalised, (width, height), interpolation=cv2.INTER_CUBIC)
    coloured = cv2.applyColorMap(smooth, cv2.COLORMAP_JET)
    # Blur the background so that people in it cannot be recognised.
    anonymous = cv2.GaussianBlur(background, (0, 0), max(width, height) / 40)
    return cv2.addWeighted(anonymous, 0.5, coloured, 0.5, 0)
