#!/usr/bin/env python3
"""Boot the pinned real Geyser JAR with the exact v84 staging pack, then stop it.

This is an isolated loader observation, not Bedrock-client or Java-backend
acceptance. It never uploads a dump, edits a source ZIP, or changes approval.
The caller supplies the already downloaded native-reader JAR. No JAR download
or new framework is needed. Only the summary and console log are retained;
the private runtime directory, offline dump and generated identities are removed.

Pinned implementation: GeyserMC/Geyser@52e8a8ae5e476e8bd41b16c7b961c8e005c774ea
  GeyserStandaloneBootstrap, DumpCommand, DumpInfo, ResourcePackLoader,
  BuiltInMappings and GeyserConfig. These are the official build 1333 sources.
"""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import selectors
import subprocess
import tempfile
import time
import zipfile


RUNTIME_SHA = 'c09ab02223446cacd5e8072858d0277d2d27344968814798b65e3baa6e0f1012'
PACK_SHA = '80f09d20715f925e82c0c23d0a19dee484aa1df2b66dc4e4edc24796895a1e69'
JAR_SHA = 'd4175b4346180deab0a5d2dce6a51d0844f3f82c39f3e4158dff353c089cb310'
GEYSER_COMMIT = '52e8a8ae5e476e8bd41b16c7b961c8e005c774ea'
MCPACK_SHA = '98d5aad27023c74789cbc233cb80925ca141cbf8b5f54617473d434a5976735f'
MCPACK = 'Geyser-Spigot/packs/SlimefunBedrockRP_1.0.11.mcpack'
MAX_LOG = 8_000_000
STARTUP_SECONDS = 240
DUMP_SECONDS = 30
STOP_SECONDS = 30
BEDROCK_PORT = 19132
WEBRTC_PORT = 19133
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
LIMITS = [
    'No Bedrock player, Java backend, game session, pack download or rendering was tested.',
    'Declared protocol versions are reported by Geyser; backend compatibility was not exercised.',
    'Only the exact candidate mappings and pack were installed, without production server mappings.',
    'Loopback-only NetherNet deliberately cannot establish real client ICE sessions.',
    'The integrated Geyser pack is disabled to isolate the optional Slimefun pack and skull registry.',
    'Warnings are retained for review; this result grants no publication or client approval.',
]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    require(path.is_file() and not path.is_symlink(), f'Expected regular input: {path}')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def config():
    # Current official config version, not the obsolete remote:/metrics: layout.
    # Both transports use distinct UDP ports; builtin signaling uses loopback TCP.
    # Xbox authentication stays enabled. There are no accounts, tokens or backend.
    return {
        'config-version': 12,
        'bedrock': {
            'address': '127.0.0.1', 'port': BEDROCK_PORT,
            'webrtc-port': WEBRTC_PORT, 'transport': 'both',
            'signaling': {'mode': 'builtin', 'stun-discovery': False,
                          'advertise-addresses': ['127.0.0.1']},
        },
        'java': {'address': '127.0.0.1', 'port': 25565, 'auth-type': 'online'},
        'motd': {'passthrough-motd': False, 'passthrough-player-counts': False},
        'gameplay': {'enable-custom-content': True, 'force-resource-packs': True,
                     'enable-integrated-pack': False},
        'default-locale': 'en_US', 'log-player-ip-addresses': False,
        'saved-user-logins': [], 'notify-on-new-bedrock-update': False,
        'enable-metrics': False, 'debug-mode': False,
    }


