# StrideInsight: Footfall Intelligence Platform

Turns ordinary store video into footfall analytics: how many people visited each zone, how long
they stayed, where they went next and which areas were busiest.

It works on body positions only. There is no face recognition, no appearance matching and no
stored footage. Track IDs last for a single video, and the heatmap background is blurred.

## Quick start

```bash
pip install -r requirements.txt
python -m stride_insight store.mp4 --zones examples/zones.json --output output
```

Zones are polygons in video pixel coordinates:

```json
{ "entrance": [[0, 0], [320, 0], [320, 480], [0, 480]] }
```

## Output

`output/report.json` contains, for every zone, unique visitors, visits, median and 90th percentile
dwell time, share of visits over 10 seconds and peak occupancy, plus movement between zones.
`output/heatmap.png` shows where people spent the most time.

## How it works

1. **Detect** people with OpenCV's HOG detector. It runs on a CPU and downloads nothing.
2. **Track** them using constant-velocity prediction and optimal IoU matching.
3. **Measure** zone visits from each person's foot position.

## Limitations

- The HOG detector expects upright, mostly unobstructed people. Crowds and steep overhead cameras
  need a stronger detector; pass any callable that maps a frame to boxes to `analyse()`.
- Someone who leaves the frame for more than 1.5 seconds is counted as a new person.
- Results have not been benchmarked on real store footage. Compare with a manual count first.

## Roadmap

This is the single-camera first phase. Intent scoring, multi-camera journeys and forecasting are
described in the [project proposal](docs/PROPOSAL.md) and are not implemented.

## Development

```bash
pip install -r requirements-dev.txt
ruff check . && pytest
```
