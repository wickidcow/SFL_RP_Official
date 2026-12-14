"""Offline regressions for the real private reviewed v84 Geyser candidate."""
from pathlib import Path
import copy
import io
import json
import os
import subprocess
import stat
from zipfile import ZipInfo
import sys
import tempfile
import unittest
from zipfile import ZipFile

import prepare_v84_geyser_final as f

SOURCE = Path(os.environ.get('SFL_V84_STAGING_GEYSER',
    '/mnt/data/Slimefun-Legacy-v4.1.84-AlbionMC-ACCEPTANCE-CANDIDATE/SlimefunLegacyRP_Geyser.zip'))
GPL = Path('/usr/share/common-licenses/GPL-3')


def receipt():
    return {
      'schema':1,'release':'4.1.84','status':'APPROVED_FOR_METADATA_FINALIZATION',
      'source':{'staged_geyser_sha256':f.SOURCE_SHA,'java_sha256':f.JAVA_SHA,
                'models_sha256':f.MODELS_SHA,'model_map_sha256':f.MAP_SHA,
                'bedrock_mcpack_sha256':f.BEDROCK_SHA,
                'official_source_commit':f.SOURCE_COMMIT,'official_staging_run':f.SOURCE_RUN},
      'review_evidence': {
        'java_client':'https://github.com/wickidcow/Slimefun-Legacy/issues/1#issuecomment-10001',
        'geyser_runtime':'https://github.com/wickidcow/Slimefun-Legacy/issues/2#issuecomment-10002',
        'bedrock_client':'https://github.com/wickidcow/Slimefun-Legacy/issues/3#issuecomment-10003',
        'distribution_rights':'https://github.com/wickidcow/Slimefun-Legacy/issues/4#issuecomment-10004',
        'official_source':'https://github.com/wickidcow/SFL_RP_Official/actions/runs/49287129461'}}


