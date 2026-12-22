from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

import pysubs2
from subtitle_speaker_continuity import Cue, aliases, audit, extract


class ContinuityTests(unittest.TestCase):
    def test_roundtrip_actual_ass_and_srt_explicit_unicode_alias(self):
        mapping=aliases({'Lina':['لينا'],'Café':['Cafe\u0301']})
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            a=pysubs2.SSAFile();a.events=[pysubs2.SSAEvent(start=200,end=1400,name='لينا',text='مرحبا'),
                pysubs2.SSAEvent(start=2000,end=3000,name='Unassigned',text='Café: title'),
                pysubs2.SSAEvent(start=500,end=900,name='Café',type='Comment',text='not dialogue')]
            b=pysubs2.SSAFile();b.events=[pysubs2.SSAEvent(start=230,end=1310,text='LINA: Hello'),
                pysubs2.SSAEvent(start=2000,end=2950,text='Cafe\u0301：Welcome')]
            a.save(str(root/'reference.ass'));b.save(str(root/'other.srt'))
            rows=extract(root/'reference.ass',mapping);translated=extract(root/'other.srt',mapping)
            self.assertEqual([r.speaker for r in rows],['Lina',None]);self.assertEqual([r.speaker for r in translated],['Lina','Café'])
            self.assertEqual(audit(rows,translated,[])['summary'],{'match':1,'unknown_speaker':1})

    def test_resolves_unique_match_not_multiple_candidates(self):
        ref=[Cue(1,0,1200,'Lina'),Cue(2,200,600,'Mina')]
        result=audit(ref,[Cue(1,200,600,'Mina'),Cue(2,800,1000,'Mina'),Cue(3,1500,1600,'Mina')],[])
        self.assertEqual(result['summary'],{'ambiguous_timed_match':1,'different_speaker_overlap':1,'no_timed_match':1,'speaker_disagreement':1})
        self.assertEqual(result['records'][0]['overlap_ms'],400)

    def test_half_open_cut_and_invalid_time(self):
        result=audit([Cue(1,0,1000,'A'),Cue(2,1000,2000,'B'),Cue(3,1900,2100,'A')],
                     [Cue(1,-5,-2,'A'),Cue(2,5200,5200,'B')],[1000,2000])
        self.assertEqual(result['summary'],{'different_speaker_overlap':1,'scene_crossing':1,'unknown_timing':2})
        self.assertEqual([r['cuts_ms'] for r in result['records'] if r['kind']=='scene_crossing'],[[2000]])

    def test_minimum_threshold_and_earlier_long_candidate(self):
        ref=[Cue(1,0,400,'A'),Cue(2,800,900,'B')]
        other=[Cue(1,100,1000,None),Cue(2,800,900,'B'),Cue(3,850,950,'B')]
        self.assertEqual(audit(ref,other,[],50)['summary'],{'match':2,'no_timed_match':1})
        self.assertEqual(audit(ref,other,[],51)['summary'],{'match':1,'no_timed_match':2})

    def test_alias_and_policy_validation(self):
        with self.assertRaises(ValueError): aliases({'Café':[],'B':['Cafe\u0301']})
        with self.assertRaises(ValueError): audit([],[],[3,1])
        with self.assertRaises(ValueError): audit([],[],[0,0])

    def test_cli_strict_runs_real_caption_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            script=Path(__file__).with_name('subtitle_speaker_continuity.py')
            (root/'a.srt').write_text('1\n00:00:00,100 --> 00:00:01,000\nA: Hi\n',encoding='utf-8')
            (root/'b.srt').write_text('1\n00:00:00,100 --> 00:00:01,000\nB: Hi\n',encoding='utf-8')
            (root/'policy.json').write_text(json.dumps({'speakers':{'A':[],'B':[]}}),encoding='utf-8')
            run=subprocess.run([sys.executable,str(script),'a.srt','b.srt','--policy','policy.json','--strict'],cwd=root,capture_output=True,text=True,check=False)
            self.assertEqual(run.returncode,2)
            self.assertEqual(json.loads(run.stdout)['summary'],{'speaker_disagreement':1})


if __name__=='__main__':unittest.main()
