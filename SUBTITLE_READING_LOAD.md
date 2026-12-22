# Subtitle Reading-Load Heatmap data

Use pysubs2 to load existing subtitle tracks and compare their estimated reading load across a shared time range. Output is machine-readable JSON for heatmaps and QA. Tracks are never changed. Interpret the estimate with a human who reads the language, not as a release requirement.

```sh
pip install pysubs2
python -m unittest -v test_subtitle_reading_load
python test_subtitle_reading_load.py --demo ./reading-demo
python subtitle_reading_load.py ./reading-demo/capture.json
```

The manifest names `tracks` (`label`, relative `file`, optional `encoding`), `end_ms`, optional `start_ms` (defaults to 0), `window_ms`, `step_ms`, and `burst_cps`. Use synchronized tracks; the tool does not align them or infer offset. Each window includes its start and excludes its end; the last ones are clipped to the requested end. A cue's estimated visible characters are spread uniformly over its display time. Overlapping cues contribute separately. `gap` means no readable cue in that window, `steady` means measured load below threshold, and `burst` means at or above threshold. A missing or unreadable track is `unmeasured`, not silent.

Spaces, control/mark characters, drawing and comment cues, and ASS override markup are excluded. The estimate is not a rendered measurement, grapheme count or script-specific reading model. Select thresholds for the language, medium and audience. For repeatability, the bundled example uses invented SRT and ASS cues, not clips from any real program.
