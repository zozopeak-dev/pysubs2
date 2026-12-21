# Subtitle Shot Boundary Review

Compare a local subtitle file and editorial cut list without changing either. The cut list is a UTF-8 CSV with one header, `cut_ms`, followed by unique nonnegative whole milliseconds from the same zero point as the subtitle file. It does not infer cuts from video or convert from frame rate. Cut CSV order does not matter. Review output contains subtitle text, so keep reports private when the source is private.

From the feature branch root, with a Python version accepted by the checkout:

```sh
python -m pip install -e .
python -m unittest -v test_subtitle_shot_boundary
python test_subtitle_shot_boundary.py --example ./shot-example
python subtitle_shot_boundary.py ./shot-example/scene.srt ./shot-example/cuts.csv > ./shot-example/review.json
```

- `crossing`: a cut is strictly between cue start and end. An exact edge is instead `on_cut`.
- `near_edge`: the nearest cut is within `--near-ms` (default 80 ms) but not exactly on that edge. Multiple flag types can appear on one cue. An earlier cut wins ties; the signed offset is edge time minus cut time.
- `short_gap`: a positive gap since the running end of preceding cue coverage is at most `--gap-ms` (default 120 ms). Nested overlaps cannot create fake gaps.
- `invalid`: negative start or a nonpositive duration. Invalid rows do not affect gap analysis. Comments and drawing events are excluded.

The JSON keeps original cue numbers, flags, cut matches, counts, and applied thresholds. Crossing and short gaps are editorial prompts, not errors or instructions to move a cue. Align zero points and confirm format precision before acting on results.