def stage_pack(pack, runtime, expected_sha=PACK_SHA):
    require(pack.is_file() and not pack.is_symlink() and 0 < pack.stat().st_size < 16_000_000,
            'Expected regular bounded input')
    raw = pack.read_bytes()
    require(sha(raw) == expected_sha, 'Wrong exact staged Geyser ZIP')
    files = []
    item_ids = set()
    skull_hashes = set()
    with zipfile.ZipFile(io.BytesIO(raw)) as outer:
        require(len(outer.namelist()) == len(set(outer.namelist())), 'Duplicate ZIP entries')
        # The approved companion changes outer metadata. Install only the same
        # 24 files as the reviewed 1.0.11 ZIP, regardless of the outer pin.
        selected = sorted(n for n in outer.namelist() if n.startswith('Geyser-Spigot/'))
        require(len(selected) == 24 and MCPACK in selected, 'Unexpected runtime input files')
        require(sum(outer.getinfo(n).file_size for n in selected) <= 32_000_000, 'Oversized runtime files')
        checks = ''.join(sha(outer.read(n)) + '  ' + n + '\n' for n in selected)
        require(sha(checks.encode()) == RUNTIME_SHA, 'Runtime file set differs from the reviewed pack')
        for name in selected:
            parts = PurePosixPath(name).parts
            require(len(parts) == 3 and all(p not in ('', '.', '..') for p in parts)
                    and '\\' not in name, 'Unexpected runtime member path')
            data = outer.read(name)
            if name == MCPACK:
                require(sha(data) == MCPACK_SHA, 'Wrong nested 1.0.11 mcpack')
                with zipfile.ZipFile(io.BytesIO(data)) as inner:
                    manifest = json.loads(inner.read('manifest.json'))
                require(manifest['header']['version'] == [1, 0, 11], 'Wrong nested pack version')
            else:
                require(name.endswith('.json'), 'Unexpected mapping extension')
                document = json.loads(data)
                expected_format = 1 if 'skulls' in document else 2
                require(document['format_version'] == expected_format,
                        'Unexpected item/skull mapping format')
                for rows in document.get('items', {}).values():
                    for row in rows:
                        identity = row['bedrock_identifier']
                        require(identity not in item_ids, 'Duplicate input item identifier')
                        item_ids.add(identity)
                skulls = document.get('skulls', {})
                require(not any(skulls.get(k) for k in ('username', 'uuid', 'profile')),
                        'Unexpected account-derived skull mappings')
                skull_hashes.update(skulls.get('skin_hash', []))
            destination = runtime.joinpath(*parts[1:])
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            files.append({'path': '/'.join(parts[1:]), 'bytes': len(data), 'sha256': sha(data)})
    require(len(item_ids) == 2734 and len(skull_hashes) == 90, 'Wrong exact mapping counts')
    return {'pack_sha256': sha(raw), 'runtime_sha256': RUNTIME_SHA, 'mcpack_sha256': MCPACK_SHA,
            'pack_name': manifest['header']['name'], 'pack_version': [1, 0, 11],
            'mapping_rows': len(item_ids), 'skull_hashes': len(skull_hashes), 'files': files}


def messages(jar):
    # Obtain the actual three lifecycle messages from this verified JAR instead
    # of treating an assumed future log spelling as a successful boot.
    with zipfile.ZipFile(jar) as archive:
        text = archive.read('languages/texts/en_US.properties').decode('utf-8')
    values = {}
    for key in ('finish.done', 'start', 'shutdown.done'):
        matches = re.findall(r'^geyser\.core\.' + re.escape(key) + r'=(.*)$', text, re.M)
        require(len(matches) == 1, 'Missing pinned lifecycle message: ' + key)
        values[key] = re.sub(r'\\([\\:=#! ])', r'\1', matches[0].strip()).replace("''", "'")
    return {
        'ready': re.compile(re.escape(values['finish.done']).replace(r'\{0\}', r'[0-9.,]+')),
        'bound': values['start'].replace('{0}', '127.0.0.1').replace('{1}', str(BEDROCK_PORT)),
        'stopped': values['shutdown.done'],
        'signaling': f'Built-in signaling started on http://127.0.0.1:{BEDROCK_PORT}',
    }


def log_findings(text):
    text = ANSI.sub('', text)
    errors = []
    warnings = []
    for line in text.splitlines():
        if re.search(r'\b(?:ERROR|SEVERE|FATAL)\b|Exception in thread|^\s*Caused by:', line):
            errors.append(line)
        elif re.search(r'already exists and was registered again|Not registering custom|'
                       r'(?:Failed|Unable|Could not) to (?:load|register|read|create).*(?:pack|mapping|skull|item)',
                       line, re.I):
            errors.append(line)
        if re.search(r'\bWARN(?:ING)?\b', line):
            warnings.append(line)
    return errors, warnings


