# SPDX-License-Identifier: MIT
"""Audit local subtitle timestamp changes after a real format serialization."""
import argparse
from collections import Counter
import json
from pathlib import Path

import pysubs2

TARGETS={'srt','ass'}


def phase(ms):return 'gap' if ms>0 else 'overlap' if ms<0 else 'touching'


def audit(source,target,tolerance):
    if target not in TARGETS or type(tolerance) is not int or not 0<=tolerance<=1000:
        raise ValueError('Choose ASS or SRT and a whole millisecond tolerance from 0 to 1000.')
    original=[e for e in source if e.is_text]
    serialized=source.to_string(target)
    derived=[e for e in pysubs2.SSAFile.from_string(serialized,format_=target) if e.is_text]
    if [e.plaintext for e in original]!=[e.plaintext for e in derived]:
        return {'target':target,'comparison':'unknown_identity','source_text_cues':len(original),'roundtrip_text_cues':len(derived),'tolerance_ms':tolerance}
    cues=[];adjacent=[]
    for i,(a,b) in enumerate(zip(original,derived),1):
        start,end=b.start-a.start,b.end-a.end
        if a.start<0 or a.end<=a.start:state='invalid_source_timing'
        elif b.end<=b.start:state='collapsed'
        elif not (start or end):state='unchanged'
        elif max(abs(start),abs(end))>tolerance:state='drift_over_tolerance'
        else:state='drift_within_tolerance'
        cues.append({'cue':i,'before_ms':[a.start,a.end],'roundtrip_ms':[b.start,b.end],'start_delta_ms':start,'end_delta_ms':end,'state':state})
    for i,(a,b) in enumerate(zip(original,original[1:]),1):
        a2,b2=derived[i-1:i+1]
        if any(e.start<0 or e.end<=e.start for e in (a,b,a2,b2)) or a.start>b.start or a2.start>b2.start:continue
        src=b.start-a.end;dst=b2.start-a2.end
        if phase(src)!=phase(dst):adjacent.append({'cue_pair':[i,i+1],'before_ms':src,'after_ms':dst,'state':phase(src)+'_to_'+phase(dst)})
    counts=dict(sorted(Counter(c['state'] for c in cues).items()))
    review=bool(adjacent or set(counts)&{'collapsed','drift_over_tolerance','invalid_source_timing'})
    return {'target':target,'comparison':'review' if review else 'within_policy' if cues else 'no_text_cues','tolerance_ms':tolerance,'cues':cues,'counts':counts,'adjacency_changes':adjacent}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path)
    p.add_argument('--target',required=True,choices=sorted(TARGETS));p.add_argument('--tolerance-ms',type=int,default=5);p.add_argument('--strict',action='store_true');a=p.parse_args(argv)
    try:
        if a.source.suffix.lower() not in {'.srt','.ass'}:raise ValueError('Source must be a saved ASS or SRT file.')
        source=pysubs2.load(str(a.source),encoding='utf-8-sig');out=audit(source,a.target,a.tolerance_ms)
    except (OSError,UnicodeError,ValueError,pysubs2.exceptions.Pysubs2Error) as ex:p.error(str(ex))
    print(json.dumps(out,ensure_ascii=False,indent=2));code={'review':2,'unknown_identity':3,'no_text_cues':3}.get(out['comparison'],0)
    return code if a.strict else 0


if __name__=='__main__':raise SystemExit(main())
