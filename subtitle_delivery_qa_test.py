# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from subtitle_delivery_qa import main,cuefile,report,render

CFG={'cps':20,'min_ms':700,'gap_ms':2800,'lines':2,'coverage':.75,'strict':False}

def stamp(ms):
    secs,milli=divmod(ms,1000); m,s=divmod(secs,60);h,m=divmod(m,60)
    return f'{h:02d}:{m:02d}:{s:02d},{milli:03d}'

def srt(p,rows):
    text='\n\n'.join(f'{n}\n{stamp(s)} --> {stamp(e)}\n{t}' for n,s,e,t in rows)
    p.write_bytes(('\ufeff'+text.replace('\n','\r\n')+'\r\n').encode('utf-8'));return p

PRIMARY=[(1,0,1800,'Set the lights.'),(2,2200,4200,'Keep the camera steady.'),(3,4700,6400,'Leave room for credits.')]
ARABIC=[(1,0,900,'اضبط'),(2,900,1800,'الإضاءة'),(3,2200,4200,'ثبّت الكاميرا.'),(4,4700,6400,'اترك مساحة للأسماء.')]
BAD=[(1,0,1800,'Set the lights.'),(2,1600,1900,'A long subtitle that moves far too quickly.'),(3,5200,6400,'Leave room for credits.')]
BAD_AR=[(1,0,850,'اضبط الإضاءة.'),(2,2100,4000,'ثبّت الكاميرا.'),(3,6900,8100,'سطر زائد بلا مقابل.')]


def demo(folder):
    folder.mkdir(parents=True,exist_ok=True)
    for label,a,b,code in [('review',BAD,BAD_AR,1),('corrected',PRIMARY,ARABIC,0)]:
        primary=srt(folder/f'{label}-en.srt',a);other=srt(folder/f'{label}-ar.srt',b)
        outcome=main([str(primary),'--compare',str(other),'--html',str(folder/f'{label}.html'),'--json',str(folder/f'{label}.json'),'--strict'])
        assert outcome==code,(label,outcome)


class QA(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
    def load(self,name,rows):return cuefile(srt(self.p/name,rows))
    def test_binary_utf8_bom_crlf_arabic_and_split_alignment(self):
        en=self.load('en.srt',PRIMARY);ar=self.load('ar.srt',ARABIC);r=report(en,ar,CFG)
        self.assertTrue(r['passed']);self.assertEqual(r['issues'],[]);self.assertEqual(r['alignment'][0]['comparison'],[1,2]);self.assertEqual(r['alignment'][0]['coverage_pct'],100)
        self.assertIn('ثبّت الكاميرا.',render(r));self.assertIn('dir="auto"',render(r))
    def test_overlay_gap_reading_speed_and_missing_comparison(self):
        r=report(self.load('a.srt',BAD),self.load('b.srt',BAD_AR),CFG)
        self.assertFalse(r['passed']);self.assertTrue({'overlap','long_gap','fast','short','alignment_missing','alignment_partial','comparison_only'}<={i['code'] for i in r['issues']})
    def test_interval_union_does_not_count_double_or_touching(self):
        left=self.load('left.srt',[(1,0,4000,'Primary'),(2,4000,5000,'Boundary')]);right=self.load('right.srt',[(1,0,2100,'One'),(2,1000,2300,'Two')]);r=report(left,right,CFG)
        self.assertEqual(r['alignment'][0]['coverage_pct'],57.5);self.assertEqual(r['alignment'][1]['state'],'missing')
    def test_order_duplicates_zero_duration_and_render_escape(self):
        a=self.load('a.srt',[(9,1000,2000,'<script>alert(0)</script>'),(9,100,100,'Zero')]);r=report(a,None,CFG)
        self.assertTrue({'out_of_order','duplicate_id','invalid_duration'}<={i['code'] for i in r['issues']});self.assertNotIn('<script>',render(r))
    def test_malformed_file_and_output_alias(self):
        raw=self.p/'malformed.srt';raw.write_text('1\n00:00:01,000 --> malformed\nText\n')
        with self.assertRaisesRegex(ValueError,'Malformed cue'):cuefile(raw)
        valid=srt(self.p/'ok.srt',PRIMARY);flag=valid.read_bytes()
        with self.assertRaises(SystemExit) as c:main([str(valid),'--html',str(valid)])
        self.assertEqual(c.exception.code,2);self.assertEqual(valid.read_bytes(),flag)
    def test_actual_report_exit_codes(self):
        demo(self.p);bad=json.loads((self.p/'review.json').read_text());corrected=json.loads((self.p/'corrected.json').read_text())
        self.assertEqual(bad['counts'],{'blocker':1,'warning':9});self.assertEqual(corrected['counts'],{'blocker':0,'warning':0})

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--demo':demo(Path(sys.argv[2]))
    else:unittest.main()
