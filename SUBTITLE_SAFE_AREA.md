# Subtitle Safe-Area Review

Review simple ASS placement against a configurable inset on the script canvas. This reads the real ASS file with pysubs2 and does not rewrite it. Supply explicit `PlayResX` and `PlayResY` and a real style for each event. This is a coarse triage estimator, not a renderer or a guarantee of safe display.

Normal style alignment or a single static `\an` and `\pos` are supported. Estimated boxes use font size and scale, a simple per-character width, a line-height multiplier, and padding for outline and shadow. Real fonts, Arabic shaping, bidirectional ordering, italic overhang, automatic wrapping, collision avoidance, or scaling by a playback engine can differ. Detectable unsupported overrides, drawings, expected automatic wrapping and ambiguous duplicate tags are reported as unmeasured. Review edge risks and unmeasured cues with your actual renderer and delivery format. Preserve the input and keep private subtitle text in local reports.

```sh
python -m pip install -e .
python -m unittest -v test_subtitle_safe_area
python test_subtitle_safe_area.py --example ./safe-area-demo
python subtitle_safe_area.py ./safe-area-demo/trial.ass --inset 10
```

The bilingual fixture contains a normal English cue, an Arabic static cue close to an edge, and a moving cue excluded from measurement.
