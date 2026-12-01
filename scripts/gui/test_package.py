"""Packager contract tests; these are not application screenshots or GUI evidence."""
import json
import struct
import tempfile
import unittest
from pathlib import Path
from package import build

class PackageTests(unittest.TestCase):
    def fixture(self, root, name='bad.png', width=390):
        (root/'capture.json').write_text(json.dumps({'id':1,'title':'test only','viewport':{'name':'desktop','width':1920,'height':1080},'files':[name],'layout':{}}))
        if '/' not in name:
            (root/name).write_bytes(b'\x89PNG\r\n\x1a\n'+b'\0'*8+struct.pack('>II',width,1080))

    def test_missing_views_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'parts').mkdir()
            with self.assertRaisesRegex(ValueError,'Missing/unexpected'):
                build(root/'parts',root/'output')

    def test_stage_one_missing_views_also_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'parts').mkdir()
            with self.assertRaisesRegex(ValueError,'Missing/unexpected'):
                build(root/'parts',root/'output',stage_one=True)

    def test_stage_one_does_not_replace_full_gallery_requirements(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);parts=root/'parts';parts.mkdir()
            for identity,viewport,width,height in [(i,v,w,h) for i in range(51,55) for v,w,h in [('desktop',1920,1080),('mobile',390,844)]]+[(55,'tablet',1024,768)]:
                stem=str(identity)+'-'+viewport
                name=stem+'-viewport.png'
                (parts/name).write_bytes(b'\x89PNG\r\n\x1a\n'+b'\0'*8+struct.pack('>II',width,height))
                (parts/(stem+'.json')).write_text(json.dumps({'id':identity,'title':'Packager fixture, not screenshot evidence','viewport':{'name':viewport,'width':width,'height':height},'files':[name],'layout':{'scrollWidth':width}}))
            build(parts,root/'review',stage_one=True)
            self.assertEqual(json.loads((root/'review/manifest.json').read_text())['captures'],9)
            with self.assertRaisesRegex(ValueError,'Missing/unexpected'):
                build(parts,root/'complete')

    def test_enterprise_review_requires_every_mode_and_preserves_full_contract(self):
        expected = ({(i,v,w,h) for i in [61,62,63] for v,w,h in [('desktop',1920,1080),('qhd',2560,1440),('tablet',1024,768),('mobile',390,844)]}
                    | {(i,v,w,h) for i in [64,65] for v,w,h in [('desktop',1920,1080),('qhd',2560,1440)]}
                    | {(66,v,w,h) for v,w,h in [('tablet',1024,768),('mobile',390,844)]}
                    | {(i,'desktop',1920,1080) for i in [71,72]})
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);parts=root/'parts';parts.mkdir()
            for identity,viewport,width,height in expected:
                stem=str(identity)+'-'+viewport
                name=stem+'-viewport.png'
                (parts/name).write_bytes(b'\x89PNG\r\n\x1a\n'+b'\0'*8+struct.pack('>II',width,height))
                (parts/(stem+'.json')).write_text(json.dumps({'id':identity,'title':'Packager fixture only, not rendered GUI','viewport':{'name':viewport,'width':width,'height':height},'files':[name],'layout':{'scrollWidth':width}}))
            build(parts,root/'enterprise',enterprise_dashboard=True)
            self.assertEqual(json.loads((root/'enterprise/manifest.json').read_text())['captures'],20)
            with self.assertRaisesRegex(ValueError,'Missing/unexpected'):
                build(parts,root/'full')
            (parts/'65-qhd.json').unlink()
            with self.assertRaisesRegex(ValueError,'Missing/unexpected'):
                build(parts,root/'missing',enterprise_dashboard=True)

    def test_rollout_requires_both_themes_every_resolution_and_zero_overflow(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);parts=root/'parts';parts.mkdir()
            for identity in range(1,43):
                for theme in ['dark','light']:
                    for viewport,width,height in [('desktop',1920,1080),('qhd',2560,1440),('tablet',1024,768),('mobile',390,844)]:
                        stem=f'{identity}-{theme}-{viewport}';names=[stem+'-viewport.png',stem+'-full.png']
                        for name in names:
                            (parts/name).write_bytes(b'\x89PNG\r\n\x1a\n'+b'\0'*8+struct.pack('>II',width,height))
                        (parts/(stem+'.json')).write_text(json.dumps({'id':identity,'theme':theme,'title':'Contract fixture only, NOT browser evidence','viewport':{'name':viewport,'width':width,'height':height},'files':names,'layout':{'scrollWidth':width}}))
            build(parts,root/'complete',enterprise_rollout=True)
            self.assertEqual(json.loads((root/'complete/manifest.json').read_text())['png_files'],672)
            f=parts/'42-light-mobile.json';item=json.loads(f.read_text());item['layout']['scrollWidth']=391;f.write_text(json.dumps(item))
            with self.assertRaisesRegex(ValueError,'overflow'):
                build(parts,root/'overflow',enterprise_rollout=True)
            self.assertTrue((root/'overflow/nwo-noc-gui-preview.zip').is_file())
            f.unlink()
            with self.assertRaisesRegex(ValueError,'Missing/unexpected'):
                build(parts,root/'incomplete',enterprise_rollout=True)

    def test_rollout_rejects_missing_full_page_original(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);parts=root/'parts';parts.mkdir();self.fixture(parts)
            with self.assertRaisesRegex(ValueError,'Both original'):
                build(parts,root/'output',enterprise_rollout=True)

    def test_wrong_resolution_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'parts').mkdir();self.fixture(root/'parts')
            with self.assertRaisesRegex(ValueError,'resolution'):
                build(root/'parts',root/'output')

    def test_full_page_preserves_horizontal_overflow(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'parts').mkdir();self.fixture(root/'parts','01-desktop-full.png',2300)
            with self.assertRaisesRegex(ValueError,'Missing/unexpected'):
                build(root/'parts',root/'output')

    def test_path_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'parts').mkdir();self.fixture(root/'parts','../outside.png')
            with self.assertRaisesRegex(ValueError,'Unsafe'):
                build(root/'parts',root/'output')

if __name__=='__main__':unittest.main()
