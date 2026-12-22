"""Review named-speaker continuity across saved subtitle tracks; never rewrites cues."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from dataclasses import dataclass
import json
from pathlib import Path
import re
import unicodedata

import pysubs2


def norm(label: str) -> str:
    return " ".join(unicodedata.normalize("NFC", label).split()).casefold()


@dataclass(frozen=True)
class Cue:
    ident: int
    start: int
    end: int
    speaker: str | None

    @property
    def timed(self) -> bool:
        return 0 <= self.start < self.end


def aliases(raw: dict[str, list[str]]) -> dict[str, str]:
    lookup = {}
    for name, values in raw.items():
        if not isinstance(name, str) or not isinstance(values, list) or not norm(name):
            raise ValueError("speaker aliases must map each speaker name to a list of aliases")
        for value in [name, *values]:
            if not isinstance(value, str) or not norm(value):
                raise ValueError("every speaker alias must be a nonempty string")
            key = norm(value)
            if key in lookup and lookup[key] != name:
                raise ValueError("a speaker alias belongs to two different speakers")
            lookup[key] = name
    return lookup


def extract(path: Path, mapping: dict[str, str]) -> list[Cue]:
    track = pysubs2.load(str(path), encoding="utf-8-sig")
    cues = []
    for index, event in enumerate(track, 1):
        if event.is_comment:
            continue
        # ASS Name is authoritative, even when this dictionary does not map it.
        name = getattr(event, "name", "").strip()
        if name:
            speaker = mapping.get(norm(name))
        else:
            # Explicit, known prefix only; do not infer speakers from ordinary dialogue.
            match = re.match(r"^([^:\n]{1,80})\s*[:：]", event.plaintext.strip())
            speaker = mapping.get(norm(match.group(1))) if match else None
        cues.append(Cue(index, event.start, event.end, speaker))
    return cues


def audit(ref: list[Cue], other: list[Cue], cuts: list[int], min_coverage: int = 60) -> dict:
    if not 1 <= min_coverage <= 100 or any(type(t) is not int or t < 0 for t in cuts) or cuts != sorted(set(cuts)):
        raise ValueError("coverage must be 1–100; scene cuts must be unique sorted nonnegative milliseconds")
    known_ref = sorted((cue for cue in ref if cue.timed), key=lambda cue: (cue.start, cue.ident))
    known_other = sorted((cue for cue in other if cue.timed), key=lambda cue: (cue.start, cue.ident))
    records = []
    for label, pack in (("reference", ref), ("comparison", other)):
        for cue in pack:
            if not cue.timed:
                records.append(dict(kind="unknown_timing", track=label, cue=cue.ident, start_ms=cue.start, end_ms=cue.end))
    for label, pack in (("reference", known_ref), ("comparison", known_other)):
        active = []
        for cue in pack:
            i = bisect_right(cuts, cue.start)
            scene_cuts = cuts[i:bisect_right(cuts, cue.end-1)]
            if scene_cuts:
                records.append(dict(kind="scene_crossing", track=label, cue=cue.ident, cuts_ms=scene_cuts, speaker=cue.speaker))
            active = [earlier for earlier in active if earlier.end > cue.start]
            for earlier in active:
                if cue.speaker and earlier.speaker and cue.speaker != earlier.speaker:
                    records.append(dict(kind="different_speaker_overlap", track=label, cues=[earlier.ident,cue.ident], speakers=[earlier.speaker,cue.speaker], overlap_ms=min(cue.end,earlier.end)-cue.start))
            active.append(cue)
    r = 0
    active_ref = []
    for cue in known_other:
        active_ref = [c for c in active_ref if c.end > cue.start]
        while r < len(known_ref) and known_ref[r].start < cue.end:
            if known_ref[r].end > cue.start:
                active_ref.append(known_ref[r])
            r += 1
        eligible = []
        for candidate in active_ref:
            overlap = min(cue.end,candidate.end)-max(cue.start,candidate.start)
            if overlap > 0 and overlap*100 >= (cue.end-cue.start)*min_coverage:
                eligible.append((candidate, overlap))
        if not eligible:
            decision = "no_timed_match"
        elif len(eligible) > 1:
            decision = "ambiguous_timed_match"
        elif not cue.speaker or not eligible[0][0].speaker:
            decision = "unknown_speaker"
        else:
            decision = "match" if cue.speaker == eligible[0][0].speaker else "speaker_disagreement"
        records.append(dict(kind=decision, track="comparison", cue=cue.ident, speaker=cue.speaker, start_ms=cue.start, end_ms=cue.end,
                            candidates=[dict(cue=c.ident,speaker=c.speaker,overlap_ms=overlap) for c,overlap in eligible]))
    summary = {}
    for row in records:
        summary[row['kind']] = summary.get(row['kind'],0)+1
    return {"minimum_comparison_coverage_percent":min_coverage,
            "summary":dict(sorted(summary.items())),"records":records}


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference',type=Path)
    parser.add_argument('comparison',type=Path)
    parser.add_argument('--policy',required=True,type=Path,help='JSON with speakers, optional cuts_ms and min_coverage_percent')
    parser.add_argument('--strict',action='store_true',help='exit 2 on a speaker disagreement or same-track different-speaker overlap')
    args=parser.parse_args()
    try:
        policy=json.loads(args.policy.read_text(encoding='utf-8'))
        coverage=policy.get('min_coverage_percent',60)
        if type(coverage) is not int:raise ValueError('coverage must be an integer percent')
        mapping=aliases(policy['speakers'])
        data=audit(extract(args.reference,mapping),extract(args.comparison,mapping),policy.get('cuts_ms',[]),coverage)
    except (OSError, KeyError, ValueError, AttributeError, TypeError, pysubs2.exceptions.Pysubs2Error) as e:
        parser.error(str(e))
    print(json.dumps(data,indent=2,ensure_ascii=False))
    return 2 if args.strict and any(data['summary'].get(k) for k in ('speaker_disagreement','different_speaker_overlap')) else 0


if __name__ == '__main__':
    raise SystemExit(main())