class Finalizer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = cls.license = cls.info = cls.original = None
        if SOURCE.is_file() and GPL.is_file():
            cls.source=SOURCE.read_bytes()
            cls.license=GPL.read_bytes()
            cls.info,cls.original=f.source_members(cls.source)

    @unittest.skipUnless(SOURCE.is_file() and GPL.is_file(), "Private exact Geyser ZIP and GPL fixture not present")
    def test_real_staged_archive_pinned(self):
        self.assertEqual(f.sha256(self.source),f.SOURCE_SHA)
        self.assertEqual(f.sha256(self.original[f.MCPACK]),f.BEDROCK_SHA)
        self.assertEqual(len(self.original),28)

    @unittest.skipUnless(SOURCE.is_file() and GPL.is_file(), "Private exact Geyser ZIP and GPL fixture not present")
    def test_readonly_preflight_no_output(self):
        with tempfile.TemporaryDirectory() as td:
            output=Path(td)/'final.zip'
            p=subprocess.run([sys.executable,str(Path(f.__file__)),'--stage',str(SOURCE)],
                capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(p.stdout)['status'],'BLOCKED_PENDING_INDEPENDENT_CLIENT_EVIDENCE')
            self.assertFalse(output.exists())

    @unittest.skipUnless(SOURCE.is_file() and GPL.is_file(), "Private exact Geyser ZIP and GPL fixture not present")
    def test_temp_reviewed_candidate_preserves_all_gameplay_bytes(self):
        proposed, report=f.finalize(self.source,f.pretty(receipt()),self.license)
        self.assertEqual(report['status'],'METADATA_REVIEW_CANDIDATE_NOT_PUBLISHED')
        self.assertEqual(report['preserved_byte_identical_members'],24)
        self.assertEqual(report['new_members'],30)
        with ZipFile(io.BytesIO(proposed)) as z:
            for name,data in self.original.items():
                if name not in f.MODIFIED:
                    self.assertEqual(z.read(name),data,name)
            self.assertEqual(z.read('LICENSE.txt'),self.license)
            self.assertEqual(f.unique_json(z.read(f.PROVENANCE))['status'],'VERIFIED_FOR_PUBLICATION')
            self.assertTrue(f.unique_json(z.read(f.RESTORED))['publication_allowed'])
            self.assertEqual(f.unique_json(z.read('AUDIT/FINALIZATION-EVIDENCE.json'))['release_readiness'],
                             'FINAL_METADATA_REVIEW_REQUIRED')
        self.assertEqual(len(f.safe_zip(proposed).namelist()),30)

    @unittest.skipUnless(SOURCE.is_file() and GPL.is_file(), "Private exact Geyser ZIP and GPL fixture not present")
    def test_original_is_untouched_after_conversion(self):
        before=f.sha256(self.source)
        _=f.finalize(self.source,f.pretty(receipt()),self.license)
        self.assertEqual(f.sha256(SOURCE.read_bytes()),before)

    @unittest.skipUnless(SOURCE.is_file() and GPL.is_file(), "Private exact Geyser ZIP and GPL fixture not present")
    def test_tampered_staging_refused(self):
        forged=bytearray(self.source); forged[110]^=1
        with self.assertRaisesRegex(ValueError,'Staged Geyser ZIP hash'):
            f.source_members(bytes(forged))

    @unittest.skipUnless(SOURCE.is_file() and GPL.is_file(), "Private exact Geyser ZIP and GPL fixture not present")
    def test_noncanonical_license_refused(self):
        with self.assertRaisesRegex(ValueError,'GNU GPLv3 license'):
            f.finalize(self.source,f.pretty(receipt()),b'fake license')

    def test_missing_receipt_fields_refused(self):
        rec=receipt();del rec['review_evidence']['bedrock_client']
        with self.assertRaisesRegex(ValueError,'Missing one or more'):
            f.approved_receipt(f.pretty(rec))

    def test_pending_approval_refused(self):
        rec=receipt();rec['status']='PENDING_REVIEW'
        with self.assertRaisesRegex(ValueError,'Missing explicit'):
            f.approved_receipt(f.pretty(rec))

    def test_duplicate_evidence_refused(self):
        rec=receipt();rec['review_evidence']['bedrock_client']=rec['review_evidence']['java_client']
        with self.assertRaisesRegex(ValueError,'distinct evidence'):
            f.approved_receipt(f.pretty(rec))

    def test_nonpublic_or_external_link_refused(self):
        for url in ('http://github.com/wickidcow/Slimefun-Legacy/issues/4',
                    'https://example.test/verified/pack',
                    'https://github.com/other/project/issues/12',
                    'https://github.com/wickidcow/Slimefun-Legacy/issues/4#fake'):
            rec=receipt();rec['review_evidence']['java_client']=url
            with self.subTest(url=url),self.assertRaisesRegex(ValueError,'public GitHub evidence'):
                f.approved_receipt(f.pretty(rec))

    def test_wrong_run_refused(self):
        rec=receipt();rec['source']['official_staging_run']=49287129462
        with self.assertRaisesRegex(ValueError,'another candidate'):
            f.approved_receipt(f.pretty(rec))

    def test_wrong_source_url_refused(self):
        rec=receipt();rec['review_evidence']['official_source']= 'https://github.com/wickidcow/SFL_RP_Official/actions/runs/49287129462'
        with self.assertRaisesRegex(ValueError,'Wrong official staging source'):
            f.approved_receipt(f.pretty(rec))

    def test_safe_zip_refuses_casefold_duplicate_without_private_pack(self):
        out=io.BytesIO()
        with ZipFile(out,'w') as z:
            z.writestr('Textures/Item.png',b'A')
            z.writestr('textures/item.png',b'B')
        with self.assertRaisesRegex(ValueError,'Duplicate/ambiguous'):
            f.safe_zip(out.getvalue())

    def test_safe_zip_refuses_path_escape_without_private_pack(self):
        for name in ('../escape.json','C:/private/secret.txt','dir/../traversal', 'a\\b'):
            out=io.BytesIO()
            with ZipFile(out,'w') as z:z.writestr(name,b'x')
            with self.subTest(name=name),self.assertRaisesRegex(ValueError,'Unsafe ZIP'):
                f.safe_zip(out.getvalue())

    def test_safe_zip_refuses_symlink_without_private_pack(self):
        out=io.BytesIO()
        info=ZipInfo('link');info.create_system=3
        info.external_attr=(stat.S_IFLNK|0o777)<<16
        with ZipFile(out,'w') as z:z.writestr(info,b'/etc/passwd')
        with self.assertRaisesRegex(ValueError,'Special ZIP'):
            f.safe_zip(out.getvalue())

    def test_safe_zip_accepts_small_regular_archive_without_private_pack(self):
        out=io.BytesIO()
        with ZipFile(out,'w') as z:z.writestr('safe.txt',b'data')
        with f.safe_zip(out.getvalue()) as z:
            self.assertEqual(z.read('safe.txt'),b'data')

    def test_duplicate_json_keys_refused(self):
        with self.assertRaisesRegex(ValueError,'Duplicate JSON key'):
            f.unique_json(b'{"a":1,"a":2}')

    @unittest.skipUnless(SOURCE.is_file() and GPL.is_file(), "Private exact Geyser ZIP and GPL fixture not present")
    def test_write_requires_explicit_operator_approval(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);o=t/'review-only.zip';e=t/'evidence.json';e.write_bytes(f.pretty(receipt()))
            p=subprocess.run([sys.executable,str(Path(f.__file__)),
                 '--stage',str(SOURCE),'--evidence',str(e),'--license',str(GPL),
                 '--output',str(o)],capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0)
            self.assertFalse(o.exists())

    @unittest.skipUnless(SOURCE.is_file() and GPL.is_file(), "Private exact Geyser ZIP and GPL fixture not present")
    def test_refuses_to_overwrite_existing_file(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);o=t/'target.zip';o.write_bytes(b'KEEP ME');e=t/'evidence.json';e.write_bytes(f.pretty(receipt()))
            p=subprocess.run([sys.executable,str(Path(f.__file__)),
                 '--stage',str(SOURCE),'--evidence',str(e),'--license',str(GPL),
                 '--output',str(o),'--confirm-reviewed'],capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0)
            self.assertEqual(o.read_bytes(),b'KEEP ME')


if __name__=='__main__':unittest.main()
