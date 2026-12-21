# SPDX-License-Identifier: MIT
from fractions import Fraction
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from pysubs2 import SSAFile,SSAEvent
from subtitle_continuity_checks import review,load,visible_units,html_report


def fixture(path,fixed=False):
    s=SSAFile()
    s.extend([SSAEvent(start=0,end=1400,name='Nora',text='Welcome aboard.'),
              SSAEvent(start=300,end=1500,name='Samir',text='أهلًا بكم.'),
              SSAEvent(start=1400 if fixed else 1000,end=2460,name='Nora',text='Keep the map open.'),
              SSAEvent(start=2600,end=4000 if fixed else 2800,name='Samir',text='تابع خطوات التسجيل الآن.')])
    if not fixed:s.append(SSAEvent(start=300,end=1500,name=' SAMIR ',text=r'{\i1}أهلًا بكم.{\i0}'))
    s.append(SSAEvent(start=310,end=990,name='Notes',text='Private editor comment',type='Comment'))
    s.save(path)


class Audit(unittest.TestCase):
    def test_real_ass_has_separate_bilingual_findings(self):
        with TemporaryDirectory() as t:
            p=Path(t)/'cue.ass';fixture(p);a=review(load(p))
        self.assertEqual(a['counts'],{'duplicate cue':1,'same-lane overlap':1,'short reading window':1})
        self.assertEqual(a['skipped_nontext'],1)
        self.assertEqual(len(a['windows']),2)
        self.assertEqual(a['windows'][0],{'start_ms':150,'end_ms':1650,'findings':[1,2]})
        self.assertEqual(a['windows'][1]['start_ms'],2450)
    def test_fixed_has_no_findings_despite_cross_lane_overlap(self):
        with TemporaryDirectory() as t:
            p=Path(t)/'cue.ass';fixture(p,True);a=review(load(p))
        self.assertEqual(a['counts'],{});self.assertEqual(a['windows'],[])
        self.assertEqual(set(a['lanes']),{'Speaker: nora','Speaker: samir'})
    def test_long_active_cue_detects_more_than_neighbor_and_touch_allowed(self):
        s=SSAFile()
        for start,end,txt in [(0,1000,'A'),(200,250,'B'),(300,500,'C'),(1000,1200,'D')]:s.append(SSAEvent(start=start,end=end,name='N',text=txt))
        a=review(s,maximum_cps=Fraction(100),minimum_ms=0)
        self.assertEqual([f['cues'] for f in a['findings']],[[1,2],[1,3]])
    def test_reading_units_respect_arabic_marks_and_exact_threshold(self):
        self.assertEqual(visible_units('أَهْلًا\u200f'),4)
        s=SSAFile();s.append(SSAEvent(start=0,end=400,text='أَهْلًا'));s.append(SSAEvent(start=1000,end=1399,text='أَهْلًا'))
        a=review(s,maximum_cps=Fraction(10),minimum_ms=0)
        self.assertEqual([f['cues'] for f in a['findings']],[[2]])
    def test_srt_vtt_unnamed_lane_and_parser_safety(self):
        with TemporaryDirectory() as t:
            d=Path(t);srt='1\n00:00:00,000 --> 00:00:01,500\nFirst line\n\n2\n00:00:01,000 --> 00:00:03,000\nسطر آخر\n'
            (d/'a.srt').write_text(srt,encoding='utf-8');(d/'a.vtt').write_text('WEBVTT\n\n'+srt.replace(',','.'),encoding='utf-8')
            for ext in ('srt','vtt'):
                a=review(load(d/('a.'+ext)));self.assertEqual(a['counts'],{'same-lane overlap':1});self.assertEqual(set(a['lanes']),{'Unnamed lane'})
            (d/'empty.srt').write_text('',encoding='utf-8')
            with self.assertRaises(ValueError):load(d/'empty.srt')
    def test_html_escapes_passed_through_cue_and_window_clamps(self):
        s=SSAFile();s.append(SSAEvent(start=10,end=50,name='N',text='<script>not markup</script>'))
        a=review(s);self.assertEqual(a['windows'][0]['start_ms'],0)
        self.assertNotIn('<script>not markup</script>',html_report(a));self.assertIn('&lt;script&gt;',html_report(a))


def demo(folder):
    folder.mkdir(parents=True,exist_ok=True)
    script=Path(__file__).with_name('subtitle_continuity_checks.py')
    for name,fixed in [('initial',False),('corrected',True)]:
        p=folder/(name+'.ass');fixture(p,fixed)
        subprocess.run([sys.executable,str(script),str(p),'--json',str(folder/(name+'.json')),'--html',str(folder/(name+'.html'))],check=True)

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--demo':demo(Path(sys.argv[2]))
    else:unittest.main()
