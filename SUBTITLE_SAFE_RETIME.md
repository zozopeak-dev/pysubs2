# Subtitle Safe Retiming

Preview a global shift, an exact rational rate correction, or both. The review shows original and proposed millisecond ranges and explains why an export would be blocked. It does not alter the source.

## Run it

Use Python 3.12 or later and run `python -m pip install -e .` from this feature branch. Save the following UTF-8 text as `trial.srt`:

```srt
1
00:00:00,120 --> 00:00:01,340
ابدأ من هنا

2
00:00:01,500 --> 00:00:02,250
Check the red marker.

3
00:00:03,000 --> 00:00:04,750
تم التحقق
Review complete.
```

```sh
# Preview a shift which would move the first cue below zero.
python subtitle_safe_retime.py trial.srt --offset-ms=-250 --report blocked.html
# Apply a small rate correction and forward shift only if checks pass.
python subtitle_safe_retime.py trial.srt --ratio 1001/1000 --offset-ms=180 --report ready.html --output corrected.srt
python -m unittest -v test_subtitle_safe_retime
```

Open the HTML reports locally. Use new report and output names on subsequent runs. The exit code is `2` for a blocked edit or an input error. Omit `--output` to preview only.

The formula is `anchor + round((original - anchor) * ratio) + offset` in milliseconds, with exact fractions and ties rounded to even. `--anchor-ms` defaults to zero. Zero-length or negative results, overlaps (including pre-existing ones), time outside the supported range and parser round-trip differences prevent export. Touching endpoints are allowed. Only UTF-8 plain text with canonical `HH:MM:SS,mmm` SRT or `HH:MM:SS.mmm` WebVTT timestamps is supported. SRT indices must run 1 through N. WebVTT takes an unadorned `WEBVTT` header, with no IDs or sequential numeric IDs. Metadata, CSS, positioned cues, styled cue text and arbitrary IDs are intentionally unsupported rather than silently discarded. The source and output must use the same format; the new file may normalize numbering and line endings.
