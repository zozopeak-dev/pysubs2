# SPDX-License-Identifier: MIT
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from subtitle_safe_retime import checked_source, checked_bytes, retime
from pysubs2 import SSAEvent, SSAFile

SRT = '1\n00:00:00,120 --> 00:00:01,340\nابدأ من هنا\n\n2\n00:00:01,500 --> 00:00:02,250\nCheck the red marker.\n\n3\n00:00:03,000 --> 00:00:04,750\nتم التحقق\nReview complete.\n'
VTT = 'WEBVTT\n\n' + SRT.replace(',', '.')

class TestRetime(unittest.TestCase):
    def test_bilingual_roundtrip(self):
        for source, fmt in [(SRT, 'srt'), (VTT, 'vtt')]:
            subs = checked_source(source, fmt)
            rows, defects = retime(subs, Fraction(1001, 1000), 180)
            self.assertEqual(defects, [])
            result = checked_source(checked_bytes(subs, rows, fmt).decode(), fmt)
            self.assertEqual([(c.start,c.end) for c in result],[(300,1521),(1682,2432),(3183,4935)])
            self.assertEqual([c.plaintext for c in result], [c.plaintext for c in subs])

    def test_nested_overlap_and_touch(self):
        subs = SSAFile()
        for a,b in [(0,100),(8,12),(15,20),(100,120)]:
            subs.append(SSAEvent(start=a,end=b,text='a'))
        self.assertEqual(retime(subs)[1], ['Cues 1 and 2: overlap by 4 ms','Cues 1 and 3: overlap by 5 ms'])

    def test_exact_anchor_and_half_even(self):
        subs = SSAFile()
        subs.append(SSAEvent(start=99,end=107,text='a'))
        self.assertEqual(retime(subs,Fraction(1,2),0,100)[0][0][3:5],(100,104))

    def test_collapse_and_negative(self):
        subs = checked_source(SRT,'srt')
        self.assertIn('Cue 1: starts before zero (-130 ms)',retime(subs, offset=-250)[1])
        self.assertTrue(any('collapses' in e for e in retime(subs,Fraction(1,100000))[1]))

    def test_reject_source_features_before_loss(self):
        for value, fmt in [(VTT.replace('00:00:01.340','00:00:01.340 align:start'),'vtt'),
                           ('WEBVTT\n\nNOTE Cues\n\n'+VTT.split('\n\n',1)[1],'vtt'),
                           (SRT.replace('Check','<b>Check</b>'),'srt')]:
            with self.assertRaises(ValueError): checked_source(value,fmt)

    def test_cli_blocks_invalid_export_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); src=base/'input.srt'; dst=base/'out.srt'; html=base/'check.html'
            src.write_text(SRT,encoding='utf-8')
            cmd=[sys.executable,str(Path(__file__).with_name('subtitle_safe_retime.py')),str(src),'--output',str(dst)]
            bad=subprocess.run(cmd+['--offset-ms=-250','--report',str(html)],capture_output=True)
            self.assertEqual(bad.returncode,2,bad.stderr)
            self.assertIn('BLOCKED',html.read_text())
            self.assertFalse(dst.exists())
            good=subprocess.run(cmd+['--offset-ms=180'],capture_output=True)
            self.assertEqual(good.returncode,0,good.stderr)
            written=dst.read_bytes()
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,2)
            self.assertEqual(dst.read_bytes(),written)
            self.assertEqual(src.read_text(),SRT)

if __name__ == '__main__': unittest.main()
