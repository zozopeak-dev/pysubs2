# Subtitle Delivery QA

Offline review for one SRT export or a timing comparison of two tracks. It uses pysubs2 to parse the actual cue files, checks each track, and exports a side-by-side HTML worklist and machine-readable JSON. It does not edit the source or assess the translation itself.

```sh
python -m pip install -e .
python subtitle_delivery_qa.py english.srt --compare arabic.srt \
  --html subtitle-report.html --json subtitle-report.json --strict
```

- **Blockers:** backwards file order, overlapping cues within one track, zero/reversed durations and empty visible text.
- **Review:** short cues, approximate reading speed, line count, duplicate cue IDs, long gaps, and partial, missing or comparison-only timing. The alignment takes the union of overlapping intervals, so a split translation can cover one longer primary cue, and simultaneous comparison cues do not inflate the coverage. HTML shows up to four matches per primary cue; JSON keeps all matches.
- **Defaults:** 20 visible non-whitespace characters/s, 700 ms minimum duration, 2,800 ms maximum gap between cues, 2 lines and 75% alignment coverage. Use `--max-cps`, `--min-ms`, `--gap-ms`, `--max-lines`, and `--min-coverage` (0–1) to match your delivery rules. Gap checks cannot tell intentional silence from a missing cue. The tool doesn't know video duration or confirm whether a subtitle is accurate.
- **Exit code:** `0` if there are no blockers (`--strict` makes warnings fail too), `1` for failed QA, `2` for invalid input or report errors. Accepts conventional UTF-8 SRT with comma timecodes, numbered cues, and optional BOM. Output contains subtitle text; keep real delivery reports private.

The upstream fork requires Python 3.12+ and keeps its MIT license. Run the synthetic English/Arabic fixtures from the branch:

```sh
python -m unittest -v subtitle_delivery_qa_test.py
python subtitle_delivery_qa_test.py --demo /tmp/subtitle-qa-demo
```

Open `review.html` and `corrected.html`. The first run fails on timing and readability issues; the corrected run aligns the bilingual timing, including a split Arabic cue.
