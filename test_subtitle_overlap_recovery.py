# SPDX-License-Identifier: MIT
from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pysubs2 import SSAEvent, SSAFile, SSAStyle
from subtitle_overlap_recovery import compare, dialogue, main

ALLOWED={frozenset(('Main','Translation'))}


def save(path, times, ass=True, captions=None):
    sub=SSAFile()
    styles=('Main','Main','Main','Translation','Main')
    for style in set(styles):sub.styles[style]=SSAStyle()
    for i,(start,end) in enumerate(times):
        sub.append(SSAEvent(start=start,end=end,text=captions[i] if captions else f'Line {i+1}',style=styles[i%5],layer=int(i%5==3)))
    sub.save(str(path), format_='ass' if ass else 'srt')


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.folder=Path(tmp.name)

    def paired(self,a,b,ass=True):
        ext='ass' if ass else 'srt';paths=[self.folder/f'{x}.{ext}' for x in ('old','new')]
        for path,times in zip(paths,(a,b)):save(path,times,ass)
        return paths,compare(*(dialogue(path) for path in paths),ALLOWED if ass else set())

    def test_real_ass_intent_and_resolved_are_distinct(self):
        _,x=self.paired([(0,1000),(700,1800),(3000,4000),(3200,3600)],[(0,700),(700,1800),(3000,4000),(3200,3600)])
        self.assertEqual(x['counts'],{'intended simultaneous':1,'resolved':1});self.assertFalse(x['needs_review'])
        self.assertEqual(x['pairs'][0],{'cue_pair':[1,2],'state':'resolved','before_ms':300,'after_ms':None})

    def test_srt_partial_fix_worsening_and_introduced(self):
        _,x=self.paired([(0,1000),(600,1500),(2000,2800),(2600,3000),(3200,4000)],[(0,800),(600,1500),(2000,2900),(2500,3400),(3200,4000)],False)
        self.assertEqual(x['counts'],{'introduced':1,'reduced but unresolved':1,'worsened':1})
        self.assertTrue(x['needs_review'])

    def test_invalid_timing_does_not_get_resolution_credit(self):
        _,x=self.paired([(0,1000),(600,1500)],[(0,1000),(600,600)])
        self.assertEqual(x['counts'],{'unknown duration':1});self.assertEqual(x['after_invalid'],[2]);self.assertTrue(x['needs_review'])

    def test_identity_change_and_duplicates_are_not_matched_as_fixes(self):
        a=[SSAEvent(start=0,end=1500,text='Repeated'),SSAEvent(start=800,end=1900,text='Repeated')]
        b=[c.copy() for c in a];b[0].end=800
        self.assertEqual(compare(a,b)['counts'],{'ambiguous cue identity':1})
        b[0].text='Different';self.assertEqual(compare(a,b)['comparison'],'unknown')

    def test_strict_cli_writes_only_new_output(self):
        (a,b),_=self.paired([(0,1000),(700,1400)],[(0,850),(700,1400)],False)
        output=self.folder/'report.json';before=a.read_bytes()
        command=[str(a),str(b),'--strict','--output',str(output)]
        self.assertEqual(main(command),2)
        self.assertEqual(json.loads(output.read_text())['counts'],{'reduced but unresolved':1})
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):main(command)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):main(command[:-1]+[str(a)])
        self.assertEqual(a.read_bytes(),before)

    def test_touching_and_zero_duration_not_real_overlaps(self):
        _,x=self.paired([(0,1000),(1000,1400),(1700,1700)],[(0,1000),(1000,1400),(1700,1700)],False)
        self.assertFalse(x['pairs']);self.assertEqual(x['after_invalid'],[3]);self.assertTrue(x['needs_review'])
