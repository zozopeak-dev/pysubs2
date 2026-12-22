# SPDX-License-Identifier: MIT
"""Compare cue overlap before and after an edit without modifying subtitle files."""
import argparse
from collections import Counter
import heapq
import json
from pathlib import Path
import sys

import pysubs2


def scan(cues, allowed):
    valid, invalid = [], []
    for number, cue in enumerate(cues,1):
        if cue.start < 0 or cue.end <= cue.start:
            invalid.append(number)
        else:
            valid.append((cue.start,cue.end,number,cue.style))
    active, ends, pairs = {}, [], {}
    for start,end,n,style in sorted(valid):
        while ends and ends[0][0] <= start:
            _, expired = heapq.heappop(ends)
            active.pop(expired)
        for other,(other_end,other_style) in active.items():
            pair = tuple(sorted((other,n)))
            intentional = style != other_style and frozenset((style,other_style)) in allowed
            pairs[pair] = {'overlap_ms':min(end,other_end)-start,'intentional':intentional}
        active[n]=(end,style)
        heapq.heappush(ends,(end,n))
    return pairs, invalid


def dialogue(path):
    return [cue for cue in pysubs2.load(str(path),encoding='utf-8-sig') if cue.is_text]


def compare(before,after,allowed=None):
    allowed = allowed or set()
    # Text, style and speaker are the identity contract; caller must preserve dialogue order.
    key = lambda cue: (cue.text,cue.style,cue.name,cue.layer)
    a,b = [key(c) for c in before], [key(c) for c in after]
    if a != b:
        return {'comparison':'unknown','reason':'Dialogue text, style, speaker, layer or order changed.'}
    frequency = Counter(a)
    duplicates = {n for n,k in enumerate(a,1) if frequency[k]>1}
    first, old_invalid = scan(before,allowed)
    second, new_invalid = scan(after,allowed)
    old_bad,new_bad = set(old_invalid),set(new_invalid)
    changes=[]
    for pair in sorted(first.keys() | second.keys()):
        x,y=first.get(pair),second.get(pair)
        issue = (x or y)['intentional'] is False
        if duplicates.intersection(pair): state='ambiguous cue identity'
        elif (old_bad | new_bad).intersection(pair): state='unknown duration'
        elif not issue: state='intended simultaneous'
        elif x is None: state='introduced'
        elif y is None: state='resolved'
        elif y['overlap_ms'] < x['overlap_ms']: state='reduced but unresolved'
        elif y['overlap_ms'] > x['overlap_ms']: state='worsened'
        else: state='unchanged overlap'
        changes.append({'cue_pair':list(pair),'state':state,'before_ms':x['overlap_ms'] if x else None,'after_ms':y['overlap_ms'] if y else None})
    counts=dict(sorted(Counter(x['state'] for x in changes).items()))
    return {'comparison':'paired','pairs':changes,'counts':counts,'before_invalid':old_invalid,'after_invalid':new_invalid,
            'ambiguous_cues':sorted(duplicates),
            'needs_review':bool(new_invalid or any(c['state'] not in {'resolved','intended simultaneous'} for c in changes))}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('before',type=Path);p.add_argument('after',type=Path)
    p.add_argument('--allow-styles',nargs=2,action='append',default=[],metavar=('STYLE_A','STYLE_B'))
    p.add_argument('--strict',action='store_true');p.add_argument('--output',type=Path)
    args=p.parse_args(argv)
    if any(len(set(pair))!=2 for pair in args.allow_styles):p.error('allowed simultaneous styles must be distinct')
    try: report=compare(dialogue(args.before),dialogue(args.after),{frozenset(x) for x in args.allow_styles})
    except (OSError,UnicodeError,ValueError,pysubs2.exceptions.Pysubs2Error) as exc:p.error(str(exc))
    data=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    if args.output:
        if args.output.resolve() in {args.before.resolve(),args.after.resolve()}:p.error('output cannot replace a subtitle input')
        try:
            with args.output.open('x',encoding='utf8') as out: out.write(data)
        except OSError as exc: p.error(str(exc))
    else:sys.stdout.write(data)
    return 2 if args.strict and (report['comparison']=='unknown' or report['needs_review']) else 0


if __name__=='__main__':raise SystemExit(main())
