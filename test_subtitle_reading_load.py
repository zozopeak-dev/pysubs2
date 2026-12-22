import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import pysubs2
from subtitle_reading_load import analyze,readable_chars,track_rows


def example(root):
    root.mkdir(parents=True,exist_ok=True)
    track_data={'en': ('srt',[(0,2000,'Short intro'),(2000,2700,'A very dense caption with several words'),(4500,6000,'Back again')]),
                'ar': ('ass',[(0,2000,'مقدمة قصيرة'),(1500,2200,r'{\i1}جملة طويلة جدا تحتاج إلى وقت أطول'),(4500,6200,'نعود الآن')])}
    tracks=[]
    for label,(fmt,entries) in track_data.items():
        ss=pysubs2.SSAFile();ss.events=[pysubs2.SSAEvent(start=a,end=b,text=t) for a,b,t in entries]
        path=root/f'{label}.{fmt}';ss.save(path);tracks.append(dict(label=label,file=path.name))
    tracks.append(dict(label='unavailable',file='missing.srt'))
    manifest=dict(start_ms=0,end_ms=6500,window_ms=1000,step_ms=500,burst_cps=14,tracks=tracks)
    (root/'capture.json').write_text(json.dumps(manifest),encoding='utf8')
    return manifest


class ReadingLoad(unittest.TestCase):
    def test_visible_estimate(self):
        self.assertEqual(readable_chars(' e\u0301 أَ 1\u200d '),3)

    def test_overlap_prorates_to_window(self):
        s=pysubs2.SSAFile();s.events=[pysubs2.SSAEvent(start=500,end=1500,text='a'*20)]
        rows=track_rows(s,0,2000,1000,500,14)
        self.assertEqual([r['estimated_cps'] for r in rows],[10,20,10,0]);self.assertEqual([r['state'] for r in rows],['steady','burst','steady','gap'])

    def test_source_unchanged_and_missing_not_gap(self):
        with TemporaryDirectory() as t:
            root=Path(t); m=example(root); before=(root/'ar.ass').read_bytes(); result=analyze(m,root)
            self.assertEqual((root/'ar.ass').read_bytes(),before)
            self.assertEqual(result['tracks']['unavailable'],dict(state='unmeasured',windows=[]))
            for label in ('en','ar'):
                states={w['state'] for w in result['tracks'][label]['windows']}
                self.assertEqual(states,{'steady','burst','gap'})

    def test_comments_empty_and_half_open_boundaries(self):
        ss=pysubs2.SSAFile();ss.events=[pysubs2.SSAEvent(start=0,end=1000,text='unseen',type='Comment'),
            pysubs2.SSAEvent(start=500,end=1000,text=' '),pysubs2.SSAEvent(start=1000,end=1500,text='read')]
        self.assertEqual([r['state'] for r in track_rows(ss,0,1500,500,500,12)],['gap','gap','steady'])

    def test_manifest_bounds_and_duplicate_labels(self):
        with TemporaryDirectory() as t:
            root=Path(t);m=example(root)
            with self.assertRaises(ValueError):analyze(dict(m,step_ms=1500),root)
            with self.assertRaises(ValueError):analyze(dict(m,tracks=m['tracks']+m['tracks'][:1]),root)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--demo':example(Path(sys.argv[2]))
    else:unittest.main()
