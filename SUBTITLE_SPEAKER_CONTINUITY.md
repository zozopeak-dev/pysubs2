# Subtitle speaker continuity

Review two saved ASS/SRT tracks without rewriting captions. A local policy maps explicit names and aliases, gives optional scene cuts in milliseconds, and chooses how much of each comparison cue a reference cue must cover (default 60%). ASS Name takes priority; otherwise only a known, explicit `Name:` prefix counts. An unlabeled cue or an unknown alias remains unknown. This is a timing and label check, not a claim about who spoke in the audio.

```sh
pip install pysubs2
python -m unittest -v test_subtitle_speaker_continuity
python subtitle_speaker_continuity.py reference.ass comparison.srt --policy sample.json --strict
```

```json
{"speakers":{"Lina":["لينا"],"Omar":["عمر"]},"cuts_ms":[2000,4500],"min_coverage_percent":60}
```

The report keeps exact agreement, disagreement, unknown speakers, no timed match, and multiple eligible reference cues distinct. Each reference candidate must independently cover the required proportion of the comparison cue. It does not merge candidates, optimize an alignment, or infer a speaker from plain dialogue. Same-track overlaps with different known speakers are review candidates, since intentional simultaneous dialogue is possible. A cut strictly inside a cue produces a separate scene warning. Cues are half-open intervals; touching endpoints are not overlaps or scene crossings. Zero/negative length or negative start produces an unknown-timing record excluded from overlap and matching. Cues are numbered as parsed (including positions of any skipped ASS comments); emitted records do not include dialogue.

Strict mode exits 2 for an observed disagreement or different-speaker same-track overlap, not unknowns or scene crossings. A malformed file or policy exits with a diagnostic, not a clean report.
