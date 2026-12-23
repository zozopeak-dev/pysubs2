# Subtitle Timestamp Quantization QA

Measure changes from a real PySubs2 ASS/SRT serialization and reload. The saved UTF-8 source is read only. The selected format is serialized in memory. The JSON output separates unchanged cues, tolerated drift, excessive drift, newly collapsed cues and invalid source timing. A gap or overlap that flattens to a touching boundary is reported independently, even when each endpoint stays within tolerance. The adjacency audit considers only consecutive text cues in source order with nondecreasing starts and valid timing on both sides.

```sh
python -m pip install -e .
python -m unittest -v test_subtitle_timestamp_quantization
python subtitle_timestamp_quantization.py before.srt --target ass --tolerance-ms 4 --strict
```

Visible text must come back in the same sequence; unknown identity is not treated as a timing pass. This does not verify styling, attachments, speaker metadata or rendering. Strict exit 2 means a timing finding, 3 means no comparable text or changed visible identity, and 0 means measured results within the chosen policy. A hand-reviewed tolerance is not a claim about every subtitle player.
