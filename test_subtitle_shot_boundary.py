# SPDX-License-Identifier: MIT
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys
import unittest

import pysubs2

from subtitle_shot_boundary import near, read_cuts, review


def example(root):
    sub = root / 'scene.srt'
    cut = root / 'cuts.csv'
    sub.write_text('''1
00:00:00,480 --> 00:00:01,250
Crossing the opening shot cut

2
00:00:01,310 --> 00:00:01,940
A short pause after the previous cue

3
00:00:02,000 --> 00:00:02,450
Starts exactly on a cut

4
00:00:03,210 --> 00:00:03,850
Clean timing in the last shot
''', encoding='utf-8')
    cut.write_text('cut_ms\n1000\n2000\n3000\n',encoding='utf-8')
    return sub, cut


class ShotBoundary(unittest.TestCase):
    def test_half_open_edges_and_signed_near_distance(self):
        e = pysubs2.SSAEvent(start=1000, end=1940, text='cue')
        row = review([e], [1000,1500,2000])['cues'][0]
        self.assertEqual(row['crossed_cut_ms'], [1500])
        self.assertEqual(row['flags'], ['crossing','on_cut','near_edge'])
        self.assertEqual(row['edge_matches']['end']['edge_minus_cut_ms'], -60)
        self.assertEqual(near([960,1040], 1000, 40)['cut_ms'], 960)
        self.assertIsNone(near([960,1040], 1000, 39))

    def test_overlapping_cues_do_not_create_fake_gap(self):
        events = [pysubs2.SSAEvent(start=s,end=e,text='cue') for s,e in ((100,900),(200,220),(250,280),(950,1050))]
        report = review(events,[1000]); self.assertEqual(report['summary']['short_gap'],1)
        self.assertEqual(report['cues'][-1]['gap_before_ms'],50)

    def test_invalid_and_comment_and_original_index(self):
        events = [pysubs2.SSAEvent(start=s,end=e,type=k,text='cue') for s,e,k in ((300,400,'Dialogue'),(0,800,'Comment'),(20,20,'Dialogue'))]
        report = review(events,[380]); self.assertEqual([r['cue'] for r in report['cues']],[3,1])
        self.assertEqual(report['cues'][0]['flags'],['invalid'])

    def test_cut_validation(self):
        with TemporaryDirectory() as td:
            p = Path(td)/'cuts.csv'
            for data in ('cut_ms\n', 'cut_ms\n20\n20\n','cut_ms\n0.5\n','other\n20\n','cut_ms\n30,40\n'):
                p.write_text(data)
                with self.assertRaises(ValueError):read_cuts(p)
            p.write_text('\ufeffcut_ms\n40\n0\n20\n',encoding='utf-8')
            self.assertEqual(read_cuts(p),[0,20,40])

    def test_example_through_parser_and_cli(self):
        with TemporaryDirectory() as td:
            sub, cut = example(Path(td)); before = (sub.read_bytes(),cut.read_bytes())
            cli = Path(__file__).with_name('subtitle_shot_boundary.py')
            proc = subprocess.run([sys.executable,str(cli),str(sub),str(cut)],check=True,capture_output=True)
            self.assertEqual(json.loads(proc.stdout)['summary'],dict(cues=4,crossing=1,near_edge=1,on_cut=1,short_gap=2,invalid=0))
            self.assertEqual(before,(sub.read_bytes(),cut.read_bytes()))


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--example':
        path = Path(sys.argv[2]); path.mkdir(parents=True,exist_ok=True); example(path)
    else:
        unittest.main()