def check_dump(dump, inputs):
    require(dump.get('hash') == JAR_SHA, 'Running dump JAR hash mismatch')
    git = dump.get('gitInfo', {})
    require(str(git.get('buildNumber')) == '1333'
            and git.get('git.commit.id') == GEYSER_COMMIT, 'Running Geyser build/source mismatch')
    version = dump.get('versionInfo', {})
    require(version.get('name') == 'Geyser'
            and version.get('version') == f'2.12.2-b1333 (git-master-{GEYSER_COMMIT[:7]})',
            'Running Geyser version mismatch')
    protocols = version.get('mcInfo', {})
    for key in ('javaVersions', 'bedrockVersions', 'bedrockProtocols'):
        require(isinstance(protocols.get(key), list) and protocols[key], 'Missing declared ' + key)
    require(isinstance(protocols.get('javaProtocol'), int) and protocols['javaProtocol'] > 0
            and protocols.get('defaultBedrockProtocol') in protocols['bedrockProtocols'],
            'Missing declared protocol numbers')
    require(dump.get('userPlatforms') == {} and dump.get('connectionAttempts') == 0,
            'Unexpected client connection in isolated loader check')
    require(dump.get('extensionInfo') == [], 'Unexpected Geyser extension')
    active = dump.get('config', {})
    require(active.get('gameplay', {}).get('enable-custom-content') is True
            and active.get('gameplay', {}).get('enable-integrated-pack') is False,
            'Custom-content or integrated-pack configuration changed')
    require(active.get('enable-metrics') is False
            and str(active.get('bedrock', {}).get('signaling', {}).get('mode')).lower() == 'builtin'
            and active.get('bedrock', {}).get('signaling', {}).get('stun-discovery') is False,
            'Unexpected external registration/discovery configuration')
    packs = dump.get('packInfo', [])
    target = [p for p in packs if p.get('name') == inputs['pack_name']]
    require(len(packs) == 2 and len(target) == 1
            and target[0].get('type') == 'GeyserPathPackCodec' and target[0].get('size') == '1.94 MB',
            'Exact Slimefun pack and generated skull pack were not admitted')
    # With integrated blocks disabled, the pinned implementation has precisely
    # one built-in custom item (furnace minecart), plus one item per skull block.
    expected = {'customBlocks': inputs['skull_hashes'], 'customSkulls': inputs['skull_hashes'],
                'customItems': inputs['mapping_rows'] + inputs['skull_hashes'] + 1,
                'customEntities': 0}
    require(dump.get('mappingInfo') == expected, 'Actual custom registration counts differ')
    return {'name': version['name'], 'version': version['version'], 'build': 1333,
            'source_commit': GEYSER_COMMIT, 'jar_sha256': dump['hash'],
            'java_vm': {k: version.get(k) for k in ('javaName', 'javaVendor', 'javaVersion')},
            'declared_protocols': protocols, 'registered': expected, 'admitted_packs': packs,
            'connection_attempts': 0, 'connected_clients': 0}


class Console:
    def __init__(self, process):
        self.process = process
        self.selector = selectors.DefaultSelector()
        self.selector.register(process.stdout, selectors.EVENT_READ)
        self.raw = bytearray()

    def pump(self, wait=0.1):
        for key, _ in self.selector.select(wait):
            chunk = os.read(key.fileobj.fileno(), 65536)
            if not chunk:
                self.selector.unregister(key.fileobj)
            else:
                self.raw.extend(chunk)
                require(len(self.raw) <= MAX_LOG, 'Geyser console exceeded bounded log size')

    def text(self):
        return ANSI.sub('', self.raw.decode('utf-8', errors='replace'))

    def until(self, condition, seconds, description):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.pump()
            if condition():
                return
            require(self.process.poll() is None, 'Geyser exited before ' + description)
        raise ValueError('Timed out waiting for ' + description)

    def command(self, command):
        self.process.stdin.write((command + '\n').encode())
        self.process.stdin.flush()


