#!/usr/bin/env python3
"""Prepare linked v84 model-guide and Geyser metadata for independent review.

This does NOT establish that linked client evidence is genuine. A maintainer must
inspect every linked record before authoring the approval receipt, and the
independent checked-in official publisher lock must also be approved later.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import unicodedata
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

SOURCE_SHA = '80f09d20715f925e82c0c23d0a19dee484aa1df2b66dc4e4edc24796895a1e69'
JAVA_SHA = 'c0f4d9dc0c5044f655bfc12757246b6185ee06eea74248ed1b5db3997452cd21'
MODELS_SHA = 'fbae515996690d991e703ba0d52a31b2d642d7b653fe7b59fbec6c523b95dbe4'
MAP_SHA = 'b7f8a5c3fc7ff2d1f377c84c4d7792301fbc0dde313dc28da0a93abcdf01972c'
BEDROCK_SHA = '98d5aad27023c74789cbc233cb80925ca141cbf8b5f54617473d434a5976735f'
GPL_SHA = '3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986'
SOURCE_COMMIT = 'ae7384f5664d94b5ad023e725defc96ed47f7b56'
SOURCE_RUN = 49460754253
OWNER_RECORDS = ('https://github.com/wickidcow/SFL_RP_Official/blob/'
                 '5b5619ad7ad2be2b024c52ea10bd4cceec4f958f/review/evidence/')
DEFERRAL_URL = OWNER_RECORDS + 'v84-owner-bedrock-visual-deferral.md'
RUNTIME_URL = 'https://github.com/wickidcow/SFL_RP_Official/actions/runs/49565619450'
DEFERRED = 'OWNER_DEFERRED'
FINAL_MODELS_SHA = '0fc0b458c1bde09d22dbf5f21f5449a524c0c9bd8dad1e308f718466dfdd8107'
PRESERVED_SHA = '7bc40a54304d7603b8bd2379484e2e033d9590366696f1ad43ed4d432414939e'
LIMITATION = 'The owner deferred Bedrock client visual testing. In-game rendering remains unverified.'
MODELS_NAME = 'SlimefunRP-item-models-yml.zip'
GEYSER_NAME = 'SlimefunLegacyRP_Geyser.zip'
PENDING_LINE = b'CANDIDATE STATUS: Pending final v84 qualification; not an official release.\n'
QUALIFIED_LINE = b'RELEASE STATUS: Qualified for v4.1.84.\n'
EVIDENCE_TOPICS = frozenset(('java_client', 'geyser_runtime', 'bedrock_client', 'distribution_rights', 'official_source'))
PROVENANCE = 'AUDIT/provenance.json'
RESTORED = 'AUDIT/RESTORED-MAPPINGS-VERIFICATION.json'
RESTORED_SHA = '5f8429007f4c7ab0d6b658b06a67126f73d06100ecb0885e557d37fac25b3e6e'
ARMOR = 'AUDIT/ARMOR-ICON-VERIFICATION.json'
MCPACK = 'Geyser-Spigot/packs/SlimefunBedrockRP_1.0.11.mcpack'
MODIFIED = frozenset((PROVENANCE, ARMOR, 'README.txt', 'SHA256SUMS.txt'))
ADDED = frozenset(('AUDIT/FINALIZATION-EVIDENCE.json', 'LICENSE.txt'))
ZIP_MAX_BYTES = 16_000_000
ZIP_MAX_ENTRIES = 128
ZIP_MAX_EXPANDED = 64_000_000


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unique_json(raw: bytes) -> dict:
    def no_duplicate(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'Duplicate JSON key: ' + key)
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=no_duplicate)
    require(type(value) is dict, 'Expected JSON object')
    return value


def pretty(obj: dict) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')


def regular(path: Path, *, limit: int) -> bytes:
    require(path.is_file() and not path.is_symlink(), 'Not a regular file: ' + str(path))
    require(0 < path.stat().st_size <= limit, 'Invalid file size: ' + str(path))
    return path.read_bytes()


def safe_zip(raw: bytes):
    require(0 < len(raw) <= ZIP_MAX_BYTES, 'Oversized input ZIP')
    archive = ZipFile(io.BytesIO(raw))
    try:
        members = archive.infolist()
        require(0 < len(members) <= ZIP_MAX_ENTRIES, 'Unexpected ZIP entry count')
        require(sum(i.file_size for i in members) <= ZIP_MAX_EXPANDED, 'Expanded ZIP size limit')
        seen = set()
        paths = {}
        for info in members:
            p = info.filename
            require(p and not p.endswith('/') and not p.startswith('/') and '\\' not in p,
                    'Unsafe ZIP entry')
            parts = PurePosixPath(p).parts
            require(all(x not in ('', '.', '..') for x in parts) and not re.match(r'^[A-Za-z]:', p),
                    'Unsafe ZIP path')
            key = unicodedata.normalize('NFC', p).casefold()
            require(key not in seen, 'Duplicate/ambiguous ZIP entry')
            seen.add(key)
            mode = info.external_attr >> 16
            require(not mode or stat.S_IFMT(mode) in (0, stat.S_IFREG), 'Special ZIP member')
            require(not info.flag_bits & 1 and info.file_size <= 32_000_000,
                    'Encrypted or oversized ZIP member')
            for index in range(1, len(parts)):
                folder = '/'.join(parts[:index]); key_parent = unicodedata.normalize('NFC', folder).casefold()
                if key_parent in paths:
                    require(paths[key_parent] == folder, 'Ambiguous parent directory')
                paths[key_parent] = folder
            require(key not in paths, 'ZIP path impersonates directory')
        require(archive.testzip() is None, 'ZIP CRC failure')
        return archive
    except BaseException:
        archive.close()
        raise


def source_members(raw: bytes) -> tuple[list, dict]:
    require(sha256(raw) == SOURCE_SHA, 'Staged Geyser ZIP hash differs from official candidate')
    with safe_zip(raw) as z:
        original = {i.filename:z.read(i) for i in z.infolist()}
        info = list(z.infolist())
    require(len(original) == 30 and MCPACK in original and RESTORED in original and MODIFIED <= set(original),
            'Staged Geyser member layout differs')
    require(sha256(original[MCPACK]) == BEDROCK_SHA, 'Bedrock mcpack differs')
    require(sha256(original[RESTORED]) == RESTORED_SHA, 'Historical 1.0.10 review bytes differ')
    p = unique_json(original[PROVENANCE]); armor = unique_json(original[ARMOR])
    expected = {'input_java_sha256':JAVA_SHA, 'input_models_zip_sha256':MODELS_SHA,
                'input_models_yaml_sha256':MAP_SHA, 'slimefun_mcpack_sha256':BEDROCK_SHA}
    require(all(p.get(key) == sha for key,sha in expected.items()), 'Staged source provenance mismatch')
    require(p.get('status') == 'STAGING_NOT_APPROVED_FOR_PUBLICATION' and
            p.get('distribution_rights') == 'NOT_CLEARED' and
            all(p.get(topic) == 'NOT_VERIFIED' for topic in ('java_client','geyser_runtime','bedrock_client')),
            'Unexpected staged Geyser acceptance fields')
    require(p.get('counts',{}).get('total_slimefun_mappings') == 2734 and
            p.get('counts',{}).get('assigned_slimefun_ids') == 2596 and
            p.get('counts',{}).get('atlas_entries') == 3178, 'Mapping roster differs')
    require(armor.get('status') == 'STATIC_REVIEW_ONLY_NOT_APPROVED_FOR_PUBLICATION' and
            armor.get('publication_allowed') is False and
            armor.get('distribution_rights') == 'NOT_CLEARED' and
            all(armor.get(topic) == 'NOT_VERIFIED' for topic in ('java_client','geyser_runtime','bedrock_client')),
            'Unexpected current armor acceptance fields')
    require(armor.get('mcpack') == MCPACK and armor.get('mcpack_sha256') == BEDROCK_SHA and
            armor.get('model_map_sha256') == MAP_SHA and armor.get('counts',{}).get('added_armor_routes') == 127 and
            armor.get('counts',{}).get('total_mapping_rows') == 2734 and
            armor.get('counts',{}).get('atlas_entries') == 3178,
            'Current armor audit refers to another candidate')
    recorded = original['SHA256SUMS.txt'].decode('ascii').splitlines()
    computed = [sha256(data) + '  ' + name for name,data in sorted(original.items()) if name!='SHA256SUMS.txt']
    require(recorded == computed, 'Staged self-checksums differ')
    return info, original


def model_members(raw: bytes) -> tuple[list, dict]:
    require(sha256(raw) == MODELS_SHA, 'Staged models ZIP hash differs from official candidate')
    with safe_zip(raw) as z:
        entries = z.infolist()
        require(set(z.namelist()) == {'item-models.yml', 'README.txt', 'SHA256SUMS.txt'},
                'Unexpected models ZIP layout')
        original = {i.filename: z.read(i) for i in entries}
    require(sha256(original['item-models.yml']) == MAP_SHA, 'Model map differs')
    require(original['SHA256SUMS.txt'].decode('ascii').splitlines() == [
        MAP_SHA + '  item-models.yml', JAVA_SHA + '  SlimefunLegacyRPv2.zip'],
        'Model companion checksums differ')
    guide = original['README.txt']
    require(guide.endswith(PENDING_LINE) and guide.count(b'CANDIDATE STATUS:') == 1
            and b'RELEASE STATUS:' not in guide, 'Unexpected operator guide status')
    return entries, original


def approved_receipt(raw: bytes) -> dict:
    record = unique_json(raw)
    require(set(record) == {'schema','release','status','source','review_evidence','bedrock_client'},
            'Unexpected receipt fields')
    require(type(record['schema']) is int and record['schema'] == 1 and record['release'] == '4.1.84'
            and record['status'] == 'APPROVED_FOR_JOINT_METADATA_FINALIZATION',
            'Missing explicit approval for model guide and Geyser metadata')
    source = record['source']
    require(type(source) is dict and type(source.get('official_staging_run')) is int and source == {
        'staged_geyser_sha256':SOURCE_SHA, 'java_sha256':JAVA_SHA,
        'models_sha256':MODELS_SHA, 'model_map_sha256':MAP_SHA,
        'bedrock_mcpack_sha256':BEDROCK_SHA, 'official_source_commit':SOURCE_COMMIT,
        'official_staging_run':SOURCE_RUN}, 'Evidence refers to another candidate')
    refs = record['review_evidence']
    require(type(refs) is dict and set(refs) == EVIDENCE_TOPICS, 'Missing one or more review topics')
    for label,ref in refs.items():
        require(type(ref) is str and 0 < len(ref) < 1024, 'Invalid evidence reference: ' + label)
        parsed = urlsplit(ref)
        require(ref.startswith('https://github.com/') and parsed.netloc == 'github.com' and
                parsed.path.startswith('/wickidcow/') and len(parsed.path.strip('/').split('/')) >= 4
                and not any(c.isspace() for c in ref) and '#' not in ref and '?' not in ref,
                'Expected reviewed public GitHub evidence URL for ' + label)
    require(len(set(refs.values())) == len(refs), 'Each review topic needs distinct evidence')
    require(refs['official_source'] ==
            'https://github.com/wickidcow/SFL_RP_Official/actions/runs/' + str(SOURCE_RUN),
            'Wrong official staging source evidence')
    state = record['bedrock_client']
    require(state in ('VERIFIED', DEFERRED), 'Missing Bedrock review decision')
    require((state == DEFERRED) == (refs['bedrock_client'] == DEFERRAL_URL)
            and (state == DEFERRED or all('v84-owner-bedrock-visual-deferral.md' not in v for v in refs.values())),
            'Bedrock decision differs from the exact owner deferral')
    if state == DEFERRED:
        require(refs['java_client'] == OWNER_RECORDS + 'v84-owner-java-visual-acceptance.md'
                and refs['distribution_rights'] == OWNER_RECORDS + 'v84-owner-distribution-attestation.md'
                and refs['geyser_runtime'] == RUNTIME_URL,
                'Deferred review requires the exact owner records and an independent runtime run')
    return record


def release_readme(state) -> bytes:
    scope = (LIMITATION + '\nGeyser was checked in isolation with no connected clients. Java visual\n'
             'acceptance was owner-reported without a client build or served ZIP digest.\n\n'
             if state == DEFERRED else '')
    return ('''SLIMEFUN LEGACY v4.1.84 — OPTIONAL GEYSER/BEDROCK RESOURCE PACK

''' + scope + '''Use this optional pack with the matching v4.1.84 Java model pack.
It carries 2,734 custom-item mappings and the exact
reviewed SlimefunBedrockRP_1.0.11.mcpack, including historical alias IDs.
The 127 added armor inventory/guide routes include 36 Supreme routes and
91 other source-backed registrations. All 2,607 earlier mapping rows and
their existing icon bytes are preserved.

SERVER OWNER INSTALLATION (BACK UP FIRST)
1. Stop the Geyser server and save a copy of its Geyser-Spigot directory.
2. Move older SlimefunBedrockRP files out of the ACTIVE packs folder. The
   successor keeps the SAME Bedrock UUIDs and advances to version 1.0.11;
   do not load both generations. Back up and move obsolete Slimefun-only
   custom mappings too. Review shared mapping ownership before replacement;
   do not bulk-delete unrelated or site-specific definitions.
3. Merge the contents of the Geyser-Spigot folder into plugins/Geyser-Spigot/.
   Do not replace other plugins, resource packs or Albion-specific data.
4. Restart; verify custom content is enabled, the Geyser mappings load without
   duplicate-identifier warnings, and a real Bedrock client accepts the pack.
5. Confirm IE2 cards, machine/pet/armor icons and player-head items on Bedrock.
   If problems occur, stop Geyser and restore the backed-up directory.

No player inventory, Slimefun database, QuickShop template or stored machine
should be rewritten to install this optional resource pack. Slimefun Doctor
is not required for this installation.

Inventory icons do not establish worn-armor, trim or dye/tint parity. Four
highest-tier Supreme icons use static frame zero of the original Java
animations. Legacy custom-model-data mappings use minimum thresholds, not
equality; unregistered higher values in gaps may inherit a lower mapping.
Known registered controls and original mapped numbers are recorded in the
armor audit. They are not a complete 45-addon native runtime census.

The review decisions and their source records are listed in
AUDIT/FINALIZATION-EVIDENCE.json. Only current provenance and armor-audit
acceptance metadata, this guide and self-checksums change in finalization.
The historical 1.0.10 restoration audit remains byte-identical. Original
static audit limits and registry observations are retained as source evidence;
the finalization receipt records the scope of each review.
All 2,734 mapping rows and the nested 1.0.11 pack remain byte-identical.
Thanks to Dexter_4 for helping resolve the player-head rendering issue.
The included LICENSE.txt is GNU GPL version 3. Original contributor credits
are preserved in AUDIT/SOURCE-CREDITS.json; complete modifiable sources:
https://github.com/wickidcow/SFL_RP_Official

This file alone does not prove the actual receiving client's configuration.
''').encode('utf-8')


def finalize(stage: bytes, models: bytes, evidence: bytes, license_text: bytes) -> tuple[bytes, bytes, dict]:
    require(sha256(license_text) == GPL_SHA, 'Wrong reviewed GNU GPLv3 license bytes')
    entries, originals = source_members(stage)
    model_entries, model_files = model_members(models)
    receipt = approved_receipt(evidence)

    # Only the exact pending footer may change. The checksum list covers the
    # model YAML and Java pack, both of which retain their original bytes.
    guide = model_files['README.txt']
    model_files['README.txt'] = guide.removesuffix(PENDING_LINE) + QUALIFIED_LINE
    model_out = io.BytesIO()
    with ZipFile(model_out, 'w') as out:
        for entry in model_entries:
            out.writestr(entry, model_files[entry.filename])
    new_models = model_out.getvalue()
    with safe_zip(new_models) as z:
        require({name: z.read(name) for name in z.namelist()} == model_files, 'Model output mismatch')
    models_digest = sha256(new_models)

    state = receipt['bedrock_client']
    if state == DEFERRED:
        require(models_digest == FINAL_MODELS_SHA, 'Deferred review requires the exact model guide')
    final = dict(originals)
    prov = unique_json(final[PROVENANCE]); armor = unique_json(final[ARMOR])
    prov.update(status='VERIFIED_FOR_PUBLICATION', input_models_zip_sha256=models_digest,
                distribution_rights='CLEARED',
                java_client='VERIFIED', geyser_runtime='VERIFIED', bedrock_client=state)
    prov['notes'] = [s for s in prov.get('notes', []) if 'Never distribute this test ZIP' not in s]
    prov['notes'].append('Reviewed runtime/rights records: AUDIT/FINALIZATION-EVIDENCE.json')
    if state == DEFERRED:
        prov['notes'].append(LIMITATION)
    armor.update(status='VERIFIED_FOR_PUBLICATION', distribution_rights='CLEARED',
                 java_client='VERIFIED', geyser_runtime='VERIFIED', bedrock_client=state,
                 publication_allowed=True)
    final[PROVENANCE] = pretty(prov)
    final[ARMOR] = pretty(armor)
    final['AUDIT/FINALIZATION-EVIDENCE.json'] = pretty({**receipt, 'stage_zip_sha256':SOURCE_SHA,
        'final_models_zip_sha256':models_digest,
        'release_readiness':'FINAL_METADATA_REVIEW_REQUIRED',
        'review_warning':'Evidence URLs are not independently authenticated by this offline tool.'})
    final['README.txt'] = release_readme(state)
    final['LICENSE.txt'] = license_text
    final['SHA256SUMS.txt'] = ('\n'.join(sha256(data)+'  '+name for name,data in sorted(final.items())
                                          if name != 'SHA256SUMS.txt')+'\n').encode('ascii')
    rawout = io.BytesIO()
    with ZipFile(rawout,'w') as out:
        for info in entries:
            out.writestr(info, final[info.filename])
        for name in sorted(ADDED):
            out.writestr(ZipInfo(name), final[name], compress_type=ZIP_DEFLATED)
    resulting = rawout.getvalue()
    with safe_zip(resulting) as z:
        observed = {i.filename:z.read(i) for i in z.infolist()}
        require(observed == final, 'Output archive verification mismatch')
    for name in originals:
        if name not in MODIFIED:
            require(final[name] == originals[name], 'Mapped artwork or mapping modified: '+name)
    require(set(final)-set(originals) == ADDED, 'Unexpected output archive additions')
    report = {'schema':1,'status':'METADATA_REVIEW_CANDIDATE_NOT_PUBLISHED',
              'original_models_sha256':MODELS_SHA,'new_models_sha256':models_digest,
              'model_map_sha256':MAP_SHA,'modified_model_members':['README.txt'],
              'original_geyser_sha256':SOURCE_SHA,'new_geyser_sha256':sha256(resulting),
              'bedrock_mcpack_sha256':BEDROCK_SHA,'staged_members':len(originals),
              'new_members':len(final),'modified_metadata':sorted(MODIFIED),
              'added_metadata':sorted(ADDED),'preserved_byte_identical_members':len(originals)-len(MODIFIED),
              'human_review_still_required':True,'official_release_created':False,'bedrock_client':state}
    return new_models,resulting,report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage',required=True,type=Path)
    p.add_argument('--models',type=Path,help='Original pinned model companion ZIP, required for output')
    p.add_argument('--evidence',type=Path,help='Explicit public evidence receipt, not private player data')
    p.add_argument('--license',type=Path,help='Exact GNU GPLv3 LICENSE from official source')
    p.add_argument('--output',type=Path,help='New directory for both linked review ZIPs')
    p.add_argument('--confirm-reviewed',action='store_true')
    args=p.parse_args()
    stage=regular(args.stage,limit=ZIP_MAX_BYTES)
    members,original=source_members(stage)
    models = regular(args.models, limit=ZIP_MAX_BYTES) if args.models else None
    if args.output is None:
        if models is not None:
            model_members(models)
        print(json.dumps({'status':'READ_ONLY_NO_REVIEW_DECISION',
                          'stage_sha256':sha256(stage),'bedrock_sha256':sha256(original[MCPACK]),
                          'models_sha256':sha256(models) if models is not None else None,
                          'mappings':2734,'armor_routes':127,'atlas_entries':3178,'members':len(members),
                          'required_topics':sorted(EVIDENCE_TOPICS)},indent=2))
        return
    require(args.confirm_reviewed and args.evidence and args.license and models is not None,
            'Explicit evidence, LICENSE, --models and --confirm-reviewed required for joint output')
    output = args.output.absolute()
    require(output.resolve() == output and not output.exists() and output.parent.is_dir(),
            'Output must be a new directory under an existing real path')
    new_models, new_geyser, report = finalize(stage, models, regular(args.evidence, limit=16384),
                                             regular(args.license, limit=100000))
    # A failed second write must never leave a standalone qualified guide.
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        pair = Path(temp) / 'review'
        pair.mkdir()
        for name, data in ((MODELS_NAME, new_models), (GEYSER_NAME, new_geyser)):
            path = pair / name
            path.write_bytes(data)
            require(path.read_bytes() == data, 'Review file differs after writing: ' + name)
        require(not output.exists() and not output.is_symlink(), 'Output already exists')
        pair.rename(output)
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
