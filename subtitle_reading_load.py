"""Estimate reading load across overlapping subtitle time windows, offline."""
import argparse
from bisect import bisect_left
from fractions import Fraction
import json
from pathlib import Path
import unicodedata

import pysubs2


def readable_chars(text):
    # A simple visible-code-point estimate, not a grapheme or language reading model.
    normalized = unicodedata.normalize('NFC', text)
    return sum(not ch.isspace() and unicodedata.category(ch)[0] not in 'MC' for ch in normalized)


def track_rows(track, start, stop, window, step, threshold):
    cues = sorted((max(0,event.start), event.end, readable_chars(event.plaintext), event.end-event.start)
                  for event in track if event.is_text and event.end > max(event.start,0))
    starts = [cue[0] for cue in cues]
    prefix_end = []
    for _,end,_,_ in cues:
        prefix_end.append(max(end,prefix_end[-1] if prefix_end else 0))
    out = []
    for a in range(start,stop,step):
        b = min(stop,a+window)
        first = bisect_left(prefix_end,a+1)
        limit = bisect_left(starts,b)
        active = [(min(b,y)-max(a,x),chars,duration) for x,y,chars,duration in cues[first:limit]
                  if y>a and chars]
        rate = sum((Fraction(1000*span*chars,(b-a)*duration) for span,chars,duration in active),Fraction())
        verdict = 'gap' if not active else 'burst' if rate >= threshold else 'steady'
        out.append(dict(start_ms=a,end_ms=b,cues=len(active),estimated_cps=round(float(rate),2),state=verdict))
    return out


def analyze(manifest, root):
    start, stop = manifest.get('start_ms',0), manifest['end_ms']
    window, step = manifest['window_ms'], manifest['step_ms']
    threshold = Fraction(str(manifest['burst_cps']))
    if start < 0 or stop <= start or window <= 0 or not 0 < step <= window or threshold <= 0:
        raise ValueError('Invalid time range, window, step or threshold')
    if (stop-start+step-1)//step > 20000:
        raise ValueError('Limit the report to 20,000 windows')
    tracks = {}
    for spec in manifest['tracks']:
        label = spec['label']
        if label in tracks:
            raise ValueError('Track labels must be unique')
        path = (root/spec['file']).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError('Track files must be inside the manifest directory')
        try:
            parsed = pysubs2.load(path,encoding=spec.get('encoding','utf-8'))
        except (FileNotFoundError, UnicodeError, pysubs2.exceptions.Pysubs2Error):
            tracks[label] = dict(state='unmeasured',windows=[])
            continue
        tracks[label] = dict(state='measured',windows=track_rows(parsed,start,stop,window,step,threshold))
    return dict(range_ms=[start,stop],window_ms=window,step_ms=step,burst_cps=float(threshold),tracks=tracks)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest',type=Path)
    path=p.parse_args().manifest
    print(json.dumps(analyze(json.loads(path.read_text(encoding='utf8')),path.parent),indent=2,ensure_ascii=False))


if __name__ == '__main__':
    main()
