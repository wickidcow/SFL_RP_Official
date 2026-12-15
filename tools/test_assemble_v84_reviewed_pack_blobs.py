"""Fail-closed v84 chunk-ingress contracts; no network or Minecraft data writes."""
import base64
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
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


def synthetic_evidence():
    """Parser fixtures only; these URLs are not production acceptance records."""
    return {key: 'https://github.com/wickidcow/SFL_RP_Official/issues/' + str(i)
            for i, key in enumerate(sorted(a.official.REVIEW_KEYS), start=1)}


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
        self.assertIsNone(receipt['review_evidence_sha256'])

    def test_explicit_checked_in_approval_supplies_exact_evidence_without_publishing(self):
        self.lock.update(status='APPROVED_FOR_PUBLICATION', evidence=synthetic_evidence())
        before = copy.deepcopy(self.lock)
        out, receipt = a.assemble(self.m, self.lock, self.fetch)
        self.assertEqual(set(out), set(a.EXPECTED_NAMES.values()) | {'review-evidence.json'})
        self.assertEqual(out[a.EXPECTED_NAMES['java']], self.java)
        self.assertEqual(json.loads(out['review-evidence.json']), {
            'schema': 1, 'release': '4.1.84', 'evidence': self.lock['evidence']})
        self.assertEqual(receipt['review_evidence_sha256'], a.sha256(out['review-evidence.json']))
        self.assertEqual(receipt['status'], 'STATIC_ONLY_NOT_APPROVED_FOR_PUBLICATION')
        self.assertIs(receipt['approved_for_publication'], False)
        self.assertEqual(self.lock, before)
        self.assertEqual(a.assemble(self.m, self.lock, self.fetch), (out, receipt))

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

    def test_an_approval_flag_without_review_evidence_is_refused(self):
        self.lock['status']='APPROVED_FOR_PUBLICATION'
        with self.assertRaisesRegex(ValueError,'Missing review evidence'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_hidden_evidence_pending_refused(self):
        self.lock['evidence']={'license':'https://example.org'}
        with self.assertRaisesRegex(ValueError,'Pending review'):
            a.assemble(self.m,self.lock,self.fetch)

    def test_incomplete_duplicate_or_placeholder_approval_is_refused_before_fetch(self):
        self.lock.update(status='APPROVED_FOR_PUBLICATION', evidence=synthetic_evidence())
        bad = []
        for key in a.official.REVIEW_KEYS:
            record = copy.deepcopy(self.lock)
            del record['evidence'][key]
            bad.append(record)
        for url in ('', 'https://example.invalid/receipt',
                    'http://github.com/wickidcow/SFL_RP_Official/issues/6',
                    self.lock['evidence']['java_client']):
            record = copy.deepcopy(self.lock)
            record['evidence']['bedrock_client'] = url
            bad.append(record)
        record = copy.deepcopy(self.lock)
        record['status'] = 'STATIC_ONLY'
        bad.append(record)
        for record in bad:
            with self.subTest(record=record), self.assertRaises(ValueError):
                a.assemble(self.m, record, lambda *_: self.fail('Unapproved evidence caused a fetch'))

    def test_approved_lock_does_not_allow_old_companion_or_map_digests(self):
        self.lock.update(status='APPROVED_FOR_PUBLICATION', evidence=synthetic_evidence())
        for role in ('java', 'models', 'geyser', 'map'):
            record = copy.deepcopy(self.lock)
            record['asset_sha256'][role] = '1' * 64
            with self.subTest(role=role), self.assertRaisesRegex(ValueError, 'fingerprint'):
                a.assemble(self.m, record, lambda *_: self.fail('Stale source caused a fetch'))

    def test_invalid_source_pin_is_refused_even_when_both_records_agree(self):
        self.m['map_sha256'] = self.lock['asset_sha256']['map'] = 'not-a-digest'
        with self.assertRaisesRegex(ValueError, 'Invalid source lock digest'):
            a.assemble(self.m, self.lock, self.fetch)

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
    def source_fixture(self):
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
        return manifest, lock, originals, objects

    def test_byte_identical_owner_reviewed_three_zip_set(self):
        manifest, lock, originals, objects = self.source_fixture()
        actual,receipt=a.assemble(manifest,lock,lambda repo,sha:objects[sha])
        self.assertEqual(actual,originals)
        self.assertEqual(len(receipt['java_part_git_shas']),14)
        self.assertFalse(receipt['approved_for_publication'])

    def test_current_staging_bytes_cannot_be_published_with_a_changed_approval_flag(self):
        manifest, lock, _, objects = self.source_fixture()
        lock.update(status='APPROVED_FOR_PUBLICATION', evidence=synthetic_evidence())
        actual, _ = a.assemble(manifest, lock, lambda repo, sha: objects[sha])
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name, raw in actual.items():
                (directory / name).write_bytes(raw)
            approved = directory / 'synthetic-lock.json'
            approved.write_text(json.dumps(lock))
            with self.assertRaisesRegex(ValueError, 'Staging-only Geyser'):
                a.official.verify(directory, lock['asset_sha256'],
                                  require_approvals=True, approval_lock=approved)

    def test_joint_companions_and_existing_java_chunks_reach_the_independent_gate(self):
        import prepare_v84_geyser_final as finalizer

        manifest, lock, originals, objects = self.source_fixture()
        evidence = synthetic_evidence()
        evidence['official_source'] = ('https://github.com/wickidcow/SFL_RP_Official/actions/runs/'
                                       + str(finalizer.SOURCE_RUN))
        # All approvals below are temporary parser fixtures. No checked-in
        # approval, source manifest, or original archive is changed by the test.
        receipt = {
            'schema': 1, 'release': '4.1.84', 'status': 'APPROVED_FOR_JOINT_METADATA_FINALIZATION',
            'bedrock_client': 'VERIFIED',
            'source': {'staged_geyser_sha256': finalizer.SOURCE_SHA,
                       'java_sha256': finalizer.JAVA_SHA, 'models_sha256': finalizer.MODELS_SHA,
                       'model_map_sha256': finalizer.MAP_SHA, 'bedrock_mcpack_sha256': finalizer.BEDROCK_SHA,
                       'official_source_commit': finalizer.SOURCE_COMMIT,
                       'official_staging_run': finalizer.SOURCE_RUN},
            'review_evidence': evidence}
        models, geyser, _ = finalizer.finalize(
            originals[a.EXPECTED_NAMES['geyser']], originals[a.EXPECTED_NAMES['models']],
            finalizer.pretty(receipt), (Path(__file__).resolve().parents[1] / 'LICENSE').read_bytes())
        java_before = copy.deepcopy(manifest['java'])
        for role, raw in (('models', models), ('geyser', geyser)):
            manifest[role] = descriptor(role, raw)
            lock['asset_sha256'][role] = a.sha256(raw)
            objects[a.git_sha1(raw)] = raw
        lock.update(status='APPROVED_FOR_PUBLICATION', evidence=evidence)
        files, source = a.assemble(manifest, lock, lambda repo, sha: objects[sha])
        self.assertEqual(manifest['java'], java_before)
        self.assertEqual(files[a.EXPECTED_NAMES['java']], originals[a.EXPECTED_NAMES['java']])
        self.assertFalse(source['approved_for_publication'])
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name, raw in files.items():
                (directory / name).write_bytes(raw)
            approved = directory / 'synthetic-lock.json'
            approved.write_text(json.dumps(lock))
            result = a.official.verify(directory, lock['asset_sha256'],
                                       require_approvals=True, approval_lock=approved)
            self.assertEqual(result['status'], 'APPROVAL_CHECKED')
            self.assertEqual(result['model_assignments'], 2596)
            self.assertEqual(result['geyser']['mappings'], 2734)
            self.assertEqual(result['review_evidence'], evidence)


if __name__=='__main__':unittest.main()
