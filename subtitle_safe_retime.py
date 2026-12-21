# SPDX-License-Identifier: MIT
"""Dry-run and verify SRT/WebVTT timing edits with pysubs2."""
import argparse
import re
from copy import copy
from fractions import Fraction
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

import pysubs2

FORMATS = {'.srt': 'srt', '.vtt': 'vtt'}



def plain_cues(source, fmt):
    """Independently read the supported plain-text subset to detect parser loss."""
    blocks = re.split(r'\n[ \t]*\n+', source.strip())
    if fmt == 'vtt':
        if blocks.pop(0) != 'WEBVTT':
            raise ValueError('Expected a bare WEBVTT header; header metadata is not supported')
    part = r'([0-9]{2}):([0-5][0-9]):([0-5][0-9])' + (',' if fmt == 'srt' else r'\.') + r'([0-9]{3})'
    pattern = re.compile(part + r' --> ' + part)
    def millis(groups):
        h, m, s, ms = map(int, groups)
        return ((h * 60 + m) * 60 + s) * 1000 + ms
    rows = []
    for idx, block in enumerate(blocks, 1):
        lines = block.split('\n')
        if lines[0].isascii() and lines[0].isdigit():
            if int(lines[0]) != idx:
                raise ValueError(f'Cue block {idx}: only sequential numeric identifiers are supported')
            lines.pop(0)
        elif fmt == 'srt':
            raise ValueError(f'Cue block {idx}: expected a sequential numeric identifier')
        match = pattern.fullmatch(lines[0]) if len(lines) > 1 else None
        body = '\n'.join(lines[1:])
        if not match or not body.strip() or any(t in body for t in ('<', '>', '{', '}', '\\')):
            raise ValueError(f'Cue block {idx}: use canonical timestamps and plain cue text without settings or markup')
        rows.append((millis(match.groups()[:4]), millis(match.groups()[4:]), body))
    return rows


def checked_source(source, fmt):
    expected = plain_cues(source, fmt)
    subs = pysubs2.SSAFile.from_string(source, format_=fmt)
    if [(cue.start, cue.end, cue.plaintext) for cue in subs] != expected:
        raise ValueError('Parser changed source timing or subtitle text; nothing exported')
    return subs


def retime(subs, ratio=Fraction(1), offset=0, anchor=0):
    if ratio <= 0:
        raise ValueError('Ratio must be positive')
    transform = lambda ms: anchor + round((ms - anchor) * ratio) + offset
    rows, timing, defects = [], [], []
    if not subs.events:
        defects.append('No cues found')
    for idx, cue in enumerate(subs, 1):
        start, end = transform(cue.start), transform(cue.end)
        rows.append((idx, cue.start, cue.end, start, end, cue.plaintext))
        if cue.start < 0 or cue.end <= cue.start:
            defects.append(f'Cue {idx}: invalid source interval')
        if start < 0:
            defects.append(f'Cue {idx}: starts before zero ({start} ms)')
        if end <= start:
            defects.append(f'Cue {idx}: duration collapses after rounding')
        if end >= 100 * 60 * 60 * 1000:
            defects.append(f'Cue {idx}: end exceeds the supported two-digit hour range')
        if end > start:
            timing.append((start, end, idx))
    # Track the furthest active end, not merely the previous event's end.
    active_end, active_id = None, None
    for start, end, idx in sorted(timing):
        if active_end is not None and start < active_end:
            defects.append(f'Cues {active_id} and {idx}: overlap by {min(end, active_end) - start} ms')
        if active_end is None or end > active_end:
            active_end, active_id = end, idx
    return rows, defects


def signature(subs):
    return [(cue.start, cue.end, cue.text) for cue in subs]


def checked_bytes(subs, rows, fmt):
    output = pysubs2.SSAFile()
    for cue, row in zip(subs, rows, strict=True):
        cloned = copy(cue)
        cloned.start, cloned.end = row[3:5]
        output.append(cloned)
    text = output.to_string(fmt)
    if signature(checked_source(text, fmt)) != signature(output):
        raise ValueError('Round-trip check failed: output changed timing, order, or subtitle text')
    return text.encode('utf-8')


