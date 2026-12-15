"""Private synthetic controls for the loader checker; never client evidence."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_v84_geyser_boot as boot


def input_fixture():
    return {'pack_name': 'Slimefun Legacy Bedrock RP', 'mapping_rows': 2734, 'skull_hashes': 90}


def dump_fixture():
    # Invented in-memory runtime data, used only to test verifier behavior.
    return {
        'hash': boot.JAR_SHA,
        'gitInfo': {'buildNumber': '1333', 'git.commit.id': boot.GEYSER_COMMIT},
        'versionInfo': {'name': 'Geyser', 'version': '2.12.2-b1333 (git-master-52e8a8a)',
                        'javaName': 'TEST VM', 'javaVendor': 'TEST', 'javaVersion': '25-TEST',
                        'mcInfo': {'javaVersions': ['TEST-JAVA'], 'javaProtocol': 1,
                                   'bedrockVersions': ['TEST-BEDROCK'], 'bedrockProtocols': [2],
                                   'defaultBedrockProtocol': 2}},
        'config': boot.config(), 'extensionInfo': [], 'connectionAttempts': 0, 'userPlatforms': {},
        'packInfo': [{'name': 'Slimefun Legacy Bedrock RP', 'type': 'GeyserPathPackCodec', 'size': '1.94 MB'},
                     {'name': 'TEST generated skull pack', 'type': 'GeyserPathPackCodec', 'size': '0.01 MB'}],
        'mappingInfo': {'customItems': 2825, 'customBlocks': 90, 'customSkulls': 90, 'customEntities': 0},
    }


class DumpControls(unittest.TestCase):
    def test_accepts_matching_shape_without_inventing_client_claim(self):
        result = boot.check_dump(dump_fixture(), input_fixture())
        self.assertEqual(result['registered']['customItems'], 2825)
        self.assertEqual(result['connected_clients'], 0)
        self.assertEqual(result['declared_protocols']['javaVersions'], ['TEST-JAVA'])
        self.assertNotIn('client_acceptance', result)

    def test_drops_sensitive_and_unrelated_dump_fields(self):
        document = dump_fixture()
        document['config']['secret'] = 'SYNTHETIC-PRIVATE-CONTROL'
        document['systemTime'] = 'SYNTHETIC-PRIVATE-CONTROL'
        document['versionInfo']['network'] = {'internalIP': 'SYNTHETIC-PRIVATE-CONTROL'}
        self.assertNotIn('SYNTHETIC-PRIVATE-CONTROL', json.dumps(boot.check_dump(document, input_fixture())))

    def test_refuses_wrong_binary_build_source_or_version(self):
        cases = [(['hash'], '0' * 64), (['gitInfo', 'buildNumber'], '1332'),
                 (['gitInfo', 'git.commit.id'], '0' * 40), (['versionInfo', 'version'], '2.12.3'),
                 (['versionInfo', 'version'], '2.12.2-SNAPSHOT'),
                 (['versionInfo', 'version'], '2.12.2-b1334 (git-master-52e8a8a)'),
                 (['versionInfo', 'version'], '2.12.2-b1333 (git-master-52e8a8b)')]
        for keys, value in cases:
            with self.subTest(keys=keys):
                document = dump_fixture()
                target = document
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                with self.assertRaises(ValueError):
                    boot.check_dump(document, input_fixture())

    def test_refuses_one_lost_or_unexpected_registration(self):
        for key in ('customItems', 'customBlocks', 'customSkulls', 'customEntities'):
            for delta in (-1, 1):
                with self.subTest(key=key, delta=delta):
                    document = dump_fixture()
                    document['mappingInfo'][key] += delta
                    with self.assertRaisesRegex(ValueError, 'registration counts'):
                        boot.check_dump(document, input_fixture())

    def test_refuses_missing_or_duplicate_pack_admission(self):
        for change in ('missing', 'duplicate', 'wrong-size'):
            document = dump_fixture()
            if change == 'missing':
                document['packInfo'].pop(0)
            elif change == 'duplicate':
                document['packInfo'].append(copy.deepcopy(document['packInfo'][0]))
            else:
                document['packInfo'][0]['size'] = '1.00 MB'
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'not admitted'):
                boot.check_dump(document, input_fixture())

    def test_refuses_connected_clients_extensions_and_external_discovery(self):
        cases = [('connectionAttempts', 1), ('userPlatforms', {'ANDROID': 1}),
                 ('extensionInfo', [{'name': 'unexpected'}])]
        for key, value in cases:
            document = dump_fixture()
            document[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                boot.check_dump(document, input_fixture())
        for key, value in [('mode', 'nxs'), ('stun-discovery', True)]:
            document = dump_fixture()
            document['config']['bedrock']['signaling'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                boot.check_dump(document, input_fixture())

    def test_refuses_missing_or_incoherent_declared_protocols(self):
        for key, value in [('javaVersions', []), ('bedrockVersions', []), ('bedrockProtocols', []),
                           ('javaProtocol', None), ('defaultBedrockProtocol', 3)]:
            document = dump_fixture()
            document['versionInfo']['mcInfo'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                boot.check_dump(document, input_fixture())


class LogAndInputControls(unittest.TestCase):
    def test_failure_diagnostics_are_not_hidden_by_clean_shutdown(self):
        lines = '[INFO] Geyser shutdown successfully.\n[WARN] Custom item x already exists and was registered again!'
        errors, warnings = boot.log_findings(lines)
        self.assertEqual(len(errors), 1)
        self.assertEqual(len(warnings), 1)
        for line in ('[ERROR] broken resource pack', 'Exception in thread "main" java.lang.Error',
                     'Caused by: java.lang.IllegalArgumentException', '[WARN] Failed to load mapping x'):
            with self.subTest(line=line):
                self.assertTrue(boot.log_findings(line)[0])

    def test_known_limit_warnings_remain_visible(self):
        lines = '[WARN] Deprecated texture_size property\n[WARN] Loopback cannot accept NetherNet clients'
        errors, warnings = boot.log_findings(lines)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2)

    def test_lifecycle_markers_are_from_jar_and_unescaped(self):
        with tempfile.TemporaryDirectory() as temporary:
            jar = Path(temporary) / 'synthetic.jar'
            with zipfile.ZipFile(jar, 'w') as archive:
                archive.writestr('languages/texts/en_US.properties',
                                 'geyser.core.finish.done=Done ({0}s)\\!\n'
                                 'geyser.core.start=Started Geyser on {0}\\:{1}\n'
                                 'geyser.core.shutdown.done=Geyser shutdown successfully.\n')
            actual = boot.messages(jar)
            self.assertTrue(actual['ready'].search('[INFO] Done (1.25s)!'))
            self.assertEqual(actual['bound'], 'Started Geyser on 127.0.0.1:19132')
            self.assertEqual(actual['stopped'], 'Geyser shutdown successfully.')

    def test_outer_pin_does_not_authorize_different_runtime_files(self):
        stage = Path(__file__).resolve().parents[1] / 'review/downloads/SlimefunLegacyRP_Geyser-v84-Armor-Fix.zip'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = boot.stage_pack(stage, root / 'original')
            self.assertEqual(len(original['files']), 24)
            self.assertEqual(original['runtime_sha256'], boot.RUNTIME_SHA)
            for changed in ('README.txt', 'mapping', 'extra'):
                pack = root / (changed + '.zip')
                with zipfile.ZipFile(stage) as old, zipfile.ZipFile(pack, 'w') as out:
                    for name in old.namelist():
                        edit = name == changed or (changed == 'mapping' and 'custom_mappings/' in name)
                        out.writestr(name, old.read(name) + (b' ' if edit else b''))
                    if changed == 'extra':
                        out.writestr('Geyser-Spigot/extra.json', b'{}')
                dest = root / changed
                if changed == 'README.txt':
                    actual = boot.stage_pack(pack, dest, boot.file_sha(pack))
                    self.assertEqual(original['files'], actual['files'])
                else:
                    with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, 'runtime|Runtime'):
                        boot.stage_pack(pack, dest, boot.file_sha(pack))
                    self.assertFalse(dest.exists())

    def test_wrong_pack_refused_before_any_extraction(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack = root / 'wrong.zip'
            pack.write_bytes(b'not the approved input')
            runtime = root / 'runtime'
            runtime.mkdir()
            with self.assertRaisesRegex(ValueError, 'Wrong exact staged'):
                boot.stage_pack(pack, runtime)
            self.assertEqual(list(runtime.iterdir()), [])

    def test_wrong_jar_refused_without_starting_or_writing_reports(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(boot.subprocess, 'Popen') as spawn:
            root = Path(temporary)
            jar = root / 'wrong.jar'
            jar.write_bytes(b'not the pinned provider')
            with self.assertRaisesRegex(ValueError, 'Wrong pinned'):
                boot.run(root / 'unused.zip', jar, root / 'report', root)
            spawn.assert_not_called()
            self.assertFalse((root / 'report').exists())

    def test_zero_exit_without_startup_is_refused(self):
        process = boot.subprocess.Popen([sys.executable, '-u', '-c', 'print("not started")'],
                                        stdin=boot.subprocess.PIPE, stdout=boot.subprocess.PIPE)
        console = boot.Console(process)
        try:
            with self.assertRaisesRegex(ValueError, 'exited before'):
                console.until(lambda: False, 2, 'complete startup')
            self.assertEqual(process.wait(timeout=2), 0)
        finally:
            console.selector.close()
            process.stdin.close()
            process.stdout.close()

    def test_startup_wait_is_bounded_and_cannot_pass_on_timeout(self):
        process = boot.subprocess.Popen([sys.executable, '-u', '-c', 'import sys; sys.stdin.readline()'],
                                        stdin=boot.subprocess.PIPE, stdout=boot.subprocess.PIPE)
        console = boot.Console(process)
        started = time.monotonic()
        try:
            with self.assertRaisesRegex(ValueError, 'Timed out'):
                console.until(lambda: False, 0.02, 'complete startup')
            self.assertLess(time.monotonic() - started, 1)
        finally:
            process.terminate()
            process.wait(timeout=2)
            console.selector.close()
            process.stdin.close()
            process.stdout.close()


if __name__ == '__main__':
    unittest.main()
