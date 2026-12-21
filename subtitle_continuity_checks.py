# SPDX-License-Identifier: MIT
"""Build a lane-aware, time-coded continuity review from local subtitle files."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from html import escape
import json
from math import ceil
from pathlib import Path
import unicodedata

import pysubs2

FORMATS={'.ass':'ass','.ssa':'ssa','.srt':'srt','.vtt':'vtt'}


def normalized(value):
    return ' '.join(unicodedata.normalize('NFC',value).split())


def visible_units(text):
    return sum(not c.isspace() and unicodedata.category(c)[0] not in ('C','M') for c in text)


def review(subs,maximum_cps=Fraction(20),minimum_ms=700,padding_ms=150):
    if not (1<=maximum_cps<=100 and 0<=minimum_ms<=10000 and 0<=padding_ms<=10000):
        raise ValueError('Use 1 to 100 CPS and timing options between 0 and 10000 ms')
    lanes=defaultdict(list);findings=[];groups=defaultdict(Counter);skipped=0;duplicates={}
    def add(kind,lane,idx,start,end,txt,note):
        findings.append(dict(kind=kind,lane=lane,cues=list(idx),start_ms=start,end_ms=end,text=txt,note=note))
        groups[lane][kind]+=1
    for num,cue in enumerate(subs,1):
        if not cue.is_text:skipped+=1;continue
        name=normalized(cue.name).casefold()
        lane=('Speaker: '+name) if name else 'Unnamed lane'
        c=normalized(cue.plaintext);s,e=cue.start,cue.end
        groups[lane]['cues']+=1
        if s<0 or e<=s:
            add('invalid timing',lane,[num],max(0,s),max(0,s,e),c,'Cue starts below zero or does not have positive duration');continue
        units=visible_units(c)
        if not units:
            add('empty text',lane,[num],s,e,c,'No visible text after parsing formatting')
        key=(lane,s,e,c)
        if c and key in duplicates:
            add('duplicate cue',lane,[duplicates[key],num],s,e,c,'Identical lane, decoded text and start/end times');continue
        duplicates[key]=num
        lanes[lane].append((s,e,num,c))
        required=max(minimum_ms,ceil(Fraction(units*1000)/maximum_cps))
        if units and e-s<required:
            add('short reading window',lane,[num],s,e,c,f'{e-s} ms available; {required} ms suggested for {units} visible units')
    for lane,cues in lanes.items():
        # Compare against the previous furthest-ending cue, so nested cues do not hide later collisions.
        previous=None
        for s,e,num,text in sorted(cues):
            if previous and s<previous[1]:
                end=min(e,previous[1]);add('same-lane overlap',lane,[previous[2],num],s,end,text,f'Same lane has concurrent cues for {end-s} ms')
            if previous is None or e>previous[1]:previous=(s,e,num,text)
    findings.sort(key=lambda r:(r['start_ms'],r['end_ms'],r['kind'],r['cues']))
    windows=[]
    for i,f in enumerate(findings,1):
        f['id']=i
        start=max(0,f['start_ms']-padding_ms);end=f['end_ms']+padding_ms
        if windows and start<=windows[-1]['end_ms']:
            windows[-1]['end_ms']=max(windows[-1]['end_ms'],end);windows[-1]['findings'].append(i)
        else:windows.append(dict(start_ms=start,end_ms=end,findings=[i]))
    return dict(lanes={k:dict(sorted(v.items())) for k,v in sorted(groups.items())},skipped_nontext=skipped,
                counts=dict(sorted(Counter(f['kind'] for f in findings).items())),findings=findings,windows=windows,
                settings=dict(max_cps=str(maximum_cps),minimum_ms=minimum_ms,padding_ms=padding_ms))


def tc(ms):
    sec,ms=divmod(ms,1000);minutes,sec=divmod(sec,60);hours,minutes=divmod(minutes,60)
    return f'{hours:02d}:{minutes:02d}:{sec:02d}.{ms:03d}'


def html_report(data):
    h=lambda v:escape(str(v))
    row=lambda *values:'<tr>'+''.join('<td>'+h(v)+'</td>' for v in values)+'</tr>'
    table=lambda headers,items:'<section><table><thead><tr>'+''.join('<th>'+h(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+items+'</tbody></table></section>'
    stats=data['counts'];keys=['same-lane overlap','duplicate cue','short reading window']
    cards=''.join(f'<article><b>{stats.get(k,0)}</b>{h(k.capitalize())}</article>' for k in keys)
    cards+=f'<article><b>{len(data["windows"])}</b>Suggested review ranges</article>'
    lanes=''.join(row(name,v['cues'],v.get('same-lane overlap',0),v.get('duplicate cue',0),v.get('short reading window',0),v.get('empty text',0)+v.get('invalid timing',0)) for name,v in data['lanes'].items())
    windows=''.join(row(tc(w['start_ms']),tc(w['end_ms']),', '.join(map(str,w['findings']))) for w in data['windows']) or '<tr><td colspan="3">No review ranges needed.</td></tr>'
    findings=''.join(row(f['id'],f['lane'],f['kind'],', '.join(map(str,f['cues'])),f['text'],f['note']) for f in data['findings']) or '<tr><td colspan="6">No continuity findings.</td></tr>'
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Subtitle Continuity Checks</title><style>*{{box-sizing:border-box}}body{{margin:0;background:#0f1d31;color:#eff7ff;font:15px/1.5 system-ui}}main{{max-width:1200px;padding:26px 20px;margin:auto}}h1{{font-size:clamp(30px,5vw,48px);margin:.2rem 0}}small,b{{color:#a3e9ce}}p{{color:#c7daee}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:10px}}section,article{{background:#19324e;border:1px solid #3d5c79;border-radius:11px;padding:10px 14px}}b{{display:block;font-size:26px}}section{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;text-align:left}}th,td{{padding:9px 7px;border-bottom:1px solid #3d5c79;vertical-align:top;overflow-wrap:anywhere;unicode-bidi:plaintext}}th{{color:#c4edfc;white-space:nowrap}}</style><main><small>PYSUBS2 / EDITORIAL REVIEW</small><h1>Subtitle Continuity Checks</h1><p>Speaker lanes are checked independently. Unnamed cues share one lane. Skipped comments/drawings: {data['skipped_nontext']}.</p><div class="cards">{cards}</div><h2>Speaker lanes</h2>{table(('Lane','Cues','Overlaps','Duplicates','Short windows','Invalid/empty'),lanes)}<h2>Suggested review ranges</h2>{table(('Start (HH:MM:SS.mmm)','End (HH:MM:SS.mmm)','Finding IDs'),windows)}<h2>Findings</h2>{table(('ID','Lane','Type','Source cues','Text','Reason'),findings)}</main></html>'''


def load(path):
    fmt=FORMATS.get(path.suffix.lower())
    if fmt is None or not path.is_file():raise ValueError('Use a local ASS, SSA, SRT or WebVTT file')
    if path.stat().st_size>25*1024**2:raise ValueError('Subtitle file exceeds 25 MiB')
    subs=pysubs2.load(path,encoding='utf-8-sig',format_=fmt)
    if len(subs)>50000:raise ValueError('Subtitle file exceeds 50,000 events')
    if not any(c.is_text for c in subs):raise ValueError('No visible subtitle events found')
    return subs


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path)
    p.add_argument('--max-cps',type=Fraction,default=Fraction(20));p.add_argument('--min-ms',type=int,default=700);p.add_argument('--padding-ms',type=int,default=150)
    p.add_argument('--json',required=True,type=Path);p.add_argument('--html',required=True,type=Path);a=p.parse_args()
    try:
        if a.json.resolve()==a.html.resolve() or a.json.exists() or a.html.exists():raise ValueError('Choose two distinct, new output paths')
        result=review(load(a.input),a.max_cps,a.min_ms,a.padding_ms)
        with a.json.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,ensure_ascii=False)
        with a.html.open('x',encoding='utf-8') as f:f.write(html_report(result))
    except (OSError,ValueError,pysubs2.exceptions.Pysubs2Error) as error:p.error(str(error))
    print(f"{len(result['findings'])} continuity findings, {len(result['windows'])} editorial review ranges")

if __name__=='__main__':main()
