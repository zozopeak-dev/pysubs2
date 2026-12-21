# Subtitle Continuity Checks

An offline editorial audit for a subtitle file with concurrent speaker lanes. It reads ASS, SSA, SRT or WebVTT using pysubs2 and produces an HTML review and JSON with the original cue indices. It never rewrites subtitles or media.

```sh
python -m pip install -e .
python subtitle_continuity_checks.py dialogue.ass --max-cps 20 --min-ms 700 \
  --padding-ms 150 --json continuity.json --html continuity.html
```

- ASS/SSA actor `Name` values are normalized and used as speaker lanes. Different named lanes may overlap without a warning. Unnamed cues share one lane, including ordinary SRT and WebVTT as parsed by pysubs2. A lane is an editorial grouping, not a voice identification result.
- An overlapping cue reports the furthest-ending earlier cue in its lane. This catches nested collisions without listing every possible pair. Touching boundaries are allowed. Exact repeats of normalized visible text in the same lane and interval are a separate duplicate finding.
- Short reading windows use the larger of the configured minimum duration and an approximate visible-unit reading estimate. Spaces, combining marks and invisible controls do not add to the estimate. This does not measure actual reading difficulty or translation quality. Comments and ASS drawing events are skipped.
- Suggested review ranges extend each finding on both sides by the configured padding, clamp the start to zero, and merge touching ranges. Cue text is in the review, so keep reviews of private material local. Output names must be new.

## Reproduce the offline trial

Use Python 3.12 or later with this branch installed:

```sh
python -m unittest -v test_subtitle_continuity_checks
python test_subtitle_continuity_checks.py --demo ./subtitle-continuity-demo
```

The demo parses generated English/Arabic ASS timing and text twice. Open `initial.html` and `corrected.html`. It shows three initial findings across two review ranges, then zero after the three cues are corrected. Deliberate cross-speaker overlap remains.
