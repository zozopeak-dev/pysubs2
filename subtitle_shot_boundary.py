# SPDX-License-Identifier: MIT
"""Read-only review of subtitle timing against a local shot cut list."""
from bisect import bisect_left, bisect_right
from pathlib import Path
import argparse
import csv
import json
import re
import sys

import pysubs2


def read_cuts(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as src:
        rows = csv.reader(src, strict=True)
        if next(rows, None) != ['cut_ms']:
            raise ValueError('Cut CSV must have a single cut_ms header.')
        cuts = set()
        for row in rows:
            if len(row) != 1 or not re.fullmatch(r'[0-9]{1,12}', row[0].strip()):
                raise ValueError(f'Line {rows.line_num}: expected nonnegative integer milliseconds.')
            cut = int(row[0])
            if cut in cuts:
                raise ValueError(f'Line {rows.line_num}: repeated cut {cut}.')
            cuts.add(cut)
    if not cuts:
        raise ValueError('Cut CSV contains no cuts.')
    return sorted(cuts)


def near(cuts, time, margin):
    at = bisect_left(cuts, time)
    choices = cuts[max(0, at-1):at+1]
    cut = min(choices, key=lambda c: (abs(c-time), c), default=None)
    return {'cut_ms': cut, 'edge_minus_cut_ms': time-cut} if cut is not None and abs(cut-time) <= margin else None


def review(events, cuts, near_ms=80, gap_ms=120):
    if min(near_ms, gap_ms) < 0:
        raise ValueError('Thresholds must be nonnegative.')
    cuts = sorted(set(cuts))
    metrics = dict(cues=0, crossing=0, near_edge=0, on_cut=0, short_gap=0, invalid=0)
    out = []
    covered_until = None
    events = sorted(((i, e) for i, e in enumerate(events, 1) if e.is_text), key=lambda x: (x[1].start, x[1].end, x[0]))
    for i, e in events:
        metrics['cues'] += 1
        start, end = e.start, e.end
        row = {'cue': i, 'start_ms': start, 'end_ms': end, 'text': e.plaintext, 'flags': []}
        if start < 0 or end <= start:
            row['flags'].append('invalid'); metrics['invalid'] += 1; out.append(row)
            continue
        cross = cuts[bisect_right(cuts, start):bisect_left(cuts, end)]
        if cross:
            row['crossed_cut_ms'] = cross
            row['flags'].append('crossing')
        offsets = {edge: hit for edge, t in [('start', start), ('end', end)] if (hit := near(cuts, t, near_ms)) is not None}
        if offsets:
            row['edge_matches'] = offsets
            if any(m['edge_minus_cut_ms'] == 0 for m in offsets.values()): row['flags'].append('on_cut')
            if any(m['edge_minus_cut_ms'] != 0 for m in offsets.values()): row['flags'].append('near_edge')
        if covered_until is not None and 0 < start-covered_until <= gap_ms:
            row['gap_before_ms'] = start-covered_until
            row['flags'].append('short_gap')
        covered_until = end if covered_until is None else max(covered_until, end)
        for flag in row['flags']:
            metrics[flag] += 1
        out.append(row)
    return {'policy_ms': {'near_edge': near_ms, 'short_gap': gap_ms}, 'cut_count': len(cuts), 'summary': metrics, 'cues': out}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('subtitles', type=Path)
    p.add_argument('cuts', type=Path)
    p.add_argument('--near-ms', type=int, default=80)
    p.add_argument('--gap-ms', type=int, default=120)
    a = p.parse_args(argv)
    try:
        report = review(pysubs2.load(str(a.subtitles), encoding='utf-8-sig'), read_cuts(a.cuts), a.near_ms, a.gap_ms)
    except (OSError, UnicodeError, ValueError, csv.Error, pysubs2.exceptions.Pysubs2Error) as exc:
        p.exit(2, f'Cannot build review: {exc}\n')
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == '__main__':
    main()
