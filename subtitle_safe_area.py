# SPDX-License-Identifier: MIT
"""Estimate title-safe positioning of simple static ASS subtitles."""
import argparse
import json
import math
import re
from unicodedata import category, east_asian_width
import pysubs2

OVERRIDE = re.compile(r'\{([^{}]*)\}')
TAG = re.compile(r'\\(?:an[1-9]|pos\( *-?\d+(?:\.\d+)? *, *-?\d+(?:\.\d+)? *\))')


def estimate(subs, percent):
    if not 0<=percent<50: raise ValueError('Safe inset must be in [0, 50).')
    try:w,h=(int(subs.info[key]) for key in ('PlayResX','PlayResY'))
    except (KeyError,ValueError):raise ValueError('ASS needs explicit positive PlayResX and PlayResY.') from None
    if not (0<w<=32768 and 0<h<=32768):raise ValueError('Invalid ASS canvas size.')
    safe=(w*percent/100,h*percent/100,w*(100-percent)/100,h*(100-percent)/100)
    rows=[]
    for i,event in enumerate(subs.events,1):
        if event.is_comment:continue
        row={'cue':i,'text':event.plaintext,'start_ms':event.start,'status':'unmeasured'};rows.append(row)
        style=subs.styles.get(event.style);tags=[]
        for block in OVERRIDE.findall(event.text):
            if TAG.sub('',block).strip():break
            tags.extend(TAG.findall(block))
        else:
            if style and not (style.drawing or style.angle or style.borderstyle!=1 or '\\n' in event.text or event.is_drawing):
                align=[int(t[-1]) for t in tags if t.startswith('\\an')];pos=[t for t in tags if t.startswith('\\pos')]
                size=(style.fontsize,style.scalex,style.scaley,style.outline,style.shadow,style.spacing)
                if len(align)<=1 and len(pos)<=1 and all(math.isfinite(v) and abs(v)<=32768 for v in size) and min(size[:3])>0:
                    alignment=align[0] if align else int(style.alignment)
                    if alignment in range(1,10):
                        c,r=(alignment-1)%3,(alignment-1)//3
                        left,right,vert=(getattr(event,k) or getattr(style,k) for k in ('marginl','marginr','marginv'))
                        x,y=(left,(left+w-right)/2,w-right)[c],(h-vert,h/2,vert)[r]
                        if pos:x,y=map(float,pos[0][5:-1].split(','))
                        lines=event.plaintext.split('\n'); units=lambda s:sum(0 if category(ch)[0]=='M' or category(ch)=='Cf' else .34 if ch.isspace() else 1 if east_asian_width(ch) in 'WF' else .62 for ch in s)
                        scale=style.fontsize*style.scalex/100
                        tw=max(units(line)*scale+max(0,len(line)-1)*style.spacing for line in lines)
                        th=len(lines)*1.2*style.fontsize*style.scaley/100
                        if min(tw,th)>0 and all(math.isfinite(v) for v in (x,y)) and (pos or tw<=w-left-right):
                            pad=abs(style.outline)+abs(style.shadow);start=x-tw*c/2;top=y-th*(2-r)/2
                            bound=(start-pad,top-pad,start+tw+pad,top+th+pad)
                            edges=[name for name,b,s,sign in zip(('left','top','right','bottom'),bound,safe,(-1,-1,1,1)) if (b-s)*sign>0]
                            row.update(status='estimated edge risk' if edges else 'within estimate',box=[round(x,2) for x in bound],edges=edges);continue
        row['reason']='Unsupported tags, style, automatic wrapping, or empty text.'
    return {'canvas':[w,h],'safe_box':[round(x,2) for x in safe],'cues':rows}


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('ass');ap.add_argument('--inset',type=float,default=10);a=ap.parse_args()
    try:out=estimate(pysubs2.load(a.ass,encoding='utf-8-sig',format_='ass'),a.inset)
    except (OSError,ValueError,pysubs2.exceptions.Pysubs2Error) as exc:ap.exit(2,f'Cannot review: {exc}\n')
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
