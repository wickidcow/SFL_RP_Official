#!/usr/bin/env python3
"""Fail-closed, read-only official-source preflight for coordinated v84 RP assets.

This validates structural/byte provenance, not art rights, in-game rendering,
Bedrock support, or Slimefun core compatibility. A static PASS cannot publish.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import unicodedata
from urllib.parse import urlsplit
import zipfile

if __package__:
    from . import verify_v84_supreme_armor as armor, prepare_v84_geyser_final as finalizer
else:
    import verify_v84_supreme_armor as armor
    import prepare_v84_geyser_final as finalizer

NAMES={
    'java':'SlimefunLegacyRPv2.zip',
    'models':'SlimefunRP-item-models-yml.zip',
    'geyser':'SlimefunLegacyRP_Geyser.zip',
}
ALIAS='SlimefunLegacyRP.zip'
EXPECTED_MAP_COUNT=2596
EXPECTED_GEYSER_COUNT=2734
EXPECTED_MCPACK='Geyser-Spigot/packs/SlimefunBedrockRP_1.0.11.mcpack'
REVIEW_KEYS={'java_client','geyser_runtime','bedrock_client','distribution_rights','official_source'}
SWORDS={
    2200237:'slimefun:item/slimefun/weapons/blade_of_vampires',
    2201249:'extra_gear:item/swords/gilded_iron_sword',
    2201427:'bump:item/magical_weapons/guard_sword',
    2201430:'bump:item/magical_weapons/sky_sword',
}


def require(ok,message):
    if not ok:raise ValueError(message)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def regular_file(path):
    require(path.is_file() and not path.is_symlink(),'Missing regular file: '+str(path))
    require(0<path.stat().st_size<128*1024*1024,'Unexpected file size: '+str(path))
    return path.read_bytes()


def safe_zip(raw):
    """Validate archive metadata before any decompression or member access.

    A small compressed ZIP cannot bypass the expanded-byte ceiling. Implicit
    parents participate in collision checks because Windows may interpret
    differently cased or Unicode-normalized names as the same file.
    """
    archive = zipfile.ZipFile(io.BytesIO(raw))
    infos = archive.infolist()
    require(len(infos) <= 30000, 'Too many ZIP entries')
    require(sum(info.file_size for info in infos) <= 64 * 1024 * 1024,
            'ZIP expanded-byte ceiling exceeded')
    paths = {}
    actual_members = set()
    for member in infos:
        n = member.filename
        is_dir = member.is_dir()
        require(n and n == member.orig_filename and not n.startswith('/') and '\\' not in n,
                'Unsafe member')
        require(member.file_size < 32 * 1024 * 1024, 'Unexpectedly large embedded member ' + n)
        require(not is_dir or member.file_size == 0, 'Directory carries ZIP payload')
        require(not member.flag_bits & 1, 'Encrypted ZIP member')
        if member.create_system == 3:
            mode = stat.S_IFMT(member.external_attr >> 16)
            require(mode in (0, stat.S_IFDIR if is_dir else stat.S_IFREG),
                    'Unsupported special ZIP member')
        identity = unicodedata.normalize('NFC', unicodedata.normalize('NFD', n).casefold())
        require(identity not in actual_members, 'Duplicate ZIP member ' + n)
        actual_members.add(identity)
        parts = n.rstrip('/').split('/')
        require(all(part not in ('', '.', '..') and part == part.rstrip(' .') and
                    not any(c in '<>:"\\|?*' or ord(c) < 32 or ord(c) == 127 for c in part)
                    for part in parts), 'Unsafe member path ' + n)
        for end in range(1, len(parts) + 1):
            path = '/'.join(parts[:end])
            is_directory = is_dir or end < len(parts)
            folded = unicodedata.normalize('NFC', unicodedata.normalize('NFD', path).casefold())
            record = (path, is_directory)
            previous = paths.setdefault(folded, record)
            require(previous == record, 'Ambiguous ZIP member/parent ' + path)
    require(archive.testzip() is None, 'ZIP CRC error')
    return archive


def unique_json(raw):
    def unique(pairs):
        d={}
        for key,val in pairs:
            require(key not in d,'Duplicate JSON key '+key)
            d[key]=val
        return d
    return json.loads(raw,object_pairs_hook=unique)


def parse_map(raw):
    result={}
    for line in raw.decode('utf-8').splitlines():
        if not line.strip() or line.startswith('#'):continue
        match=re.fullmatch(r'([^:#]+):\s*(\d+)\s*',line)
        require(match is not None,'Unrecognized model declaration')
        name,value=match.groups()
        require(name not in result and int(value)>0,'Duplicate or zero model ID')
        result[name]=int(value)
    require(len(result)==EXPECTED_MAP_COUNT,'Unreviewed model count')
    require(result['IE_INFINITY_SWORD']==2302210 and result['SUPREME_SWORD_SUPREME']==2201900,
            'Canonical sword identity changed')
    return result


def matching_java(java,models_zip):
    with safe_zip(java) as z:
        names=set(z.namelist())
        meta=unique_json(z.read('pack.mcmeta'))['pack']
        require(meta['min_format']==[75,0] and meta['max_format']>=[104,0],
                'Minecraft 26.4 format 104 unsupported')
        for prefix in ('','sfl_26_1_plus/'):
            node=unique_json(z.read(prefix+'assets/minecraft/items/golden_sword.json'))
            found={}
            def walk(item):
                if isinstance(item,dict):
                    if item.get('threshold') in SWORDS and isinstance(item.get('model'),dict):
                        key=item['threshold'];found.setdefault(key,[]).append(item['model'].get('model'))
                    for val in item.values():walk(val)
                elif isinstance(item,list):
                    for val in item:walk(val)
            walk(node)
            for number,target in SWORDS.items():
                require(found.get(number)==[target],'Golden Sword route missing or overridden')
                ns,path=target.split(':',1)
                data=unique_json(z.read('assets/'+ns+'/models/'+path+'.json'))
                for tex in data.get('textures',{}).values():
                    if not isinstance(tex,str) or tex.startswith('#'):continue
                    txns,rel=tex.split(':',1)
                    require(txns=='minecraft' or 'assets/'+txns+'/textures/'+rel+'.png' in names,
                            'Missing Golden Sword PNG')
        require(not any(n.startswith('assets/minecraft/shaders/') for n in names),
                'Custom shaders require separate 26.4 validation')
    with safe_zip(models_zip) as z:
        require(set(z.namelist())=={'item-models.yml','README.txt','SHA256SUMS.txt'},
                'Companion ZIP layout mismatch')
        yaml=z.read('item-models.yml')
        require(yaml.decode('utf-8').splitlines().count('# Java pack SHA-256: '+digest(java))==1,
                'Stale YAML Java pack fingerprint')
        rows=parse_map(yaml)
        checks=z.read('SHA256SUMS.txt').decode().splitlines()
        require(checks==[digest(yaml)+'  item-models.yml',digest(java)+'  '+NAMES['java']],
                'Companion checksums do not match')
    return yaml,rows


def check_atlas(atlas,member_names):
    require(isinstance(atlas,dict),'Invalid atlas object')
    for icon,row in atlas.items():
        values=row.get('textures')
        values=[values] if isinstance(values,str) else values
        require(isinstance(values,list) and len(values)>0,'Invalid atlas textures for '+icon)
        for path in values:
            require(isinstance(path,str) and path.startswith('textures/')
                    and '..' not in PurePosixPath(path).parts and '\\' not in path,'Unsafe atlas path')
            endings=(path,) if path.endswith(('.png','.tga','.jpg','.jpeg')) else tuple(path+x for x in ('.png','.tga','.jpg','.jpeg'))
            require(any(v in member_names for v in endings),'Missing atlas file '+path)


def matching_geyser(geypack,java,yaml,models,expected_model_count):
    with safe_zip(geypack) as z:
        names=set(z.namelist())
        require(EXPECTED_MCPACK in names,'Missing reviewed v84 Bedrock mcpack')
        require([n for n in names if n.lower().endswith('.mcpack')]==[EXPECTED_MCPACK],
                'Extra/duplicate Bedrock packs')
        require(not any('albion' in n.lower() or 'valhallammo' in n.lower() for n in names),
                'Site-specific Albion/Valhalla resource leaked')
        provenance=unique_json(z.read('AUDIT/provenance.json'))
        for key,value in [('input_java_sha256',digest(java)),('input_models_yaml_sha256',digest(yaml)),
                          ('input_models_zip_sha256',digest(models))]:
            require(provenance.get(key)==value,'Geyser provenance mismatch: '+key)
        mcp=z.read(EXPECTED_MCPACK)
        require(provenance.get('slimefun_mcpack_sha256')==digest(mcp),'Bedrock source checksum mismatch')
        with safe_zip(mcp) as bed:
            meta=unique_json(bed.read('manifest.json'))
            require(meta['header']['version']==[1,0,11], 'Unexpected Bedrock pack version')
            atlas=unique_json(bed.read('textures/item_texture.json'))['texture_data']
            check_atlas(atlas,set(bed.namelist()))
            with safe_zip(java) as java_archive:
                armor_routes = len(armor.verify(java_archive, parse_map(yaml), z, bed))
        pairs=set();identifiers=set();icons=set()
        for name in names:
            if name.startswith('Geyser-Spigot/custom_mappings/') and name.endswith('.json'):
                rows=unique_json(z.read(name)).get('items',{})
                for carrier,entries in rows.items():
                    for entry in entries:
                        key=carrier,entry['custom_model_data'];ident=entry['bedrock_identifier']
                        require(key not in pairs and ident not in identifiers,'Duplicate Geyser item identity')
                        pairs.add(key);identifiers.add(ident);icons.add(entry['bedrock_options']['icon'])
        require(len(pairs)==EXPECTED_GEYSER_COUNT and icons<=set(atlas),'Bedrock mapping coverage differs')
        require(('minecraft:netherite_sword',2302210) in pairs and
                ('minecraft:netherite_sword',2305143) in pairs and
                ('minecraft:netherite_sword',2201900) in pairs,
                'Sword identity mapping not preserved')
        require(provenance['counts']['assigned_slimefun_ids']==expected_model_count and
                provenance['counts']['total_slimefun_mappings']==len(pairs) and
                provenance['counts']['atlas_entries']==len(atlas),'Unreviewed Bedrock counts')
        return {'mappings':len(pairs),'atlas_entries':len(atlas),'armor_routes_checked':armor_routes,
                'mcpack_sha256':digest(mcp),
                'pack_uuid':meta['header']['uuid'],'provenance_status':provenance.get('status')}


def validate_evidence(document):
    """Validate the shared evidence contract before serializing or publishing."""
    require(document.get('schema')==1 and document.get('release')=='4.1.84',
            'Wrong v84 review evidence schema')
    evidence=document.get('evidence')
    require(isinstance(evidence,dict) and set(evidence)==REVIEW_KEYS,'Missing review evidence')
    for topic,url in evidence.items():
        require(isinstance(url,str) and len(url)<1024,'Invalid approval reference: '+topic)
        parsed=urlsplit(url)
        require(parsed.scheme=='https' and parsed.hostname and parsed.path not in ('','/')
                and not parsed.username and not parsed.password and not parsed.fragment,
                'Unsupported review URL: '+topic)
        require(not parsed.hostname.endswith(('.invalid','.example','.test','.localhost')),
                'Placeholder review not accepted: '+topic)
    return evidence


def approve_evidence(path):
    return validate_evidence(unique_json(regular_file(path)))


def validate_publication_lock(record, expected, evidence):
    """Validate a parsed checked-in lock without manufacturing its approval."""
    require(isinstance(record,dict) and set(record)=={
        'schema','release','status','asset_sha256','evidence'}, 'Unexpected approval lock fields')
    require(type(record['schema']) is int and record['schema']==1
            and record['release']=='4.1.84', 'Wrong approval lock release')
    require(record['status']=='APPROVED_FOR_PUBLICATION',
            'v84 publication has not been explicitly approved')
    require(record['asset_sha256']==expected, 'Approved asset digests differ from candidate')
    require(record['evidence']==evidence, 'Approved evidence differs from artifact')
    require(len(set(evidence.values()))==len(evidence), 'Review topics require distinct approval records')
    return record


def verify_publication_lock(path, expected, evidence):
    """Require checked-in, explicitly reviewed release approval for the exact bytes.

    The archive-provided evidence file is untrusted: this independent lock must
    live in the checked-out GitHub source, not inside an Actions artifact.
    References are mechanically checked here; their legal and gameplay merits
    must be reviewed by the maintainer before changing the lock to APPROVED.
    """
    require(path is not None, 'Publication requires a checked-in approval lock')
    raw=regular_file(path)
    require(len(raw)<16384, 'Oversized approval lock')
    return validate_publication_lock(unique_json(raw),expected,evidence)


def verify_decision(z, expected, reviews, provenance):
    # Require an explicit decision, including for a future actual client pass.
    name = 'AUDIT/FINALIZATION-EVIDENCE.json'
    require(name in z.namelist(), 'Missing finalization receipt')
    receipt = unique_json(z.read(name))
    require(receipt.get('stage_zip_sha256') == finalizer.SOURCE_SHA and
            receipt.get('final_models_zip_sha256') == expected['models'] and
            receipt.get('release_readiness') == 'FINAL_METADATA_REVIEW_REQUIRED',
            'Wrong finalization receipt inputs')
    decision = {k:v for k,v in receipt.items() if k not in
                ('stage_zip_sha256','final_models_zip_sha256','release_readiness','review_warning')}
    finalizer.approved_receipt(finalizer.pretty(decision))
    state = decision['bedrock_client']
    require(reviews == decision['review_evidence'] and state == provenance.get('bedrock_client'),
            'Bedrock decision or review evidence differs from the receipt')
    if state == finalizer.DEFERRED:
        require(expected['java'] == finalizer.JAVA_SHA and expected['map'] == finalizer.MAP_SHA
                and expected['models'] == finalizer.FINAL_MODELS_SHA
                and provenance.get('slimefun_mcpack_sha256') == finalizer.BEDROCK_SHA,
                'Bedrock deferral cannot be used on another pack')
        # All 26 original non-metadata members, including every mapping, both
        # historical records and the complete mcpack, must match the owner input.
        names = set(z.namelist())
        require((finalizer.MODIFIED | finalizer.ADDED) <= names, 'Incomplete final pack')
        kept = sorted(names - finalizer.MODIFIED - finalizer.ADDED)
        checks = ''.join(digest(z.read(n)) + '  ' + n + '\n' for n in kept)
        require(len(kept) == 26 and digest(checks.encode()) == finalizer.PRESERVED_SHA,
                'Bedrock deferral does not cover changed pack members')
        require(z.read('README.txt') == finalizer.release_readme(state)
                and finalizer.LIMITATION in provenance.get('notes', []),
                'Missing Bedrock visual limitation')
    require(digest(z.read('LICENSE.txt')) == finalizer.GPL_SHA, 'Missing reviewed GPL license')
    checks = ''.join(digest(z.read(n)) + '  ' + n + '\n' for n in sorted(z.namelist())
                     if n != 'SHA256SUMS.txt')
    require(z.read('SHA256SUMS.txt') == checks.encode(), 'Final Geyser self-checksums differ')
    return state


def verify(path,expected,require_approvals=False,approval_lock=None):
    require(set(expected)=={'java','models','geyser','map'},'Missing exact input fingerprints')
    for digest_value in expected.values():
        require(isinstance(digest_value,str) and re.fullmatch('[a-f0-9]{64}',digest_value),
                'Invalid expected SHA-256')
    raws={key:regular_file(path/name) for key,name in NAMES.items()}
    for key in NAMES:require(digest(raws[key])==expected[key],'Wrong input archive '+key)
    yaml,parsed=matching_java(raws['java'],raws['models'])
    require(digest(yaml)==expected['map'],'Mismatch with reviewed core YAML')
    gey=matching_geyser(raws['geyser'],raws['java'],yaml,raws['models'],len(parsed))
    if (path/ALIAS).exists():
        require(regular_file(path/ALIAS)==raws['java'],'Legacy alias must exactly match Java v2 bytes')
    reviews=None
    if require_approvals:
        reviews=approve_evidence(path/'review-evidence.json')
        verify_publication_lock(approval_lock,expected,reviews)
        with safe_zip(raws['geyser']) as z:
            provenance=unique_json(z.read('AUDIT/provenance.json'))
            require(provenance.get('status')=='VERIFIED_FOR_PUBLICATION' and
                    provenance.get('distribution_rights')=='CLEARED' and
                    all(provenance.get(topic)=='VERIFIED'
                        for topic in ('java_client','geyser_runtime')),
                    'Staging-only Geyser is not approved for public distribution')
            armor_audit='AUDIT/ARMOR-ICON-VERIFICATION.json'
            require(armor_audit in z.namelist(), 'Missing current armor acceptance audit')
            acceptance=unique_json(z.read(armor_audit))
            require(acceptance.get('publication_allowed') is True and
                    all(acceptance.get(field)==provenance.get(field)
                        for field in ('status','distribution_rights','java_client','geyser_runtime','bedrock_client')),
                    'Current armor audit is not approved consistently with provenance')
            require(acceptance.get('mcpack_sha256')==gey['mcpack_sha256'] and
                    acceptance.get('model_map_sha256')==expected['map'],
                    'Current armor acceptance refers to another pack or model map')
            gey['bedrock_client'] = verify_decision(z, expected, reviews, provenance)
        require(not any('TEST' in name or 'STAGING' in name for name in NAMES.values()),
                'Unexpected test asset name')
    return {'schema':1,'release':'4.1.84','status':'APPROVAL_CHECKED' if reviews else 'STATIC_ONLY',
            'sha256':{key:digest(raws[key]) for key in NAMES},'item_models_yml_sha256':digest(yaml),
            'model_assignments':len(parsed),'geyser':gey,'review_evidence':reviews}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',required=True,type=Path)
    for name in ('java','models','geyser','map'):
        parser.add_argument('--'+name+'-sha256',required=True)
    parser.add_argument('--require-approvals',action='store_true')
    parser.add_argument('--approval-lock',type=Path,help='Trusted checked-in v84 approval file')
    parser.add_argument('--json',type=Path)
    args=parser.parse_args()
    result=verify(args.directory,{key:getattr(args,key+'_sha256') for key in ('java','models','geyser','map')},
                  args.require_approvals,args.approval_lock)
    serialized=json.dumps(result,sort_keys=True,indent=2)+'\n'
    if args.json:args.json.write_text(serialized,encoding='utf-8')
    print(serialized,end='')

if __name__=='__main__':main()
