# SPDX-License-Identifier: MIT
"""Build a local multilingual caption pack only after format round-trip checks."""
from __future__ import annotations
import argparse
from html import escape
import json
from pathlib import Path
import re
import shutil
import tempfile
import unicodedata
import pysubs2

LABEL=re.compile(r'([a-z]{2})(?:-([a-z]{4}))?(?:-([a-z]{2}))?',re.I)
NAME=re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}[.](?:srt|vtt)',re.I)
FORMATS=('srt','vtt')


def read(path,limit):
    with path.open('rb') as f: raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError(f'{path.name}: input exceeds its size limit.')
    return raw.decode('utf-8-sig')


def locale(raw):
    m=LABEL.fullmatch(raw) if isinstance(raw,str) and raw.isascii() else None
    if not m:raise ValueError('Use a locale such as ar, en or fr-CA.')
    a,b,c=m.groups();return '-'.join(filter(None,(a.lower(),b.title() if b else None,c.upper() if c else None)))


def specification(p):
    def unique(pairs):
        d=dict(pairs)
        if len(d)!=len(pairs):raise ValueError('Manifest contains duplicate keys.')
        return d
    d=json.loads(read(p,50_000),object_pairs_hook=unique)
    if not isinstance(d,dict) or set(d)!={'tracks','max_end_ms'} or type(d['max_end_ms']) is not int or not 1<=d['max_end_ms']<=359_999_999 or not isinstance(d['tracks'],list) or not 1<=len(d['tracks'])<=12:raise ValueError('Provide 1–12 tracks and a positive max_end_ms under 100 hours.')
    tracks={};used=set()
    for t in d['tracks']:
        if not isinstance(t,dict) or set(t)!={'locale','file'} or not isinstance(t['file'],str) or not NAME.fullmatch(t['file']):raise ValueError('Each track needs a locale and a simple filename ending in .srt or .vtt.')
        l=locale(t['locale']);name=t['file']
        if l in tracks or name.casefold() in used:raise ValueError('Duplicate locale or filename.')
        used.add(name.casefold());tracks[l]=name
    return tracks,d['max_end_ms']


def semantic(events):return [(e.start,e.end,e.plaintext) for e in events]


def decode(raw,fmt):
    if '\x00' in raw:raise ValueError('Input contains a null character.')
    normalized=raw.replace('\r\n','\n').replace('\r','\n').strip()
    blocks=re.split(r'\n[ \t]*\n+',normalized) if normalized else []
    if fmt=='vtt':
        if not blocks or blocks[0]!='WEBVTT':raise ValueError('Expected a plain WEBVTT header without metadata.')
        blocks=blocks[1:]
    z=r'[0-5]\d:[0-5]\d'
    ts=rf'[0-9]{{2}}:{z},[0-9]{{3}}' if fmt=='srt' else rf'(?:[0-9]{{2}}:)?{z}\.[0-9]{{3}}'
    timing=re.compile(rf'{ts}[ \t]+-->[ \t]+{ts}',re.ASCII)
    if not 1<=len(blocks)<=4000:raise ValueError('Expected 1–4,000 cues.')
    for n,b in enumerate(blocks,1):
        lines=b.split('\n');offset=1 if fmt=='srt' or re.fullmatch('[0-9]{1,9}',lines[0]) else 0
        if len(lines)<offset+2 or (offset and not re.fullmatch('[0-9]{1,9}',lines[0])) or not timing.fullmatch(lines[offset].strip()):raise ValueError(f'Malformed or unsupported cue #{n}; use plain numbered SRT or simple WebVTT without cue settings.')
        if any('-->' in line for line in lines[offset+1:]):raise ValueError(f'Cue #{n}: embedded timing marker is not supported.')
    events=pysubs2.SSAFile.from_string(normalized+'\n',format_=fmt)
    if len(events)!=len(blocks):raise ValueError('The parser could not preserve the cue count.')
    return events