def report(rows, defects, ratio, offset, anchor, exported):
    status = 'BLOCKED' if defects else 'EXPORTED' if exported else 'READY TO EXPORT'
    content = ''.join(f'<li>{escape(issue)}</li>' for issue in defects)
    content = f'<ul>{content}</ul>' if content else '<p>Timing and subtitle text verified by re-parsing the output.</p>'
    table = ''.join('<tr>' + ''.join(f'<td>{escape(str(value))}</td>' for value in (i, f'{a} to {b}', f'{c} to {d}', cue)) + '</tr>' for i,a,b,c,d,cue in rows)
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Subtitle Safe Retiming</title><style>body{{background:#101c2e;color:#e9f1fa;font:16px system-ui;margin:0}}main{{max-width:940px;margin:auto;padding:32px 20px}}h1{{margin:10px 0 12px;font-size:clamp(28px,5vw,45px)}}section{{padding:18px 22px;background:#182b44;border:1px solid #355071;border-radius:14px;margin:18px 0;overflow-x:auto}}strong{{color:{'#ffb1a3' if defects else '#9ce6cc'}}}table{{width:100%;border-collapse:collapse}}td,th{{padding:12px;text-align:left;border-bottom:1px solid #355071}}td:last-child{{overflow-wrap:anywhere;white-space:pre-wrap;unicode-bidi:plaintext}}</style><main><small>PYSUBS2 / TIMING REVIEW</small><h1>Subtitle Safe Retiming</h1><section><strong>{status}</strong><p>{len(rows)} cues · {len(defects)} blocking findings · ratio {ratio} · offset {offset:+d} ms · anchor {anchor} ms</p>{content}</section><section><table><thead><tr><th>Cue</th><th>Original (ms)</th><th>Proposed (ms)</th><th>Text</th></tr></thead><tbody>{table}</tbody></table></section></main></html>'''


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('input', type=Path)
    cli.add_argument('--ratio', type=Fraction, default=Fraction(1), help='Positive rational multiplier, e.g. 1001/1000')
    cli.add_argument('--offset-ms', type=int, default=0)
    cli.add_argument('--anchor-ms', type=int, default=0)
    cli.add_argument('--report', type=Path)
    cli.add_argument('--output', type=Path, help='Optional new file, same format as input. No overwrite.')
    args = cli.parse_args()
    src, dest, review = args.input, args.output, args.report
    fmt = FORMATS.get(src.suffix.lower())
    if not fmt or dest and FORMATS.get(dest.suffix.lower()) != fmt:
        cli.error('Input must be SRT or WebVTT and output must use the same format')
    if review and review.suffix.lower() not in ('.html', '.htm'):
        cli.error('Report extension must be .html or .htm')
    if any(p and p.exists() for p in (dest, review)):
        cli.error('Output and report paths must not exist')
    try:
        subs = checked_source(src.read_text(encoding='utf-8-sig'), fmt)
        rows, defects = retime(subs, args.ratio, args.offset_ms, args.anchor_ms)
        if not defects:
            try:
                payload = checked_bytes(subs, rows, fmt)
            except ValueError as error:
                defects.append(str(error))
        if not defects and dest:
            # A same-directory temporary file and exclusive hard link avoid partial outputs and replacement.
            with NamedTemporaryFile(dir=dest.parent) as pending:
                pending.write(payload)
                pending.flush()
                dest.hardlink_to(pending.name)
        if review:
            with review.open('x', encoding='utf-8') as out:
                out.write(report(rows, defects, args.ratio, args.offset_ms, args.anchor_ms, bool(dest)))
    except (OSError, ValueError) as error:
        cli.error(str(error))
    print(f'{len(rows)} cues / {len(defects)} blocking findings')
    for issue in defects:
        print(issue)
    return 2 if defects else 0


if __name__ == '__main__':
    raise SystemExit(main())
