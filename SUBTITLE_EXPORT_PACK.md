# Subtitle Export Pack

Use pysubs2 to package one to twelve locally stored subtitle tracks. Each language produces an SRT and a WebVTT file plus one package manifest with cue counts and time ranges. A track that fails validation blocks the whole package; the separate HTML report still shows which track failed.

```json
{"max_end_ms": 3200, "tracks": [{"locale": "en", "file": "en.srt"}, {"locale": "ar", "file": "ar.vtt"}]}
```

```sh
python -m pip install -e .
python subtitle_export_pack.py inputs tracks.json caption-package --html caption-review.html
```

Use a fresh output directory and, if requested, a separate fresh HTML path. Source paths are simple filenames; resolved tracks must stay in the supplied input directory. Each UTF-8 track must have nonoverlapping cues in order with nonempty visible text and a last end time no later than the supplied delivery limit. Accepts conventional numbered SRT and basic WebVTT with optional numeric cue identifiers, but without settings, region/style blocks or metadata. The tool checks that each generated format round-trips through pysubs2 with the same cue count, start/end milliseconds and visible text. It does not promise to preserve styling or test translation, onscreen layout or player compatibility. Read `manifest.json` as the completion marker after a successful run; it is written last. Exit codes: 0 package produced, 1 track QA blocked, 2 invalid manifest or I/O error. If only the optional HTML write fails after package creation, the completed package can remain on disk.

```sh
python -m unittest -v subtitle_export_pack_test.py
python subtitle_export_pack_test.py --demo /tmp/subtitle-pack-demo
```

The demo runs real conversion and re-parsing on synthetic English SRT and Arabic WebVTT, rejects the overlong cue, then produces four caption files with the corrected input. Tested with Python 3.12 and pysubs2 1.9.1. The upstream MIT license is retained.
