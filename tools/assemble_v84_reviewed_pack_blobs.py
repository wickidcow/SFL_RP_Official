#!/usr/bin/env python3
"""Reassemble the *exact* v84 owner-reviewed ZIPs from immutable Git objects.

This is a nonpublishing ingress and structural-review stage, NOT a rights,
Java-client, Geyser-runtime, Bedrock-client, or server-data acceptance gate.
The official publisher's separate checked-in approval lock remains authoritative.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

if __package__:
    from . import verify_v84_source_set as official
else:
    import verify_v84_source_set as official

REPOSITORY = 'wickidcow/SFL_RP_Official'
EXPECTED_NAMES = {
    'java': 'SlimefunLegacyRPv2.zip',
    'models': 'SlimefunRP-item-models-yml.zip',
    'geyser': 'SlimefunLegacyRP_Geyser.zip',
}
MAX_FILE_BYTES = 16_000_000
MAX_PART_BYTES = 1_000_000
MAX_PARTS = 32
SHA1_RE = re.compile(r'[0-9a-f]{40}\Z')
SHA256_RE = re.compile(r'[0-9a-f]{64}\Z')


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def unique_json(raw: bytes) -> dict:
    def pairs(entries):
        result = {}
        for key, value in entries:
            require(key not in result, 'Duplicate JSON key: ' + key)
            result[key] = value
        return result
    result = json.loads(raw, object_pairs_hook=pairs)
    require(isinstance(result, dict), 'JSON root must be an object')
    return result


def read_json(path: Path) -> dict:
    require(path.is_file() and not path.is_symlink(), 'Not a regular source file')
    require(0 < path.stat().st_size < 16_384, 'Source metadata exceeds limit')
    return unique_json(path.read_bytes())


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_sha1(data: bytes) -> str:
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def validate_entry(obj: object, name: str, *, is_part: bool = False) -> dict:
    require(isinstance(obj, dict), 'Invalid blob entry: ' + name)
    keys = {'git_blob_sha1', 'bytes', 'sha256'} if is_part else {'name', 'git_blob_sha1', 'bytes', 'sha256'}
    require(set(obj) == keys, 'Unexpected blob entry keys: ' + name)
    require(isinstance(obj['git_blob_sha1'], str) and SHA1_RE.fullmatch(obj['git_blob_sha1']) is not None,
            'Invalid Git object SHA for ' + name)
    require(isinstance(obj['sha256'], str) and SHA256_RE.fullmatch(obj['sha256']) is not None,
            'Invalid SHA-256 for ' + name)
    maximum = MAX_PART_BYTES if is_part else MAX_FILE_BYTES
    require(type(obj['bytes']) is int and 0 < obj['bytes'] <= maximum, 'Invalid byte length for ' + name)
    if not is_part:
        require(obj['name'] == EXPECTED_NAMES[name], 'Unexpected ZIP filename for ' + name)
    return obj


def validate_source(manifest: dict, lock: dict) -> dict:
    require(set(manifest) == {'schema', 'release', 'status', 'repository', 'java', 'models', 'geyser', 'map_sha256'},
            'Unexpected ingress manifest shape')
    require(type(manifest['schema']) is int and manifest['schema'] == 1 and manifest['release'] == '4.1.84'
            and manifest['repository'] == REPOSITORY
            and manifest['status'] == 'STAGING_ONLY_NOT_APPROVED_FOR_PUBLICATION',
            'Source is not pinned to the v84 staging-only contract')
    require(set(lock) == {'schema', 'release', 'status', 'asset_sha256', 'evidence'},
            'Unexpected approval lock keys')
    require(type(lock['schema']) is int and lock['schema'] == 1 and lock['release'] == '4.1.84',
            'Wrong source lock release')
    pins = lock['asset_sha256']
    require(isinstance(pins, dict) and set(pins) == {'java', 'models', 'geyser', 'map'},
            'Missing source lock digests')
    require(all(isinstance(value, str) and SHA256_RE.fullmatch(value) is not None
                for value in pins.values()), 'Invalid source lock digest')
    if lock['status'] == 'PENDING_REVIEW':
        require(lock['evidence'] == {}, 'Pending review cannot carry approval evidence')
    else:
        # Reading an independently approved lock does not authorize this tool
        # to publish. It only supplies the exact evidence to the separate gate.
        evidence = official.validate_evidence({
            'schema': 1, 'release': '4.1.84', 'evidence': lock['evidence']})
        official.validate_publication_lock(lock, pins, evidence)
    require(manifest['map_sha256'] == pins['map'], 'Core model-map fingerprint differs')
    for role in ('java', 'models', 'geyser'):
        obj = manifest[role]
        if role == 'java':
            require(isinstance(obj, dict) and set(obj) == {'name','git_blob_sha1','bytes','sha256','parts'},
                    'Invalid multipart Java blob entry')
            validate_entry({k: v for k, v in obj.items() if k != 'parts'}, role)
            parts = obj['parts']
            require(isinstance(parts, list) and 1 < len(parts) <= MAX_PARTS, 'Invalid Java part count')
            seen = set()
            count = 0
            for i, part in enumerate(parts):
                validate_entry(part, f'java part {i}', is_part=True)
                require(part['git_blob_sha1'] not in seen, 'Duplicate Java part Git object')
                seen.add(part['git_blob_sha1'])
                count += part['bytes']
            require(count == obj['bytes'], 'Multipart Java sizes do not total the reviewed ZIP')
        else:
            validate_entry(obj, role)
        require(obj['sha256'] == pins[role], 'ZIP fingerprint differs from source lock: ' + role)
    require(len({part['git_blob_sha1'] for part in manifest['java']['parts']}
                | {manifest['models']['git_blob_sha1'], manifest['geyser']['git_blob_sha1']})
            == len(manifest['java']['parts']) + 2, 'Duplicate Git objects across archive roles')
    return pins


def decode_git_blob(record: dict, expected_sha: str, maximum: int) -> bytes:
    require(isinstance(record, dict) and record.get('sha') == expected_sha
            and record.get('encoding') == 'base64'
            and type(record.get('size')) is int and 0 < record['size'] <= maximum,
            'Unexpected Git blob identity, encoding or size')
    encoded = record.get('content')
    require(isinstance(encoded, str) and len(encoded) <= 4 * ((maximum + 2) // 3) + 200_000,
            'Git blob base64 payload exceeds bound')
    try:
        data = base64.b64decode(''.join(encoded.split()), validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError('Invalid Git blob base64 payload') from exc
    require(len(data) == record['size'] and git_sha1(data) == expected_sha,
            'Git blob content does not match SHA-1 and declared size')
    return data


def github_fetch(repo: str, sha: str) -> bytes:
    require(repo == REPOSITORY and SHA1_RE.fullmatch(sha) is not None, 'Git fetch outside exact repository')
    require(os.environ.get('GH_TOKEN'), 'Missing read-only GitHub Actions token')
    completed = subprocess.run(['gh', 'api', f'repos/{repo}/git/blobs/{sha}'],
                               capture_output=True, check=True, timeout=90)
    require(len(completed.stdout) <= 3_000_000, 'Git response size outside approved bound')
    record = unique_json(completed.stdout)
    return decode_git_blob(record, sha, 2_000_000)


def assemble(manifest: dict, lock: dict, fetch) -> tuple[dict[str, bytes], dict]:
    pins = validate_source(manifest, lock)
    names = EXPECTED_NAMES
    retrieved: dict[str, bytes] = {}
    parts = []
    for part in manifest['java']['parts']:
        raw = fetch(REPOSITORY, part['git_blob_sha1'])
        require(len(raw) == part['bytes'] and sha256(raw) == part['sha256']
                and git_sha1(raw) == part['git_blob_sha1'],
                'Java source-part content differs from pinned review')
        parts.append(raw)
    whole = b''.join(parts)
    source = manifest['java']
    require(len(whole) == source['bytes'] and len(whole) <= MAX_FILE_BYTES
            and sha256(whole) == source['sha256'] and git_sha1(whole) == source['git_blob_sha1'],
            'Reassembled Java archive differs from the original reviewed exact ZIP')
    retrieved[names['java']] = whole
    for role in ('models', 'geyser'):
        source = manifest[role]
        raw = fetch(REPOSITORY, source['git_blob_sha1'])
        require(len(raw) == source['bytes'] and sha256(raw) == pins[role]
                and git_sha1(raw) == source['git_blob_sha1'],
                'Companion archive differs from pinned review: ' + role)
        retrieved[names[role]] = raw
    evidence_bytes = None
    if lock['status'] == 'APPROVED_FOR_PUBLICATION':
        evidence_bytes = (json.dumps({
            'schema': 1, 'release': '4.1.84', 'evidence': lock['evidence']},
            indent=2, sort_keys=True) + '\n').encode('utf-8')
        retrieved['review-evidence.json'] = evidence_bytes
    receipt = {
        'schema': 1, 'release': '4.1.84', 'status': 'STATIC_ONLY_NOT_APPROVED_FOR_PUBLICATION',
        'source_repository': REPOSITORY,
        'files': {role: {'name': names[role], 'bytes': len(retrieved[names[role]]),
                         'sha256': sha256(retrieved[names[role]])}
                  for role in ('java','models','geyser')},
        'java_part_git_shas': [part['git_blob_sha1'] for part in manifest['java']['parts']],
        'approved_for_publication': False,
        'review_evidence_sha256': sha256(evidence_bytes) if evidence_bytes is not None else None,
    }
    return retrieved, receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--approval-lock', type=Path, required=True)
    parser.add_argument('--output-directory', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    manifest, lock = read_json(args.manifest), read_json(args.approval_lock)
    require(not args.output_directory.exists() and args.output_directory.parent.is_dir(),
            'Refuse to replace an existing source candidate directory')
    require(not args.receipt.exists(), 'Refuse to replace existing source receipt')
    files, receipt = assemble(manifest, lock, github_fetch)
    args.output_directory.mkdir(mode=0o700)
    for name, data in files.items():
        (args.output_directory/name).write_bytes(data)
    receipt['source_commit'] = os.environ.get('GITHUB_SHA')
    args.receipt.write_text(json.dumps(receipt, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    print('Exact three v84 source ZIPs reconstructed from Git objects; this stage does not publish.')


if __name__ == '__main__':
    main()
