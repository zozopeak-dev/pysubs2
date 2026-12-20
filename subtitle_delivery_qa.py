# SPDX-License-Identifier: MIT
"""Offline QA gate for one or two SRT exports. Does not edit the source files."""
from __future__ import annotations
from argparse import ArgumentParser
from html import escape
from io import StringIO
import json
from pathlib import Path
import re
import unicodedata
import pysubs2

STAMP=r'\d{2,3}:[0-5]\d:[0-5]\d,\d{3}'
TIMING=re.compile(rf'{STAMP}\s+-->\s+{STAMP}')


def cuefile(path):
    with path.open('rb') as f: raw=f.read(4_000_001)
    if len(raw)>4_000_000: raise ValueError('SRT exceeds the 4 MB limit.')
    text=raw.decode('utf-8-sig').replace('\r\n','\n').replace('\r','\n').strip()
    blocks=re.split(r'\n[ \t]*\n+',text) if text else []
    if not 1<=len(blocks)<=5000: raise ValueError('Expected 1 to 5,000 SRT cues.')
    ids=[]
    for n,block in enumerate(blocks,1):
        parts=block.splitlines()
        if len(parts)<3 or not re.fullmatch('[0-9]{1,9}',parts[0].strip()) or not TIMING.fullmatch(parts[1].strip()):
            raise ValueError(f'Malformed cue #{n}. Expected an integer ID, SRT timestamps, and text.')
        if len(block)>2300: raise ValueError(f'Cue #{n} exceeds the 2,300 character limit.')
        ids.append(int(parts[0]))
    events=pysubs2.SSAFile.from_file(StringIO(text+'\n'),format_='srt')
    if len(events)!=len(blocks): raise ValueError('Parser cue count differs from the source; check the SRT structure.')
    return [{'n':n,'id':i,'start_ms':ev.start,'end_ms':ev.end,'text':ev.plaintext} for n,(i,ev) in enumerate(zip(ids,events),1)]


def check(cues, cfg):
    notes=[]
    def add(c,code,level,detail): notes.append({'cue':c['n'],'code':code,'level':level,'detail':detail})
    right=None; prev=None; seen=set()
    for c in cues:
        s,e,t=c['start_ms'],c['end_ms'],c['text']; d=e-s
        if c['id'] in seen: add(c,'duplicate_id','warning','Cue ID is reused.')
        seen.add(c['id'])
        if prev is not None and s<prev: add(c,'out_of_order','blocker','Starts before the previous cue in file order.')
        prev=s
        lines=[line.strip() for line in t.splitlines() if line.strip()]
        chars=sum(not ch.isspace() and not unicodedata.category(ch).startswith(('M','C')) for ch in t)
        if not chars: add(c,'empty_text','blocker','No visible text after removing subtitle formatting.')
        if len(lines)>cfg['lines']: add(c,'line_count','warning',f'{len(lines)} lines; recommended maximum {cfg["lines"]}.')
        if d<=0: add(c,'invalid_duration','blocker','End must be after start.');continue
        if d<cfg['min_ms']: add(c,'short','warning',f'{d} ms; recommended minimum {cfg["min_ms"]} ms.')
        speed=1000*chars/d
        if speed>cfg['cps']: add(c,'fast','warning',f'{speed:.1f} visible characters/s; recommended maximum {cfg["cps"]:g}.')
    for c in sorted(cues,key=lambda r:(r['start_ms'],r['n'])):
        s,e=c['start_ms'],c['end_ms']
        if e<=s:continue
        if right is not None:
            if s<right: add(c,'overlap','blocker',f'Overlaps previous coverage by {min(e,right)-s} ms.')
            elif s-right>cfg['gap_ms']: add(c,'long_gap','warning',f'{s-right:,} ms without a cue; check whether the silence is intentional.')
        right=max(right,e) if right is not None else e
    return sorted(notes,key=lambda q:(q['cue'],q['level'],q['code']))


