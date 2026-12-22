# Subtitle Overlap Recovery Report

Compare timing-only edits in two copies of one ASS or SRT track. Numbering is the 1-based original order of text dialogue cues (not comments/drawings), even when playback times change. For a defensible comparison, keep the text, style, speaker, layer and dialogue order intact. Changed identity returns unknown. Identical repeated cue identities stay ambiguous if involved in an overlap.

```sh
python -m pip install -e .
python -m unittest -v test_subtitle_overlap_recovery
python subtitle_overlap_recovery.py before.ass after.ass \
  --allow-styles Main Translation --strict --output review.json
python subtitle_overlap_recovery.py before.srt after.srt --strict
```

Intervals are half-open: touching boundaries aren't overlap. A valid pair may be resolved, introduced, unchanged, worsened, or reduced but still overlapping. Use `--allow-styles` only for independently verified style pairings that should overlap, such as separate language layers. It never exempts same-style collisions. Invalid durations are reported separately and don't make an old overlap count as fixed. Strict mode exits 2 for review, including uncertain identity, or 0 when only resolved and explicitly allowed pairs remain and final durations are valid. This is QA, not an automatic retimer. Source files are never modified; an optional output must be a new file. Files must be UTF-8 (optional BOM).
