# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from subtitle_export_pack import decode,main,prepare,semantic,specification

EN='1\n00:00:00,000 --> 00:00:01,250\nCheck the frame.\n\n2\n00:00:01,500 --> 00:00:03,000\nReady for review.\n'
AR='WEBVTT\n\n00:00.000 --> 00:01.250\nراجع الإطار.\n\n00:01.500 --> 00:03.000\nجاهز للمراجعة.\n'


def setup(path):
    sources=path/'inputs';sources.mkdir(parents=True,exist_ok=True)
    (sources/'en.srt').write_text(EN,encoding='utf-8-sig');(sources/'ar.vtt').write_text(AR,encoding='utf-8')
    spec=path/'tracks.json';spec.write_text(json.dumps({'tracks':[{'locale':'EN','file':'en.srt'},{'locale':'ar','file':'ar.vtt'}],'max_end_ms':3200}));return sources,spec


def demo(path):
    root,spec=setup(path)
    for label,ar,code in (('blocked',AR.replace('00:03.000','00:03.800'),1),('ready',AR,0)):
        (root/'ar.vtt').write_text(ar,encoding='utf-8');out=path/label
        assert main([str(root),str(spec),str(out),'--html',str(path/f'{label}.html')])==code
        assert out.is_dir()==(code==0)


class Pack(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup);self.p=Path(temp.name);self.root,self.spec=setup(self.p)
    def test_mixed_format_rtl_and_four_exact_round_trips(self):
        demo(self.p);out=self.p/'ready';m=json.loads((out/'manifest.json').read_text())
        self.assertEqual(sorted(x.name for x in out.iterdir()),['ar.srt','ar.vtt','en.srt','en.vtt','manifest.json'])
        for locale,input,fmt in [('ar',AR,'vtt'),('en',EN,'srt')]:
            for kind in ('srt','vtt'):
                self.assertEqual(semantic(decode((out/f'{locale}.{kind}').read_text(),kind)),semantic(decode(input,fmt)))
        self.assertEqual([(x['cues'],x['end_ms']) for x in m['tracks']],[(2,3000),(2,3000)]);self.assertFalse((self.p/'blocked').exists())
    def test_bad_headers_and_overlap(self):
        with self.assertRaisesRegex(ValueError,'plain WEBVTT'):decode(AR.replace('WEBVTT','WEBVTT example'),'vtt')
        with self.assertRaisesRegex(ValueError,'unsupported cue'):decode(AR.replace('00:03.000','00:03.000 align:start'),'vtt')
        (self.root/'ar.vtt').write_text(AR.replace('00:01.500','00:01.000'));m,data=prepare(self.root,*specification(self.spec))
        self.assertFalse(m['passed']);self.assertIn('overlaps',m['tracks'][1]['error']);self.assertEqual(data,{})
    def test_missing_and_outside_sources_do_not_export_other_tracks(self):
        outside=self.p/'outside.srt';outside.write_text(EN);link=self.root/'linked.srt';link.symlink_to(outside)
        m,data=prepare(self.root,{'en':'en.srt','fr':'linked.srt','ar':'missing.vtt'},3200)
        self.assertFalse(m['passed']);self.assertTrue(all(not x['outputs'] for x in m['tracks']));self.assertIn('within',m['tracks'][1]['error']);self.assertEqual(data,{})
    def test_bad_manifest_and_existing_output(self):
        out=self.p/'existing';out.mkdir();(out/'keep.txt').write_text('original')
        with self.assertRaises(SystemExit) as e:main([str(self.root),str(self.spec),str(out)])
        self.assertEqual(e.exception.code,2);self.assertEqual((out/'keep.txt').read_text(),'original')
        self.spec.write_text('{"tracks":[{"locale":"ar","file":"ar.vtt"},{"locale":"AR","file":"en.srt"}],"max_end_ms":6000}')
        with self.assertRaisesRegex(ValueError,'Duplicate locale'):specification(self.spec)
    def test_cli_refuses_report_in_inputs(self):
        p=self.root/'en.srt';before=p.read_bytes()
        with self.assertRaises(SystemExit) as e:main([str(self.root),str(self.spec),str(self.p/'new'),'--html',str(p)])
        self.assertEqual(e.exception.code,2);self.assertEqual(p.read_bytes(),before);self.assertFalse((self.p/'new').exists())

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--demo':demo(Path(sys.argv[2]))
    else:unittest.main()
