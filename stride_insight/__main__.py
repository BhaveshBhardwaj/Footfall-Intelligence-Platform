"""Analyse a store video: python -m stride_insight video.mp4 --zones zones.json"""

import argparse
import json
from pathlib import Path

import cv2

from .analytics import heatmap, load_zones, summarise
from .tracking import Tracker
from .video import PersonDetector, read_frames, render_heatmap


def analyse(video: Path, zones_path: Path, output: Path, sample_fps: float, detector) -> dict:
    zones = load_zones(zones_path)
    tracker = Tracker()
    first_frame, seconds = None, 0.0
    for seconds, frame in read_frames(video, sample_fps):
        if first_frame is None:
            first_frame = frame
        tracker.update(seconds, detector(frame))
    if first_frame is None:
        raise ValueError(f"No frames in {video}")

    tracks = tracker.tracks()
    report = {"video": video.name, "seconds": round(seconds, 2), **summarise(tracks, zones)}
    output.mkdir(parents=True, exist_ok=True)
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    height, width = first_frame.shape[:2]
    image = render_heatmap(heatmap(tracks, width, height), first_frame)
    if not cv2.imwrite(str(output / "heatmap.png"), image):
        raise OSError(f"Could not write to {output}")
    return report


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="stride_insight", description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--zones", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--fps", type=float, default=5.0, help="frames analysed per second")
    parser.add_argument("--confidence", type=float, default=0.5)
    args = parser.parse_args(argv)
    if args.fps <= 0:
        parser.error("--fps must be positive")
    try:
        detector = PersonDetector(args.confidence)
        report = analyse(args.video, args.zones, args.output, args.fps, detector)
    except (OSError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