def align(a,b,cfg):
    left=sorted((c for c in a if c['end_ms']>c['start_ms']),key=lambda c:(c['start_ms'],c['n']))
    right=sorted((c for c in b if c['end_ms']>c['start_ms']),key=lambda c:(c['start_ms'],c['n']))
    pairs=[]; hits=set(); floor=0; work=0
    for c in left:
        s,e=c['start_ms'],c['end_ms']
        while floor<len(right) and right[floor]['end_ms']<=s:floor+=1
        m=[]; overlap=0; last=s
        for j in range(floor,len(right)):
            r=right[j]; rs,re_=r['start_ms'],r['end_ms']
            if rs>=e:break
            work+=1
            if work>300_000:raise ValueError('Too many overlapping cues to align; fix heavy overlaps or split the track.')
            if re_<=s:continue
            hits.add(r['n']);m.append(r['n']);lo=max(s,rs);hi=min(e,re_)
            overlap+=max(0,hi-max(last,lo));last=max(last,hi)
        coverage=overlap/(e-s)
        state='aligned' if coverage>=cfg['coverage'] else 'partial' if m else 'missing'
        pairs.append({'primary':c['n'],'comparison':m,'coverage_pct':round(coverage*100,1),'state':state})
    return pairs,[r['n'] for r in right if r['n'] not in hits]


def report(a,b,cfg):
    issues=[{'track':'primary',**q} for q in check(a,cfg)]
    pairs=[]; extra=[]
    if b is not None:
        issues += [{'track':'comparison',**q} for q in check(b,cfg)]
        pairs,extra=align(a,b,cfg)
        for p in pairs:
            if p['state']!='aligned':
                issues.append({'track':'primary','cue':p['primary'],'level':'warning','code':'alignment_'+p['state'], 'detail':f'{p["coverage_pct"]:g}% of cue time covered by comparison cues.'})
        for n in extra:issues.append({'track':'comparison','cue':n,'level':'warning','code':'comparison_only','detail':'No cue overlaps in the primary track.'})
    counts={level:sum(i['level']==level for i in issues) for level in ('blocker','warning')}
    return {'config':cfg,'primary':a,'comparison':b,'alignment':pairs,'comparison_only':extra,'issues':issues,'counts':counts,'passed':not (counts['blocker'] or cfg['strict'] and counts['warning'])}


def count_label(num, noun):
    return f'{num} {noun}' + ('s' if num!=1 else '')


