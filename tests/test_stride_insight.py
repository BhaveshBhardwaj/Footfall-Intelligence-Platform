import json

import cv2
import numpy as np
import pytest

from stride_insight.__main__ import analyse, main
from stride_insight.analytics import Visit, Zone, find_visits, heatmap, peak_occupancy, summarise
from stride_insight.tracking import Tracker
from stride_insight.video import PersonDetector, read_frames

LEFT = Zone("left", ((0, 0), (100, 0), (100, 200), (0, 200)))
RIGHT = Zone("right", ((100, 0), (200, 0), (200, 200), (100, 200)))


def person(x, y=100.0):
    return (x - 10, y - 50, x + 10, y)


def test_crossing_people_keep_their_identity():
    tracker = Tracker()
    for step in range(41):
        tracker.update(step * 0.1, [person(20 + step * 4), person(180 - step * 4, 115)])
    first, second = tracker.tracks()
    assert first.path[-1][1] == 180
    assert second.path[-1][1] == 20


def test_track_survives_a_short_gap_but_not_a_long_one():
    tracker = Tracker(max_gap=1.0)
    for time in (0.0, 0.2, 0.4, 1.0, 1.2):
        tracker.update(time, [person(50)])
    assert len(tracker.tracks()) == 1
    for time in (5.0, 5.2, 5.4):
        tracker.update(time, [person(50)])
    assert len(tracker.tracks()) == 2


def test_flicker_is_ignored_and_time_must_increase():
    tracker = Tracker()
    tracker.update(0.0, [person(50)])
    tracker.update(0.1, [])
    assert tracker.tracks() == []
    with pytest.raises(ValueError):
        tracker.update(0.1, [])


def walk(stops):
    """Build one track from (x, seconds) stops, sampled every 0.5 s."""
    tracker, time = Tracker(min_iou=0.0), 0.0
    for x, seconds in stops:
        for _ in range(int(seconds * 2)):
            tracker.update(time, [person(x)])
            time += 0.5
    return tracker.tracks()


def test_visits_and_summary():
    tracks = walk([(95, 12), (105, 3)])
    visits = find_visits(tracks[0], [LEFT, RIGHT])
    assert [(visit.zone, visit.seconds) for visit in visits] == [("left", 12.0), ("right", 2.5)]
    report = summarise(tracks, [LEFT, RIGHT])
    assert report["people"] == 1
    assert report["zones"]["left"]["engaged_share"] == 1.0
    assert report["transitions"] == [{"from": "left", "to": "right", "count": 1}]


def test_empty_store():
    report = summarise([], [LEFT])
    assert report["zones"]["left"]["visits"] == 0


def test_peak_occupancy_does_not_count_a_handover_twice():
    assert peak_occupancy([Visit(1, "a", 0, 5), Visit(2, "a", 5, 9), Visit(3, "a", 6, 8)]) == 2


def test_heatmap_conserves_time():
    tracks = walk([(50, 5)])
    grid = heatmap(tracks, 200, 200)
    assert grid.sum() == pytest.approx(4.5)
    assert grid[6, 3] == grid.max()


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "store.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (200, 200))
    for step in range(40):
        frame = np.zeros((200, 200, 3), np.uint8)
        x = 30 + step * 3
        cv2.rectangle(frame, (x - 10, 50), (x + 10, 100), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()
    return path


def blob_detector(frame):
    x, y, w, h = cv2.boundingRect((frame[:, :, 0] > 128).astype(np.uint8))
    return [(x, y, x + w, y + h)] if w else []


def test_end_to_end(video, tmp_path):
    zones = tmp_path / "zones.json"
    zones.write_text(json.dumps({z.name: z.polygon for z in (LEFT, RIGHT)}))
    report = analyse(video, zones, tmp_path / "out", 5, blob_detector)
    assert report["people"] == 1
    assert report["transitions"][0]["to"] == "right"
    assert cv2.imread(str(tmp_path / "out" / "heatmap.png")).shape == (200, 200, 3)
    assert json.loads((tmp_path / "out" / "report.json").read_text()) == report


def test_detector_handles_an_empty_scene_and_sampling(video):
    assert PersonDetector()(np.zeros((480, 960, 3), np.uint8)) == []
    assert len(list(read_frames(video, 5))) == 20


def test_missing_video_fails_cleanly(tmp_path, capsys):
    zones = tmp_path / "zones.json"
    zones.write_text(json.dumps({"left": LEFT.polygon}))
    with pytest.raises(SystemExit) as failure:
        main([str(tmp_path / "none.mp4"), "--zones", str(zones)])
    assert failure.value.code == 1
    assert "Cannot open video" in capsys.readouterr().err