def prepare(root,tracks,max_end):
    data={'max_end_ms':max_end,'tracks':[],'passed':False};payload={}
    for lang,name in tracks.items():
        row={'locale':lang,'input':name,'cues':0,'first_ms':None,'end_ms':None,'outputs':[],'error':None};data['tracks'].append(row)
        try:
            source=(root/name).resolve(strict=True)
            if not source.is_relative_to(root) or not source.is_file():raise ValueError('Source must be a file within the provided input directory.')
            fmt=source.suffix[1:].lower()
            if fmt not in FORMATS:raise ValueError('Resolved source must be SRT or VTT.')
            events=decode(read(source,1_000_000),fmt);original=semantic(events);row['cues']=len(events)
            right=0
            for i,(s,e,t) in enumerate(original,1):
                if s<0 or s>=e or s<right:raise ValueError(f'Cue #{i} overlaps, is out of order, or has invalid duration.')
                if e>max_end:raise ValueError(f'Cue #{i} ends at {e:,} ms, after the {max_end:,} ms delivery limit.')
                if not t.strip() or any(unicodedata.category(x)=='Cc' and x not in '\n\t' for x in t):raise ValueError(f'Cue #{i} has empty or unsupported text.')
                right=e
            row['first_ms']=original[0][0];row['end_ms']=right
            each={}
            for outfmt in FORMATS:
                result=events.to_string(outfmt)
                replay=decode(result,outfmt)
                if semantic(replay)!=original:raise ValueError(f'{outfmt.upper()} export changed cue count, time or visible text on round trip.')
                each[f'{lang}.{outfmt}']=result
            row['outputs']=list(each);payload.update(each)
        except (OSError,ValueError,pysubs2.UnknownFPSError,pysubs2.FormatAutodetectionError) as e:
            row['error']=str(e) if isinstance(e,ValueError) and not isinstance(e,UnicodeError) else 'Cannot read the UTF-8 subtitle file.'
    data['passed']=all(not t['error'] for t in data['tracks'])
    if not data['passed']:
        for t in data['tracks']:t['outputs']=[]
    return data,payload if data['passed'] else {}


def dump(data):return json.dumps(data,ensure_ascii=False,indent=2)+'\n'


def publish(target,data,payload):
    # Exclusive directory reservation prevents replacing an existing export.
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='.captions-') as tmp:
        temp=Path(tmp)
        for name,body in payload.items():(temp/name).write_text(body,encoding='utf-8')
        (temp/'manifest.json').write_text(dump(data),encoding='utf-8')
        target.mkdir()
        try:
            for f in sorted(temp.iterdir(),key=lambda p:p.name=='manifest.json'):f.rename(target/f.name)
        except OSError:
            shutil.rmtree(target);raise


def render(data):
    rows=[]
    for x in data['tracks']:
        e=lambda v:escape(str(v),quote=True)
        metric=f"{x['cues']} cues · {x['first_ms']:,}–{x['end_ms']:,} ms" if x['end_ms'] is not None else f"{x['cues']} parsed cues"
        note=x['error'] or (', '.join(x['outputs']) if x['outputs'] else 'Verified, but withheld because another track failed.')
        rows.append(f'<article><h2>{e(x["locale"])} <small>{e(x["input"])}</small></h2><p>{e(metric)}</p><p class="{"error" if x["error"] else "ok"}">{e(note)}</p></article>')
    heading='PACKAGE READY' if data['passed'] else 'PACKAGE BLOCKED'
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Subtitle Export Pack</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#121d31;color:#eff5ff;font:16px/1.5 system-ui}}main{{max-width:910px;margin:auto;padding:1.65rem 1rem}}h1{{font-size:clamp(2.1rem,6vw,3.3rem);margin:.3rem 0}}h2{{margin:.12rem 0;font-size:1.3rem}}small,p{{color:#c5d5e8}}p{{margin:.45rem 0}}small{{font-size:.85rem}}.tag,.ok{{color:#abefdb}}.error{{color:#ffc6d3}}article,.badge{{background:#1d304a;border:1px solid #466785;border-radius:.65rem;padding:.65rem .9rem}}article{{margin:.65rem 0;overflow-wrap:anywhere}}.badge{{display:inline-block;margin:.55rem 0;font-weight:700}}
</style></head><body><main><div class="tag">pysubs2 extension · Offline multilingual delivery</div><h1>Subtitle Export Pack</h1><div class="badge">{heading}</div><p>{len(data['tracks'])} tracks · {sum(len(x['outputs']) for x in data['tracks'])} exported caption files · delivery limit {data['max_end_ms']:,} ms</p>{''.join(rows)}<p>Each exported format must round-trip with the same cue times and visible text. Styling and advanced WebVTT features are outside this export.</p></main></body></html>'''


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('spec',type=Path);p.add_argument('output',type=Path);p.add_argument('--html',type=Path);a=p.parse_args(argv)
    try:
        root=a.root.resolve(strict=True);target=a.output.absolute();spec=a.spec.resolve(strict=True);html=a.html.resolve() if a.html else None
        rt=target.resolve();
        if not root.is_dir() or target.exists() or target.is_symlink() or rt.is_relative_to(root) or spec.is_relative_to(rt):raise ValueError('Use a new output directory outside the source folder.')
        if html and (html==spec or html.is_relative_to(root) or html.is_relative_to(rt) or html.exists()):raise ValueError('Give a new HTML report path outside the inputs and package.')
        tracks,max_end=specification(spec);data,payload=prepare(root,tracks,max_end)
        if data['passed']:publish(target,data,payload)
        if html:
            with html.open('x',encoding='utf-8') as f:f.write(render(data))
        print(f"{'READY' if data['passed'] else 'BLOCKED'} | {len(tracks)} tracks | {len(payload)} caption files")
        return 0 if data['passed'] else 1
    except (OSError,ValueError,RecursionError) as e:p.exit(2,f'Input or output error: {e}\n')

if __name__=='__main__':raise SystemExit(main())