def render(data):
    esc=lambda x:escape(str(x),quote=True)
    p={x['n']:x for x in data['primary']}; b={x['n']:x for x in data['comparison'] or []}; notes={}
    for x in data['issues']:notes.setdefault((x['track'],x['cue']),[]).append(x)
    aligned={r['primary']:r for r in data['alignment']};both=data['comparison'] is not None
    def block(c,side):
        if c is None:return '<p class="muted">No overlapping cue</p>'
        tags=''.join(f'<li class="{q["level"]}">{esc(q["detail"])}</li>' for q in notes.get((side,c['n']),[]))
        text=esc(c['text']) or '(empty text)'
        return f'<p class="muted">Cue {c["n"]} · {c["start_ms"]/1000:.3f}s–{c["end_ms"]/1000:.3f}s</p><p dir="auto" class="cue">{text}</p>'+ (f'<ul>{tags}</ul>' if tags else '')
    html=[]
    for n,cue in p.items():
        match=aligned.get(n,{});matches=match.get('comparison',[])
        rhs=''.join(block(b[j],'comparison') for j in matches[:4]) if matches else block(None,'comparison')
        if len(matches)>4:rhs+=f'<p class="muted">{len(matches)-4} more timing matches listed in the JSON report.</p>'
        if both and match:rhs=f'<b>{match["coverage_pct"]:g}% primary timing covered</b>'+rhs
        html.append('<article><div>'+block(cue,'primary')+'</div>'+('<div>'+rhs+'</div>' if both else '')+'</article>')
    for n in sorted(set(data['comparison_only'])|{j for j,c in b.items() if c['end_ms']<=c['start_ms']}):
        html.append('<article><div>'+block(None,'primary')+'</div><div>'+block(b[n],'comparison')+'</div></article>')
    status='BLOCKED' if not data['passed'] else 'PASS' if not data['counts']['warning'] else 'PASS WITH REVIEW'
    columns='dual' if both else ''
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Subtitle Delivery QA</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#102037;color:#f2f7ff;font:16px/1.5 system-ui}}main{{max-width:1070px;padding:1.7rem 1rem;margin:auto}}h1{{margin:.2rem 0;font-size:clamp(2rem,5vw,3.2rem);line-height:1.1}}p{{margin:.28rem 0}}.muted{{color:#bed1e6}}.mark,b{{color:#a5f0de}}.summary{{display:flex;flex-wrap:wrap;gap:.65rem;margin:1rem 0}}.summary span,article,.labels{{background:#1a2e48;border:1px solid #3d5877;border-radius:.65rem;padding:.6rem .8rem}}.labels,article{{display:grid;gap:.75rem;margin:.55rem 0}}.dual .labels,.dual article{{grid-template-columns:repeat(2,minmax(0,1fr))}}.dual article>div+div{{border-inline-start:1px solid #4b6684;padding-inline-start:.75rem}}.cue{{white-space:pre-wrap;overflow-wrap:anywhere}}ul{{padding-inline-start:1.1rem;margin:.35rem 0}}.blocker{{color:#ffc5ce}}.warning{{color:#ffe4a3}}footer{{margin:1rem 0;color:#bed1e6}}@media(max-width:510px){{main{{padding:.85rem .6rem}}.dual article>div+div{{padding-inline-start:.45rem}}article,.labels{{gap:.45rem;padding:.45rem}}}}
</style></head><body><main class="{columns}"><div class="mark">pysubs2 extension · Offline quality gate</div><h1>Subtitle Delivery QA</h1><div class="summary"><span><b>{status}</b></span><span>{count_label(len(p),'primary cue')}</span>{f'<span>{count_label(len(b),"comparison cue")}</span>' if both else ''}<span>{count_label(data['counts']['blocker'],'blocker')}</span><span>{count_label(data['counts']['warning'],'warning')}</span></div><p class="muted">Review side by side by cue time. Split or merged translations are allowed. Timing overlap does not verify translation quality.</p><div class="labels"><b>Primary track</b>{'<b>Comparison track</b>' if both else ''}</div>{''.join(html)}<footer>Reading speed is an approximate count of visible, non-whitespace characters. Gap and speed thresholds are editorial settings, not universal standards. No source files were changed.</footer></main></body></html>'''


def main(argv=None):
    p=ArgumentParser(description=__doc__);p.add_argument('primary',type=Path);p.add_argument('--compare',type=Path);p.add_argument('--json',type=Path);p.add_argument('--html',type=Path)
    p.add_argument('--max-cps',type=float,default=20);p.add_argument('--min-ms',type=int,default=700);p.add_argument('--gap-ms',type=int,default=2800);p.add_argument('--max-lines',type=int,default=2);p.add_argument('--min-coverage',type=float,default=.75);p.add_argument('--strict',action='store_true'); args=p.parse_args(argv)
    if not (1<=args.max_cps<=200 and 1<=args.min_ms<=20000 and 1<=args.gap_ms<=600000 and 1<=args.max_lines<=10 and 0<args.min_coverage<=1):p.error('Thresholds outside supported bounds.')
    try:
        inputs=[x.resolve() for x in (args.primary,args.compare) if x];outs=[x.resolve() for x in (args.json,args.html) if x]
        if len(set(inputs+outs))!=len(inputs+outs): raise ValueError('Use distinct input and report paths.')
        cfg={'cps':args.max_cps,'min_ms':args.min_ms,'gap_ms':args.gap_ms,'lines':args.max_lines,'coverage':args.min_coverage,'strict':args.strict}
        data=report(cuefile(args.primary),cuefile(args.compare) if args.compare else None,cfg)
        if args.json:args.json.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        if args.html:args.html.write_text(render(data),encoding='utf-8')
        print(f"{'PASS' if data['passed'] else 'BLOCKED'} | {count_label(len(data['primary']),'primary cue')} | {count_label(data['counts']['blocker'],'blocker')} | {count_label(data['counts']['warning'],'warning')}")
        return 0 if data['passed'] else 1
    except (OSError,ValueError) as e:p.exit(2,f'Input or report error: {e}\n')


if __name__=='__main__':raise SystemExit(main())