def run(pack, jar, report_dir, scratch, expected_sha=PACK_SHA):
    require(file_sha(jar) == JAR_SHA, 'Wrong pinned Geyser standalone JAR')
    lifecycle = messages(jar)
    report_dir.mkdir(parents=False, exist_ok=False)
    report = {'schema': 1, 'status': 'FAILED', 'publication_allowed': False,
              'client_acceptance': False, 'limits': LIMITS, 'source_commit': os.getenv('GITHUB_SHA')}
    console = None
    process = None
    failure = None
    # Only this allowlist is given to the child: no repository token or host
    # GEYSER_* environment override can enter the isolated runtime.
    child_env = {k: os.environ[k] for k in ('PATH', 'JAVA_HOME', 'LANG', 'LC_ALL', 'TZ', 'TMPDIR')
                 if k in os.environ}
    with tempfile.TemporaryDirectory(prefix='v84-geyser-boot-', dir=scratch) as private:
        runtime = Path(private)
        try:
            inputs = stage_pack(pack, runtime, expected_sha)
            report['inputs'] = inputs
            config_raw = (json.dumps(config(), indent=2) + '\n').encode()
            (runtime / 'config.yml').write_bytes(config_raw)  # JSON is valid YAML.
            report['test_config_sha256'] = sha(config_raw)
            command = ['java', '-Xms128m', '-Xmx768m', '-Djava.awt.headless=true',
                       '-Dterminal.jline=false', '-Dterminal.ansi=false',
                       '-Duser.language=en', '-Duser.country=US', '-Dio.netty.eventLoopThreads=2',
                       '-jar', str(jar.resolve()), '--nogui']
            process = subprocess.Popen(command, cwd=runtime, env=child_env,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT)
            console = Console(process)
            console.until(lambda: lifecycle['ready'].search(console.text())
                          and lifecycle['bound'] in console.text()
                          and lifecycle['signaling'] in console.text(), STARTUP_SECONDS, 'complete startup')
            console.command('geyser dump offline')
            captured = {}

            def read_dump():
                path = runtime / 'dump.json'
                if not path.is_file():
                    return False
                require(not path.is_symlink() and path.stat().st_size <= 1_000_000, 'Unexpected dump file')
                try:
                    captured['dump'] = json.loads(path.read_text(encoding='utf-8'))
                    return True
                except json.JSONDecodeError:
                    return False

            console.until(read_dump, DUMP_SECONDS, 'local offline dump')
            # Preserve only numeric registration observations if validation fails.
            observed = captured['dump'].get('mappingInfo', {})
            report['observed_counts'] = {k: observed[k] for k in
                ('customBlocks', 'customSkulls', 'customItems', 'customEntities')
                if type(observed.get(k)) is int}
            report['runtime'] = check_dump(captured['dump'], inputs)
            console.command('geyser stop')
            deadline = time.monotonic() + STOP_SECONDS
            while process.poll() is None and time.monotonic() < deadline:
                console.pump()
            require(process.poll() == 0, 'Geyser did not exit cleanly after its stop command')
            while console.selector.get_map():
                console.pump()
            require(lifecycle['stopped'] in console.text(), 'Missing Geyser successful shutdown marker')
            for member in inputs['files']:
                require(file_sha(runtime / member['path']) == member['sha256'], 'Runtime changed an installed input')
            require(file_sha(pack) == expected_sha and file_sha(jar) == JAR_SHA, 'Original input bytes changed')
            errors, warnings = log_findings(console.text())
            report.update({'errors': errors, 'warnings': warnings, 'clean_stop': True,
                           'exit_code': process.returncode})
            require(not errors, 'Runtime reported an error or rejected mapping/pack')
            report['status'] = 'BOOT_VERIFIED_NO_CLIENTS'
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
            failure = str(exc)
            report['failure'] = failure
        finally:
            if process is not None and process.poll() is None:
                # A failed/timeout boot is never a pass, even if cleanup succeeds.
                try:
                    console.command('geyser stop')
                    deadline = time.monotonic() + STOP_SECONDS
                    while process.poll() is None and time.monotonic() < deadline:
                        console.pump()
                except (OSError, ValueError):
                    pass
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=10)
                report['cleanup_exit_code'] = process.returncode
            text = console.text() if console else ''
            report.setdefault('errors', log_findings(text)[0])
            report.setdefault('warnings', log_findings(text)[1])
            report['console_sha256'] = sha(text.encode())
            (report_dir / 'console.log').write_text(text, encoding='utf-8')
            if console:
                console.selector.close()
                process.stdout.close()
                process.stdin.close()
    report['private_runtime_removed'] = not runtime.exists()
    (report_dir / 'summary.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if failure else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pack', type=Path, required=True)
    parser.add_argument('--expected-sha256', default=PACK_SHA,
                        help='Checked-in outer archive pin. Runtime files are always pinned independently.')
    parser.add_argument('--geyser-jar', type=Path, required=True)
    parser.add_argument('--report-directory', type=Path, required=True)
    parser.add_argument('--scratch-directory', type=Path, required=True)
    args = parser.parse_args()
    return run(args.pack.resolve(), args.geyser_jar.resolve(), args.report_directory.resolve(),
               args.scratch_directory.resolve(), args.expected_sha256)


if __name__ == '__main__':
    raise SystemExit(main())
