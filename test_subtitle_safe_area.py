# SPDX-License-Identifier: MIT
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys
import unittest
import pysubs2
from subtitle_safe_area import estimate


def example(path):
    s=pysubs2.SSAFile();s.info.update(PlayResX='640',PlayResY='360')
    s.styles['Default'].fontsize=24;s.styles['Default'].marginv=54
    s.events=[pysubs2.SSAEvent(start=i*1500,end=i*1500+1200,text=t) for i,t in enumerate([
        'Welcome to the workshop',r'{\an7\pos(38,32)}مرحبا بكم',r'{\move(20,40,300,200)}Moving title'])]
    s.save(str(path),format_='ass');return s

class SafeArea(unittest.TestCase):
    def setUp(self):self.t=TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=Path(self.t.name)/'trial.ass';self.s=example(self.p)
    def test_static_english_and_arabic(self):
        a,b,c=estimate(self.s,10)['cues'];self.assertEqual(a['status'],'within estimate');self.assertEqual(b['edges'],['left','top']);self.assertEqual(c['status'],'unmeasured')
    def test_explicit_position_and_supported_alignment(self):
        self.s.events[1].text=r'{\an5\pos(320,180)}Same center';a=estimate(self.s,10)['cues'][1];x1,y1,x2,y2=a['box'];self.assertAlmostEqual((x1+x2)/2,320);self.assertAlmostEqual((y1+y2)/2,180)
    def test_unsupported_transforms_and_wrap(self):
        for text in (r'{\t(0,300,\fs90)}Animated','w'*100,r'{\an7\an3}Ambiguous',r'A\nB'):
            self.s.events[0].text=text;self.assertEqual(estimate(self.s,10)['cues'][0]['status'],'unmeasured')
    def test_missing_canvas(self):
        del self.s.info['PlayResX']
        with self.assertRaises(ValueError):estimate(self.s,10)
    def test_real_parser_and_no_input_write(self):
        cli=Path(__file__).with_name('subtitle_safe_area.py');before=self.p.read_bytes()
        report=json.loads(subprocess.check_output([sys.executable,str(cli),str(self.p)]));self.assertIn('مرحبا',report['cues'][1]['text']);self.assertEqual(report['safe_box'],[64,36,576,324]);self.assertEqual(before,self.p.read_bytes())

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--example':
        folder=Path(sys.argv[2]);folder.mkdir(parents=True,exist_ok=True);example(folder/'trial.ass')
    else:unittest.main()
