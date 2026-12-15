"""Offline tests for the pinned v84 companions. All approval examples are synthetic."""
from pathlib import Path
import contextlib
import io
import json
import os
import subprocess
import stat
from zipfile import ZipInfo
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if __package__:
    from . import prepare_v84_geyser_final as f, verify_v84_source_set as official
else:
    import prepare_v84_geyser_final as f
    import verify_v84_source_set as official

SOURCE = Path(os.environ.get('SFL_V84_STAGING_GEYSER',
    '/mnt/data/Slimefun-Legacy-v4.1.84-AlbionMC-ACCEPTANCE-CANDIDATE/SlimefunLegacyRP_Geyser.zip'))
MODELS = Path(os.environ.get('SFL_V84_STAGING_MODELS', SOURCE.with_name(f.MODELS_NAME)))
JAVA = Path(os.environ.get('SFL_V84_STAGING_JAVA', SOURCE.with_name('SlimefunLegacyRPv2.zip')))
GPL = Path(__file__).resolve().parents[1] / 'LICENSE'
FIXTURES = SOURCE.is_file() and GPL.is_file() and MODELS.is_file()
NEEDS_PAIR = unittest.skipUnless(FIXTURES, "Exact Geyser, models and license inputs required")


def receipt():
    return {
      'schema':1,'release':'4.1.84','status':'APPROVED_FOR_JOINT_METADATA_FINALIZATION',
      'bedrock_client':'VERIFIED',
      'source':{'staged_geyser_sha256':f.SOURCE_SHA,'java_sha256':f.JAVA_SHA,
                'models_sha256':f.MODELS_SHA,'model_map_sha256':f.MAP_SHA,
                'bedrock_mcpack_sha256':f.BEDROCK_SHA,
                'official_source_commit':f.SOURCE_COMMIT,'official_staging_run':f.SOURCE_RUN},
      'review_evidence': {
        'java_client':'https://github.com/wickidcow/Slimefun-Legacy/issues/1',
        'geyser_runtime':'https://github.com/wickidcow/Slimefun-Legacy/issues/2',
        'bedrock_client':'https://github.com/wickidcow/Slimefun-Legacy/issues/3',
        'distribution_rights':'https://github.com/wickidcow/Slimefun-Legacy/issues/4',
        'official_source':'https://github.com/wickidcow/SFL_RP_Official/actions/runs/' + str(f.SOURCE_RUN)}}


def deferred_receipt():
    record = receipt()
    record['bedrock_client'] = f.DEFERRED
    record['review_evidence'].update(
        bedrock_client=f.DEFERRAL_URL, geyser_runtime=f.RUNTIME_URL,
        java_client=f.OWNER_RECORDS + 'v84-owner-java-visual-acceptance.md',
        distribution_rights=f.OWNER_RECORDS + 'v84-owner-distribution-attestation.md')
    return record


def replace_geyser_members(raw, replacements):
    """Build an in-memory negative fixture with valid self-checksums."""
    output = io.BytesIO()
    with f.safe_zip(raw) as archive, ZipFile(output, 'w') as result:
        members = {name: archive.read(name) for name in archive.namelist()}
        members.update(replacements)
        members['SHA256SUMS.txt'] = ('\n'.join(f.sha256(data) + '  ' + name
            for name, data in sorted(members.items()) if name != 'SHA256SUMS.txt') + '\n').encode('ascii')
        for entry in archive.infolist():
            result.writestr(entry, members[entry.filename])
    return output.getvalue()


