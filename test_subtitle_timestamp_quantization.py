# SPDX-License-Identifier: MIT
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from pysubs2 import SSAFile,SSAEvent
from subtitle_timestamp_quantization import audit,main


def fixture(times):
    sub=SSAFile()
    for i,(a,b) in enumerate(times):sub.append(SSAEvent(start=a,end=b,text=f'Caption {i+1}'))
    return sub


class QuantTests(unittest.TestCase):
    def test_ass_roundtrip_tolerated_beyond_and_collapsed(self):
        source=fixture([(0,400),(602,924),(1201,1204),(1805,2215)])
        got=audit(source,'ass',4)
        self.assertEqual([c['state'] for c in got['cues']],['unchanged','drift_within_tolerance','collapsed','drift_over_tolerance'])
        self.assertEqual(got['cues'][2]['roundtrip_ms'],[1200,1200]);self.assertEqual(source[2].end,1204)
    def test_srt_preserves_milliseconds_and_edges(self):
        source=fixture([(601,983),(988,1455)])
        got=audit(source,'srt',0);self.assertEqual(got['counts'],{'unchanged':2});self.assertFalse(got['adjacency_changes'])
    def test_gap_or_overlap_flattening_is_distinct_from_edge_drift(self):
        g=audit(fixture([(700,1001),(1004,1450),(1448,1870)]),'ass',5)
        self.assertEqual(g['counts'],{'drift_within_tolerance':3})
        self.assertEqual([x['state'] for x in g['adjacency_changes']],['gap_to_touching','overlap_to_touching']);self.assertEqual(g['comparison'],'review')
    def test_invalid_source_not_misclassified_as_export_damage(self):
        g=audit(fixture([(0,0),(1500,1300)]),'ass',4)
        self.assertEqual(g['counts'],{'invalid_source_timing':2})
    def test_visible_identity_change_and_empty_source_are_unknown(self):
        a=fixture([(0,1500)]);b=fixture([(0,1500)]);b[0].text='Other'
        with patch('subtitle_timestamp_quantization.pysubs2.SSAFile.from_string',return_value=b):
            self.assertEqual(audit(a,'ass',4)['comparison'],'unknown_identity')
        self.assertEqual(audit(SSAFile(),'srt',4)['comparison'],'no_text_cues')
    def test_cli_real_saved_source_and_unchanged_bytes(self):
        with TemporaryDirectory() as tmp:
            source=Path(tmp)/'trial.srt';fixture([(1201,1204)]).save(str(source));original=source.read_bytes()
            with redirect_stdout(StringIO()) as o:self.assertEqual(main([str(source),'--target','ass','--strict']),2)
            self.assertEqual(json.loads(o.getvalue())['counts'],{'collapsed':1});self.assertEqual(source.read_bytes(),original)
            with redirect_stdout(StringIO()):self.assertEqual(main([str(source),'--target','srt','--strict']),0)
