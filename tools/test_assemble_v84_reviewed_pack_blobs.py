"""Fail-closed v84 chunk-ingress contracts; no network or Minecraft data writes."""
import base64
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble_v84_reviewed_pack_blobs as a


def descriptor(role, data):
    return {'name':a.EXPECTED_NAMES[role], 'bytes':len(data),
            'sha256':a.sha256(data),'git_blob_sha1':a.git_sha1(data)}


def fixtures():
    # Small synthetic bytes are sufficient: this tool checks identity only.
    chunks=[b'Java fragment 0', b'Java fragment 1!', b'Java last fragment']
    java=b''.join(chunks)
    models=b'Models test ZIP candidate\n'
    geyser=b'Geyser test ZIP candidate\n'
    manifest={
      'schema':1,'release':'4.1.84','status':'STAGING_ONLY_NOT_APPROVED_FOR_PUBLICATION',
      'repository':a.REPOSITORY,'java':{**descriptor('java',java),
            'parts':[{'bytes':len(x),'sha256':a.sha256(x),'git_blob_sha1':a.git_sha1(x)} for x in chunks]},
      'models':descriptor('models',models),'geyser':descriptor('geyser',geyser),
      'map_sha256':'4'*64,
    }
    lock={'schema':1,'release':'4.1.84','status':'PENDING_REVIEW','evidence':{},
          'asset_sha256':{role:manifest[role]['sha256'] for role in a.EXPECTED_NAMES} | {'map':'4'*64}}
    blob_data={a.git_sha1(x):x for x in [*chunks,models,geyser]}
    return manifest,lock,blob_data,java


class IngressContracts(unittest.TestCase):
    def setUp(self):
        self.m,self.lock,self.blobs,self.java=fixtures()

    def fetch(self, repo, sha):
        self.assertEqual(repo,a.REPOSITORY)
        return self.blobs[sha]

    def test_exact_reviewed_source_reassembles_in_order(self):
        out,receipt=a.assemble(self.m,self.lock,self.fetch)
        self.assertEqual(out[a.EXPECTED_NAMES['java']],self.java)
        self.assertEqual(len(out),3)
        self.assertEqual(receipt['status'],'STATIC_ONLY_NOT_APPROVED_FOR_PUBLICATION')
        self.assertIs(receipt['approved_for_publication'],False)

    def test_wrong_part_bytes_refused(self):
        self.blobs[self.m['java']['parts'][0]['git_blob_sha1']]=b'substituted wrong bytes'
        with self.assertRaisesRegex(ValueError,'source-part'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_reordered_parts_refused_by_final_zip_digest(self):
        self.m['java']['parts'].reverse()
        with self.assertRaisesRegex(ValueError,'Reassembled Java archive'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_forged_total_size_refused_before_fetch(self):
        self.m['java']['bytes']+=1
        with self.assertRaisesRegex(ValueError,'sizes do not total'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_duplicate_part_refused(self):
        self.m['java']['parts'][1]=self.m['java']['parts'][0].copy()
        self.m['java']['bytes']-=1
        with self.assertRaisesRegex(ValueError,'Duplicate Java part'):
            a.validate_source(self.m,self.lock)

    def test_unapproved_lock_required(self):
        self.lock['status']='APPROVED_FOR_PUBLICATION'
        with self.assertRaisesRegex(ValueError,'pending review'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_hidden_evidence_pending_refused(self):
        self.lock['evidence']={'license':'https://example.org'}
        with self.assertRaisesRegex(ValueError,'pending review'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_mismatched_map_pin_refused(self):
        self.m['map_sha256']='5'*64
        with self.assertRaisesRegex(ValueError,'Core model-map'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_mismatched_companion_pin_refused(self):
        self.lock['asset_sha256']['models']='1'*64
        with self.assertRaisesRegex(ValueError,'source lock'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_foreign_repo_refused(self):
        self.m['repository']='other/repo'
        with self.assertRaisesRegex(ValueError,'contract'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_duplicate_json_key_refused(self):
        with self.assertRaisesRegex(ValueError,'Duplicate JSON key'):
            a.unique_json(b'{"release": "4.1.84", "release": "4.1.83"}')

    def test_fake_git_blob_checksum_refused(self):
        sample=b'test-git-payload'
        record={'sha':a.git_sha1(sample),'size':len(sample),'encoding':'base64',
                'content':base64.b64encode(sample).decode()}
        self.assertEqual(a.decode_git_blob(record,record['sha'],1_000),sample)
        record['content']=base64.b64encode(b'Modified payload!').decode()
        with self.assertRaisesRegex(ValueError,'content does not match'):
            a.decode_git_blob(record,a.git_sha1(sample),1_000)

    def test_fake_git_blob_size_or_encoding_refused(self):
        sample=b'abcd'
        record={'sha':a.git_sha1(sample),'size':len(sample),'encoding':'base64',
                'content':base64.b64encode(sample).decode()}
        for changed in ({'size':len(sample)+1},{'encoding':'utf-8'},
                        {'sha':'f'*40},{'size':-1}):
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    a.decode_git_blob(record|changed,a.git_sha1(sample),1000)

    def test_malformed_base64_refused(self):
        data=b'abc'
        with self.assertRaisesRegex(ValueError,'base64'):
            a.decode_git_blob({'sha':a.git_sha1(data),'size':len(data),'encoding':'base64',
                               'content':'💥not base64'},a.git_sha1(data),100)

    def test_unreviewed_filename_refused(self):
        self.m['geyser']['name']='../../unapproved.zip'
        with self.assertRaisesRegex(ValueError,'ZIP filename'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_overlarge_part_refused_before_fetch(self):
        self.m['java']['parts'][0]['bytes']=a.MAX_PART_BYTES+1
        with self.assertRaisesRegex(ValueError,'byte length'):
            a.validate_source(self.m,self.lock)


@unittest.skipUnless(os.environ.get('SFL_V84_PRIVATE_PACK_DIR'), 'Exact source packs not available in public repo')
class ExactPrivateOwnerFixtures(unittest.TestCase):
    def test_byte_identical_owner_reviewed_three_zip_set(self):
        root=Path(os.environ['SFL_V84_PRIVATE_PACK_DIR'])
        manifest=a.read_json(Path(os.environ['SFL_V84_PRIVATE_MANIFEST']))
        lock=a.read_json(Path(os.environ['SFL_V84_PRIVATE_LOCK']))
        originals={name:(root/name).read_bytes() for name in a.EXPECTED_NAMES.values()}
        size=[p['bytes'] for p in manifest['java']['parts']]
        java=originals[a.EXPECTED_NAMES['java']]
        offset=0;parts=[]
        for length in size:
            parts.append(java[offset:offset+length]);offset+=length
        self.assertEqual(offset,len(java))
        objects={a.git_sha1(part):part for part in parts}
        for name in (a.EXPECTED_NAMES['models'],a.EXPECTED_NAMES['geyser']):
            objects[a.git_sha1(originals[name])]=originals[name]
        actual,receipt=a.assemble(manifest,lock,lambda repo,sha:objects[sha])
        self.assertEqual(actual,originals)
        self.assertEqual(len(receipt['java_part_git_shas']),14)
        self.assertFalse(receipt['approved_for_publication'])


if __name__=='__main__':unittest.main()
