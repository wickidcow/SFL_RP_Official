"""Standalone security contracts; real source fixtures are private, opt-in for actual pack tests."""
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo

from tools import verify_v84_source_set as stage


def archive(entries):
    result=io.BytesIO()
    with ZipFile(result,'w') as z:
        for item,payload in entries:
            z.writestr(item,payload)
    return result.getvalue()


class ValidationContracts(unittest.TestCase):
    def test_zip_duplicate_casefold_member_rejected(self):
        raw=archive([('A/Texture.png',b'a'),('a/texture.png',b'b')])
        with self.assertRaisesRegex(ValueError,'Duplicate ZIP member'):
            stage.safe_zip(raw)

    def test_exact_duplicate_member_refused(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate ZIP member'):
            stage.safe_zip(archive([('textures/item.png', b'a'), ('textures/item.png', b'b')]))

    def test_implicit_parent_case_collision_is_refused(self):
        raw = archive([('Assets/first.json', b'{}'), ('assets/second.json', b'{}')])
        with self.assertRaisesRegex(ValueError, 'Ambiguous ZIP member'):
            stage.safe_zip(raw)

    def test_member_cannot_impersonate_parent_directory(self):
        raw = archive([('assets', b'file'), ('assets/minecraft/model.json', b'{}')])
        with self.assertRaisesRegex(ValueError, 'Ambiguous ZIP member'):
            stage.safe_zip(raw)

    def test_unicode_equivalent_parent_directories_rejected(self):
        raw = archive([('caf\u00e9/a.json', b'{}'), ('cafe\u0301/b.json', b'{}')])
        with self.assertRaisesRegex(ValueError, 'Ambiguous ZIP member'):
            stage.safe_zip(raw)

    def test_zip_bomb_declared_expanded_size_refused_before_decompression(self):
        huge = ZipInfo('small-name.txt')
        huge.file_size = 128 * 1024 * 1024
        raw = archive([('safe.txt', b'OK')])
        # Replace the central-directory uncompressed size, leaving actual data
        # untouched. The preflight must reject without decompressing it.
        marker = raw.rfind(b'PK\x01\x02')
        self.assertGreaterEqual(marker, 0)
        import struct
        modified = bytearray(raw)
        struct.pack_into('<I', modified, marker + 24, huge.file_size)
        with self.assertRaisesRegex(ValueError, 'expanded-byte ceiling'):
            stage.safe_zip(bytes(modified))

    def test_parent_and_backslash_escapes_rejected(self):
        for name in ('../escape.png','folder/../out.txt', '/absolute.txt', 'C:/windows.txt','folder\\other.json'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                stage.safe_zip(archive([(name,b'x')]))

    def test_symlink_member_rejected(self):
        info=ZipInfo('item-models.yml');info.create_system=3
        info.external_attr=(stat.S_IFLNK|0o777)<<16
        with self.assertRaisesRegex(ValueError,'special'):
            stage.safe_zip(archive([(info,b'/etc/passwd')]))

    def test_normal_zip_allowed(self):
        with stage.safe_zip(archive([('README.txt',b'example')])) as z:
            self.assertEqual(z.read('README.txt'),b'example')

    def test_no_fake_release_rights(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'review-evidence.json'
            valid={'schema':1,'release':'4.1.84','evidence':{key:'https://github.com/company/project/issues/123'
                                        for key in stage.REVIEW_KEYS}}
            valid['evidence']['distribution_rights']='https://example.test/permission'
            p.write_text(json.dumps(valid))
            with self.assertRaisesRegex(ValueError,'Placeholder'):
                stage.approve_evidence(p)

    def test_no_approval_lock_refuses_publication(self):
        approved={key:'https://github.com/wickidcow/SFL_RP_Official/issues/'+str(i)
                  for i,key in enumerate(sorted(stage.REVIEW_KEYS),start=1)}
        expected={'java':'1'*64,'models':'2'*64,'geyser':'3'*64,'map':'4'*64}
        with self.assertRaisesRegex(ValueError,'checked-in approval lock'):
            stage.verify_publication_lock(None,expected,approved)

    def test_pending_lock_and_mismatched_approval_refused(self):
        approved={key:'https://github.com/wickidcow/SFL_RP_Official/issues/'+str(i)
                  for i,key in enumerate(sorted(stage.REVIEW_KEYS),start=1)}
        expected={'java':'1'*64,'models':'2'*64,'geyser':'3'*64,'map':'4'*64}
        record={'schema':1,'release':'4.1.84','status':'PENDING_REVIEW',
                'asset_sha256':dict(expected),'evidence':approved}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'release-approval.json'
            path.write_text(json.dumps(record),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'not been explicitly approved'):
                stage.verify_publication_lock(path,expected,approved)
            record['status']='APPROVED_FOR_PUBLICATION'
            record['asset_sha256']['java']='0'*64
            path.write_text(json.dumps(record),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Approved asset digests differ'):
                stage.verify_publication_lock(path,expected,approved)

    def test_exact_approved_lock_and_distinct_records(self):
        approved={key:'https://github.com/wickidcow/SFL_RP_Official/issues/'+str(i)
                  for i,key in enumerate(sorted(stage.REVIEW_KEYS),start=1)}
        expected={'java':'1'*64,'models':'2'*64,'geyser':'3'*64,'map':'4'*64}
        record={'schema':1,'release':'4.1.84','status':'APPROVED_FOR_PUBLICATION',
                'asset_sha256':expected,'evidence':approved}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'release-approval.json'
            path.write_text(json.dumps(record),encoding='utf-8')
            self.assertEqual(record,stage.verify_publication_lock(path,expected,approved))
            altered=dict(approved)
            altered['java_client']=altered['geyser_runtime']
            record['evidence']=altered
            path.write_text(json.dumps(record),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'distinct approval records'):
                stage.verify_publication_lock(path,expected,altered)

    def test_map_must_have_positive_unique_ids(self):
        for content in (b'ONE: 1\nONE: 2\n',b'ONE: 0\n',b'foo something\n'):
            with self.subTest(content=content),self.assertRaises(ValueError):
                stage.parse_map(content)

    def test_missing_review_fails_before_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                stage.approve_evidence(Path(tmp)/'review-evidence.json')


@unittest.skipUnless(os.environ.get('SFL_V84_PRIVATE_PACK_DIR'),'Private exact pack fixtures not provided')
class ExactArchives(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src=Path(os.environ['SFL_V84_PRIVATE_PACK_DIR'])
        cls.pins={
            'java':'c0f4d9dc0c5044f655bfc12757246b6185ee06eea74248ed1b5db3997452cd21',
            'models':'fbae515996690d991e703ba0d52a31b2d642d7b653fe7b59fbec6c523b95dbe4',
            'geyser':'80f09d20715f925e82c0c23d0a19dee484aa1df2b66dc4e4edc24796895a1e69',
            'map':'b7f8a5c3fc7ff2d1f377c84c4d7792301fbc0dde313dc28da0a93abcdf01972c'
        }

    def test_matching_archive_trio(self):
        result=stage.verify(self.src,self.pins)
        self.assertEqual(result['model_assignments'],2596)
        self.assertEqual(result['geyser']['mappings'],2734)
        self.assertEqual(result['geyser']['atlas_entries'],3178)
        self.assertEqual(result['status'],'STATIC_ONLY')

    def test_source_is_not_authorized_to_publish(self):
        with self.assertRaises(ValueError):
            stage.verify(self.src,self.pins,require_approvals=True)

    def test_old_companion_with_stale_header_rejected(self):
        source=Path('/mnt/data/SlimefunRP-item-models-yml-v84-GoldenSword-FourTextures-TEST.zip')
        if not source.is_file():self.skipTest('Old companion not available')
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            for key,name in stage.NAMES.items():
                (tmp/name).write_bytes((self.src/name).read_bytes())
            (tmp/stage.NAMES['models']).write_bytes(source.read_bytes())
            pins={**self.pins,'models':stage.digest(source.read_bytes())}
            with self.assertRaisesRegex(ValueError,'Stale YAML'):
                stage.verify(tmp,pins)

if __name__=='__main__':unittest.main()