class Finalizer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = cls.license = cls.info = cls.original = None
        if FIXTURES:
            cls.models=MODELS.read_bytes()
            cls.source=SOURCE.read_bytes()
            cls.license=GPL.read_bytes()
            cls.info,cls.original=f.source_members(cls.source)

    @NEEDS_PAIR
    def test_real_staged_archive_pinned(self):
        self.assertEqual(f.sha256(self.source),f.SOURCE_SHA)
        self.assertEqual(f.sha256(self.original[f.MCPACK]),f.BEDROCK_SHA)
        self.assertEqual(len(self.original),30)
        self.assertEqual(f.sha256(self.original[f.RESTORED]),f.RESTORED_SHA)
        self.assertEqual(f.unique_json(self.original[f.ARMOR])['counts']['added_armor_routes'],127)

    @NEEDS_PAIR
    def test_readonly_preflight_no_output(self):
        with tempfile.TemporaryDirectory() as td:
            output=Path(td)/'review'
            p=subprocess.run([sys.executable,str(Path(f.__file__)),'--stage',str(SOURCE),'--models',str(MODELS)],
                capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(p.stdout)['status'],'READ_ONLY_NO_REVIEW_DECISION')
            self.assertFalse(output.exists())
            self.assertEqual(json.loads(p.stdout)['models_sha256'], f.MODELS_SHA)
            self.assertEqual(json.loads(p.stdout)['mappings'], 2734)
            self.assertEqual(json.loads(p.stdout)['members'], 30)

    @NEEDS_PAIR
    def test_temp_reviewed_candidate_preserves_all_gameplay_bytes(self):
        models, proposed, report=f.finalize(self.source,self.models,f.pretty(receipt()),self.license)
        self.assertEqual(report['status'],'METADATA_REVIEW_CANDIDATE_NOT_PUBLISHED')
        self.assertEqual(report['new_models_sha256'], f.sha256(models))
        self.assertEqual(report['new_geyser_sha256'], f.sha256(proposed))
        self.assertNotEqual(f.sha256(models), f.MODELS_SHA)
        with f.safe_zip(models) as new, f.safe_zip(self.models) as old:
            self.assertEqual(new.namelist(), old.namelist())
            for name in ('item-models.yml', 'SHA256SUMS.txt'):
                self.assertEqual(new.read(name), old.read(name))
            guide = new.read('README.txt')
            self.assertEqual(guide, old.read('README.txt').replace(f.PENDING_LINE, f.QUALIFIED_LINE))
            self.assertEqual(guide.count(b'RELEASE STATUS: Qualified for v4.1.84.\n'), 1)
            self.assertNotIn(b'CANDIDATE STATUS:', guide)
        self.assertEqual(report['preserved_byte_identical_members'],26)
        self.assertEqual(report['new_members'],32)
        with ZipFile(io.BytesIO(proposed)) as z:
            for name,data in self.original.items():
                if name not in f.MODIFIED:
                    self.assertEqual(z.read(name),data,name)
            self.assertEqual(z.read('LICENSE.txt'),self.license)
            self.assertEqual(f.unique_json(z.read(f.PROVENANCE))['status'],'VERIFIED_FOR_PUBLICATION')
            self.assertEqual(f.unique_json(z.read(f.PROVENANCE))['input_models_zip_sha256'], f.sha256(models))
            final = f.unique_json(z.read('AUDIT/FINALIZATION-EVIDENCE.json'))
            self.assertEqual(final['source']['models_sha256'], f.MODELS_SHA)
            self.assertEqual(final['final_models_zip_sha256'], f.sha256(models))
            self.assertEqual(z.read('SHA256SUMS.txt').decode().splitlines(),
                             [f.sha256(z.read(n)) + '  ' + n for n in sorted(z.namelist())
                              if n != 'SHA256SUMS.txt'])
            self.assertEqual(z.read(f.MCPACK), self.original[f.MCPACK])
            self.assertEqual(z.read(f.RESTORED), self.original[f.RESTORED])
            self.assertIs(f.unique_json(z.read(f.RESTORED))['publication_allowed'], False)
            armor = f.unique_json(z.read(f.ARMOR))
            original_armor = f.unique_json(self.original[f.ARMOR])
            changes = {'status':'VERIFIED_FOR_PUBLICATION', 'distribution_rights':'CLEARED',
                       'java_client':'VERIFIED', 'geyser_runtime':'VERIFIED',
                       'bedrock_client':'VERIFIED', 'publication_allowed':True}
            self.assertEqual(armor, original_armor | changes)
            self.assertEqual(f.unique_json(z.read('AUDIT/FINALIZATION-EVIDENCE.json'))['release_readiness'],
                             'FINAL_METADATA_REVIEW_REQUIRED')
        with f.safe_zip(proposed) as z:
            self.assertEqual(len(z.namelist()), 32)

    @unittest.skipUnless(FIXTURES and JAVA.is_file(), "Exact three-pack fixture required")
    def test_official_pair_checker_rejects_both_mixed_generations(self):
        java = JAVA.read_bytes()
        self.assertEqual(f.JAVA_SHA, f.sha256(java))
        models, geyser, _ = f.finalize(self.source, self.models, f.pretty(receipt()), self.license)
        yaml, rows = official.matching_java(java, models)
        self.assertEqual(len(rows), 2596)
        result = official.matching_geyser(geyser, java, yaml, models, len(rows))
        self.assertEqual(result['mappings'], 2734)
        self.assertEqual(result['atlas_entries'], 3178)
        self.assertEqual(result['armor_routes_checked'], 127)
        self.assertEqual(result['mcpack_sha256'], f.BEDROCK_SHA)
        for wrong_geyser, wrong_models in ((self.source, models), (geyser, self.models)):
            with self.assertRaisesRegex(ValueError, 'input_models_zip_sha256'):
                official.matching_geyser(wrong_geyser, java, yaml, wrong_models, len(rows))

    @unittest.skipUnless(FIXTURES and JAVA.is_file(), "Exact three-pack fixture required")
    def test_publication_requires_current_armor_acceptance(self):
        # Synthetic approvals live only in memory or this temporary directory.
        # The checked-in pending lock and the staged input ZIPs are never changed.
        models, geyser, _ = f.finalize(self.source, self.models, f.pretty(receipt()), self.license)
        with f.safe_zip(geyser) as archive:
            approved_armor = f.unique_json(archive.read(f.ARMOR))
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td)
            (directory / official.NAMES['java']).write_bytes(JAVA.read_bytes())
            (directory / official.NAMES['models']).write_bytes(models)
            evidence = receipt()['review_evidence']
            (directory / 'review-evidence.json').write_bytes(f.pretty(
                {'schema':1, 'release':'4.1.84', 'evidence':evidence}))
            lock = directory / 'synthetic-approval.json'

            def verify(candidate):
                (directory / official.NAMES['geyser']).write_bytes(candidate)
                pins = {'java':f.JAVA_SHA, 'models':f.sha256(models),
                        'geyser':f.sha256(candidate), 'map':f.MAP_SHA}
                lock.write_bytes(f.pretty({'schema':1, 'release':'4.1.84',
                    'status':'APPROVED_FOR_PUBLICATION', 'asset_sha256':pins, 'evidence':evidence}))
                return official.verify(directory, pins, require_approvals=True, approval_lock=lock)

            # Historical 1.0.10 flags correctly remain pending in an accepted successor.
            self.assertEqual(verify(geyser)['status'], 'APPROVAL_CHECKED')
            variants = (
                ('current audit still pending', f.unique_json(self.original[f.ARMOR]), 'not approved'),
                ('publication flag still pending', approved_armor | {'publication_allowed':False}, 'not approved'),
                ('runtime disagrees with provenance', approved_armor | {'geyser_runtime':'NOT_VERIFIED'}, 'not approved'),
                ('acceptance belongs to another inner pack', approved_armor | {'mcpack_sha256':'0'*64}, 'another pack'),
            )
            for label, audit, error in variants:
                candidate = replace_geyser_members(geyser, {f.ARMOR:f.pretty(audit)})
                with self.subTest(label=label), self.assertRaisesRegex(ValueError, error):
                    verify(candidate)

    def test_visual_deferral_cannot_substitute_for_a_different_review(self):
        for topic in f.EVIDENCE_TOPICS:
            record = deferred_receipt()
            record['review_evidence'][topic] = 'https://github.com/wickidcow/SFL_RP_Official/actions/runs/9'
            with self.subTest(topic=topic), self.assertRaises(ValueError):
                f.approved_receipt(f.pretty(record))
        for state in ('VERIFIED', 'NOT_VERIFIED', None):
            record = deferred_receipt()
            record['bedrock_client'] = state
            with self.subTest(state=state), self.assertRaises(ValueError):
                f.approved_receipt(f.pretty(record))
        record = deferred_receipt()
        del record['bedrock_client']
        with self.assertRaises(ValueError):
            f.approved_receipt(f.pretty(record))
        for field in record['source']:
            record = deferred_receipt()
            record['source'][field] = '0' * 64
            with self.subTest(field=field), self.assertRaises(ValueError):
                f.approved_receipt(f.pretty(record))

    @NEEDS_PAIR
    def test_only_reviewed_gameplay_and_honest_disclosure_survive_deferral(self):
        record = deferred_receipt()
        models, geyser, report = f.finalize(self.source, self.models, f.pretty(record), self.license)
        self.assertEqual(report['bedrock_client'], 'OWNER_DEFERRED')
        self.assertEqual(f.sha256(models), f.FINAL_MODELS_SHA)
        with f.safe_zip(geyser) as z:
            files = {n:z.read(n) for n in z.namelist()}
        self.assertIn(f.LIMITATION.encode(), files['README.txt'])
        evidence = 'AUDIT/FINALIZATION-EVIDENCE.json'
        for name in (f.ARMOR, f.PROVENANCE, evidence):
            self.assertEqual(f.unique_json(files[name])['bedrock_client'], 'OWNER_DEFERRED')
        for name, data in self.original.items():
            if name not in f.MODIFIED:
                self.assertEqual(files[name], data, name)
        pins = dict(java=f.JAVA_SHA, map=f.MAP_SHA, models=f.FINAL_MODELS_SHA, geyser=f.sha256(geyser))

        def check(candidate):
            with f.safe_zip(candidate) as z:
                return official.verify_decision(z, pins, record['review_evidence'],
                                                f.unique_json(z.read(f.PROVENANCE)))

        self.assertEqual(check(geyser), 'OWNER_DEFERRED')
        for name in sorted(set(self.original) - f.MODIFIED | {'README.txt', 'LICENSE.txt'}):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check(replace_geyser_members(geyser, {name:files[name] + b' '}))
        for name in (f.PROVENANCE, evidence):
            changed = f.unique_json(files[name]) | {'bedrock_client':'VERIFIED'}
            with self.subTest(name=name), self.assertRaises(ValueError):
                check(replace_geyser_members(geyser, {name:f.pretty(changed)}))
        for key in ('models', 'java', 'map'):
            old = pins[key]
            pins[key] = '0' * 64
            with self.subTest(pin=key), self.assertRaises(ValueError):
                check(geyser)
            pins[key] = old

    @NEEDS_PAIR
    def test_repeated_finalization_is_deterministic(self):
        args = self.source, self.models, f.pretty(receipt()), self.license
        self.assertEqual(f.finalize(*args), f.finalize(*args))

    @NEEDS_PAIR
    def test_wrong_models_zip_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'Staged models ZIP hash'):
            f.finalize(self.source, self.models + b'x', f.pretty(receipt()), self.license)

    @NEEDS_PAIR
    def test_even_an_updated_source_pin_cannot_mask_a_second_status(self):
        out = io.BytesIO()
        with f.safe_zip(self.models) as old, ZipFile(out, 'w') as new:
            for name in old.namelist():
                raw = old.read(name)
                new.writestr(name, f.QUALIFIED_LINE + raw if name == 'README.txt' else raw)
        raw = out.getvalue()
        with patch.object(f, 'MODELS_SHA', f.sha256(raw)), self.assertRaisesRegex(ValueError, 'guide status'):
            f.model_members(raw)

    def test_geyser_only_approval_cannot_change_the_guide(self):
        rec = receipt()
        rec['status'] = 'APPROVED_FOR_METADATA_FINALIZATION'
        with self.assertRaisesRegex(ValueError, 'Missing explicit approval'):
            f.approved_receipt(f.pretty(rec))

    @NEEDS_PAIR
    def test_joint_output_or_no_output_on_second_write_failure(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            output = root / 'review'
            evidence = root / 'test-only.json'
            evidence.write_bytes(f.pretty(receipt()))
            argv = [str(Path(f.__file__)), '--stage', str(SOURCE), '--evidence', str(evidence),
                    '--license', str(GPL), '--output', str(output), '--confirm-reviewed']
            with patch.object(sys, 'argv', argv), self.assertRaisesRegex(ValueError, '--models'):
                f.main()
            self.assertFalse(output.exists())
            argv += ['--models', str(MODELS)]
            write = Path.write_bytes

            def fail_second(path, data):
                if path.name == f.GEYSER_NAME:
                    raise OSError('simulated second write failure')
                return write(path, data)

            with patch.object(sys, 'argv', argv), patch.object(Path, 'write_bytes', fail_second):
                with self.assertRaisesRegex(OSError, 'second write'):
                    f.main()
            self.assertEqual(list(root.iterdir()), [evidence])
            stdout = io.StringIO()
            with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(stdout):
                f.main()
            self.assertEqual({p.name for p in output.iterdir()}, {f.MODELS_NAME, f.GEYSER_NAME})
            report = json.loads(stdout.getvalue())
            for key, name in (('new_models_sha256', f.MODELS_NAME), ('new_geyser_sha256', f.GEYSER_NAME)):
                self.assertEqual(report[key], f.sha256((output / name).read_bytes()))

    @NEEDS_PAIR
    def test_original_is_untouched_after_conversion(self):
        before=f.sha256(self.source)
        _=f.finalize(self.source,self.models,f.pretty(receipt()),self.license)
        self.assertEqual(f.sha256(SOURCE.read_bytes()),before)
        self.assertEqual(f.sha256(MODELS.read_bytes()),f.MODELS_SHA)

    @NEEDS_PAIR
    def test_tampered_staging_refused(self):
        forged=bytearray(self.source); forged[110]^=1
        with self.assertRaisesRegex(ValueError,'Staged Geyser ZIP hash'):
            f.source_members(bytes(forged))

    @NEEDS_PAIR
    def test_noncanonical_license_refused(self):
        with self.assertRaisesRegex(ValueError,'GNU GPLv3 license'):
            f.finalize(self.source,self.models,f.pretty(receipt()),b'fake license')

    def test_missing_receipt_fields_refused(self):
        rec=receipt();del rec['review_evidence']['bedrock_client']
        with self.assertRaisesRegex(ValueError,'Missing one or more'):
            f.approved_receipt(f.pretty(rec))

    def test_pending_approval_refused(self):
        rec=receipt();rec['status']='PENDING_REVIEW'
        with self.assertRaisesRegex(ValueError,'Missing explicit'):
            f.approved_receipt(f.pretty(rec))

    def test_checked_in_example_is_pending_and_exactly_bound(self):
        example = f.unique_json((Path(__file__).resolve().parents[1] /
            'review/v84-geyser-finalization.example.json').read_bytes())
        self.assertEqual(example['status'], 'PENDING_REVIEW')
        self.assertEqual(example['source'], receipt()['source'])
        self.assertEqual(example['review_evidence']['official_source'], receipt()['review_evidence']['official_source'])
        self.assertTrue(all(example['review_evidence'][topic] == ''
                            for topic in f.EVIDENCE_TOPICS - {'official_source'}))
        with self.assertRaisesRegex(ValueError, 'Missing explicit'):
            f.approved_receipt(f.pretty(example))

    def test_duplicate_evidence_refused(self):
        rec=receipt();rec['review_evidence']['bedrock_client']=rec['review_evidence']['java_client']
        with self.assertRaisesRegex(ValueError,'distinct evidence'):
            f.approved_receipt(f.pretty(rec))

    def test_nonpublic_or_external_link_refused(self):
        for url in ('http://github.com/wickidcow/Slimefun-Legacy/issues/4',
                    'https://example.test/verified/pack',
                    'https://github.com/other/project/issues/12',
                    'https://github.com/wickidcow/Slimefun-Legacy/issues/4#fake',
                    'https://github.com/wickidcow/Slimefun-Legacy/issues/4#issuecomment-10001',
                    'https://github.com/wickidcow/Slimefun-Legacy/issues/4?copy=1'):
            rec=receipt();rec['review_evidence']['java_client']=url
            with self.subTest(url=url),self.assertRaisesRegex(ValueError,'public GitHub evidence'):
                f.approved_receipt(f.pretty(rec))

    def test_wrong_run_refused(self):
        rec=receipt();rec['source']['official_staging_run']=f.SOURCE_RUN + 1
        with self.assertRaisesRegex(ValueError,'another candidate'):
            f.approved_receipt(f.pretty(rec))

    def test_wrong_source_url_refused(self):
        rec=receipt();rec['review_evidence']['official_source']= 'https://github.com/wickidcow/SFL_RP_Official/actions/runs/' + str(f.SOURCE_RUN + 1)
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

    @NEEDS_PAIR
    def test_write_requires_explicit_operator_approval(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);o=t/'review-only.zip';e=t/'evidence.json';e.write_bytes(f.pretty(receipt()))
            p=subprocess.run([sys.executable,str(Path(f.__file__)),
                 '--stage',str(SOURCE),'--models',str(MODELS),'--evidence',str(e),'--license',str(GPL),
                 '--output',str(o)],capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0)
            self.assertFalse(o.exists())

    @NEEDS_PAIR
    def test_refuses_to_overwrite_existing_file(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);o=t/'target.zip';o.write_bytes(b'KEEP ME');e=t/'evidence.json';e.write_bytes(f.pretty(receipt()))
            p=subprocess.run([sys.executable,str(Path(f.__file__)),
                 '--stage',str(SOURCE),'--models',str(MODELS),'--evidence',str(e),'--license',str(GPL),
                 '--output',str(o),'--confirm-reviewed'],capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0)
            self.assertEqual(o.read_bytes(),b'KEEP ME')


if __name__=='__main__':unittest.main()
