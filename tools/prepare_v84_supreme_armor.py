#!/usr/bin/env python3
"""Deterministically prepare a staging-only successor with canonical armor icons.

Inputs are immutable pinned candidates. No network, publication, item migration
or approval mutation is performed. The new archive still requires real review.
"""
from __future__ import annotations

import argparse
import copy
import io
import json
import math
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

if __package__:
    from . import verify_v84_supreme_armor as armor
    from . import verify_v84_source_set as official
else:
    import verify_v84_supreme_armor as armor
    import verify_v84_source_set as official

require, digest = armor.require, armor.digest
INPUTS = {
    'java': 'c0f4d9dc0c5044f655bfc12757246b6185ee06eea74248ed1b5db3997452cd21',
    'models': 'fbae515996690d991e703ba0d52a31b2d642d7b653fe7b59fbec6c523b95dbe4',
    'geyser': '0519776e4a5fbdfc2c1562ed47ecb52b48ca3b906c77f99821e68dd2c96379a9',
}
MAP_SHA = 'b7f8a5c3fc7ff2d1f377c84c4d7792301fbc0dde313dc28da0a93abcdf01972c'
OLD_MCPACK = 'Geyser-Spigot/packs/SlimefunBedrockRP_1.0.10.mcpack'
NEW_MCPACK = 'Geyser-Spigot/packs/SlimefunBedrockRP_1.0.11.mcpack'
OLD_MCPACK_SHA = '8ba8ab1025f2257dd238115e7136e6adba8364bce6a9c54ee5f4b60fa65d86cb'
AUDIT = 'AUDIT/ARMOR-ICON-VERIFICATION.json'
GEYSER_NAME = 'SlimefunLegacyRP_Geyser.zip'
PROVENANCE = 'AUDIT/provenance.json'
REGISTRATION_PATH = Path(__file__).resolve().parents[1] / 'review/v84-armor-registration-audit.json'


def pretty(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')


def new_entry(name):
    info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    info.compress_type = ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    return info


def repack(entries, files, renames=None):
    renames = renames or {}
    output = io.BytesIO()
    written = set()
    with ZipFile(output, 'w') as z:
        for entry in entries:
            name = renames.get(entry.filename, entry.filename)
            info = copy.copy(entry)
            info.filename = name
            info.orig_filename = name
            z.writestr(info, files[name])
            written.add(name)
        for name in sorted(set(files) - written):
            z.writestr(new_entry(name), files[name])
    return output.getvalue()


def mapping_rows(records):
    items = {}
    for row in records:
        item_id = row['slimefun_id']
        metal, slot = row['carrier'].removeprefix('minecraft:').split('_', 1)
        display = item_id.replace('_', ' ').title()
        if item_id.startswith('SUPREME_'):
            tier = item_id.lower().replace('supreme_', '', 1).replace(slot, '').strip('_')
            display = tier.title() + ' ' + slot.title()
        definition = {
            'type': 'legacy', 'custom_model_data': row['custom_model_data'],
            'bedrock_identifier': row['bedrock_identifier'],
            'display_name': display,
            'bedrock_options': {
                'icon': row['icon'],
                'protection_value': armor.PROTECTION[metal][slot],
                'tags': ['minecraft:is_armor', 'minecraft:trimmable_armors'],
            },
        }
        items.setdefault(row['carrier'], []).append(definition)
    return {'format_version': 2, 'items': items}


def registered_selection(before, after, records):
    raw = official.regular_file(REGISTRATION_PATH)
    require(digest(raw) == armor.REGISTRATION_ROSTER_SHA256, 'Registration evidence changed')
    census = official.unique_json(raw)
    require(len(census['rows']) == 282, 'Unexpected registration roster')
    registered = {(row['id'], row['carrier'], row['assigned_cmd']) for row in census['rows']}
    registered.add(('RANDOM_HELMET', 'minecraft:diamond_helmet', 2201401))
    require(all((row['slimefun_id'], row['carrier'], row['custom_model_data']) in registered
                for row in records), 'Armor target is not a confirmed registration')
    targets = {(row['carrier'], row['custom_model_data']): row for row in records}
    observed_controls = numeric_controls = no_cmd_controls = intended_changes = 0
    assigned_controls = 0
    conflicts = []

    def selected(rows, carrier, number):
        result = armor.select_legacy(rows, carrier, number)
        return result['bedrock_identifier'] if result else None

    def check(carrier, number, label):
        nonlocal intended_changes
        target = targets.get((carrier, number))
        if target:
            require(selected(after, carrier, number) == target['bedrock_identifier'],
                    'Registered target selects wrong art: ' + label)
            intended_changes += 1
        else:
            require(selected(before, carrier, number) == selected(after, carrier, number),
                    'Registered non-target selection changed: ' + label)

    for entry in census['rows']:
        carrier, item_id = entry['carrier'], entry['id']
        for observation in entry['observations']:
            raw_number = observation['model_before']
            number = None if raw_number == '-' else float(raw_number)
            require(number is None or math.isfinite(number), 'Invalid observed CMD')
            check(carrier, number, item_id + ' stored on ' + observation['target'])
            observed_controls += 1
            numeric_controls += number is not None
            no_cmd_controls += number is None
        assigned = entry['assigned_cmd']
        if assigned is None:
            continue
        if any(observation['detached_sync'] == 'CONFLICT' for observation in entry['observations']):
            conflicts.append({'slimefun_id': item_id, 'carrier': carrier, 'proposed_cmd': assigned,
                              'actual_model_before': sorted({o['model_before'] for o in entry['observations']}),
                              'before_if_conflict_were_written': selected(before, carrier, assigned),
                              'after_if_conflict_were_written': selected(after, carrier, assigned),
                              'status': 'NOT_AN_ACCEPTED_STORED_ASSIGNMENT_NO_VARIANT_REPAIR'})
            continue
        check(carrier, assigned, item_id + ' assigned model')
        assigned_controls += 1
    # Advisory Bump is outside the maintained native roster; exact source and
    # the unchanged core map establish this independently reviewed target.
    check('minecraft:diamond_helmet', 2201401, 'RANDOM_HELMET advisory source control')
    require(len(conflicts) == 1 and conflicts[0]['slimefun_id'] == 'IE_MOB_DATA_CARD',
            'Unreviewed registry conflict roster')
    return {'registration_roster_sha256': digest(raw), 'registered_rows': 282,
            'native_rows': 277, 'source_only_rows': 5, 'advisory_source_rows': 1,
            'stored_observation_controls': observed_controls, 'stored_numeric_controls': numeric_controls,
            'stored_no_cmd_controls': no_cmd_controls,
            'nonconflicting_assigned_model_controls': assigned_controls,
            'intended_target_selections_checked': intended_changes,
            'advisory_source_control': 'RANDOM_HELMET/minecraft:diamond_helmet/2201401',
            'advisory_source': {
                'repository': 'SlimefunGuguProject/Bump',
                'commit': '8952c73f2b81df82621b9bd7d609b89cf025c5be',
                'path': 'src/main/java/io/github/slimefunguguproject/bump/implementation/BumpItems.java',
                'url': 'https://github.com/SlimefunGuguProject/Bump/blob/8952c73f2b81df82621b9bd7d609b89cf025c5be/src/main/java/io/github/slimefunguguproject/bump/implementation/BumpItems.java',
                'scope': 'Actual diamond helmet template from pinned advisory source; not native maintained-addon acceptance',
            },
            'conflicting_detached_assignment_diagnostics': conflicts,
            'scope': 'Known native registry, five maintained source-backed rows and one advisory Bump source; not a full 45-addon runtime census'}


def readme():
    return '''SLIMEFUN LEGACY v4.1.84 — ARMOR ICON REVIEW — NOT A RELEASE

This staging successor adds 127 explicit armor inventory/guide mappings:
36 Supreme pieces plus 91 confirmed core/addon registrations with canonical
Java artwork. This includes complete ExtraGear metal armor sets, core armor,
jetpacks/jetboots, Chef's Hat and four SlimeTinker armor guide dummies.
Canonical item IDs and custom model data numbers are unchanged. The 2,607
previous definitions and every previous icon remain unchanged. The current
total is 2,734 definitions, not complete addon coverage. One of the additions
is the source-backed advisory Bump Random Helmet; it is not in the maintained
native addon census and is recorded separately in the audit.

123 icons copy their exact Java PNGs. The four highest-tier Supreme
items use a pixel-exact, static first frame from the Java rainbow animation.
The original 36-frame animation strips remain in the unchanged Java pack.
This repair does not establish animated inventory, worn armor or trim parity.
Leather dye interaction and tint-layer parity still need client review; this
repair preserves the original artwork without a speculative whole-icon tint.
Real Geyser and Bedrock client acceptance and distribution review are pending.

TEST ON A DISPOSABLE GEYSER SERVER ONLY
1. Stop the test server and back up its entire Geyser-Spigot folder.
2. Move all older SlimefunBedrockRP*.mcpack copies outside the ACTIVE packs
   folder. This successor uses the existing UUIDs with version 1.0.11; do not
   load two versions with the same UUID simultaneously.
3. Keep ONE coherent Slimefun mapping generation. After backing up, move
   obsolete Slimefun-only mapping copies outside the active custom_mappings
   folder. Older bundles may contain Albion_SFL_V2_Heads_Pilot.json,
   Albion_SFL_V2_Scaling_Pilot.json, albion_slimefun_legacy_skulls.json,
   migrated-custom-skulls.json or albion_valhallammo_mappings.json. Review
   their actual contents first: names alone do not establish ownership.
   Preserve and review shared Albion/Valhalla or other server-specific mappings
   separately; do not bulk-delete unrelated content. Do not leave older
   Slimefun pilot/skull definitions active alongside replacement definitions.
4. Merge BOTH Geyser-Spigot/custom_mappings/ and Geyser-Spigot/packs/ into the
   matching plugins/Geyser-Spigot/ folders without replacing unrelated packs
   or server-specific mappings. Do not copy audit files into plugins.
5. Restart Geyser completely and check for duplicate-identifier or mapping
   load warnings before connecting. Resolve duplicate Slimefun generations
   before judging the icons. Connect a real Bedrock client, reaccept the pack,
   and inspect all
   nine Supreme chestplate tiers and ExtraGear chestplates, plus the remaining
   armor, jetpacks and guide icons. Check both
   existing and newly created items, inventory/held/equipped views, IE2 cards,
   pets, machines and skulls. Record the exact server, Geyser and client builds.
6. On a regression, stop Geyser and restore the complete saved folder.

Installing this optional pack does not rewrite player inventories, databases,
stored machines or shop templates and does not require Resource-Pack Doctor.
Only this successor mcpack belongs in the active Slimefun pack position.

Geyser legacy custom_model_data is a minimum threshold, not exact equality.
The explicit armor and gear thresholds now select their intended rows. Existing
mapped numbers keep their existing definitions. Unknown higher model values
can still inherit the closest lower threshold, as in the existing format.

AUDIT/ARMOR-ICON-VERIFICATION.json records exact source/texture identities
and static checks. Earlier restoration records remain intact as historical
evidence for the previous generation. AUDIT/provenance.json describes this
generation and keeps every acceptance/rights status pending. Source credits
remain in AUDIT/SOURCE-CREDITS.json. This ZIP is not official or publishable.
'''.encode('utf-8')


def prepare(java_raw, models_raw, geyser_raw):
    for kind, raw in (('java', java_raw), ('models', models_raw), ('geyser', geyser_raw)):
        require(digest(raw) == INPUTS[kind], 'Unreviewed ' + kind + ' input')
    with official.safe_zip(models_raw) as models_zip:
        source_map = models_zip.read('item-models.yml')
    require(digest(source_map) == MAP_SHA, 'Unreviewed model YAML')
    models = official.parse_map(source_map)
    with official.safe_zip(java_raw) as java, official.safe_zip(geyser_raw) as outer:
        entries = list(outer.infolist())
        files = {entry.filename: outer.read(entry) for entry in entries}
        require(len(files) == 28 and OLD_MCPACK in files, 'Unexpected source layout')
        require(digest(files[OLD_MCPACK]) == OLD_MCPACK_SHA, 'Unexpected source mcpack')
        require(AUDIT not in files and armor.MAPPING not in files, 'Supreme repair already present')
        old_rows = armor.legacy_rows(outer)
        require(len(old_rows) == 2607, 'Unexpected source mapping count')
        original_checks = [digest(value) + '  ' + name for name, value in sorted(files.items())
                           if name != 'SHA256SUMS.txt']
        require(files['SHA256SUMS.txt'].decode('ascii').splitlines() == original_checks,
                'Source checksums differ')
        sourced = armor.sources(java, models)
        records = [row for row, _ in sourced]
        require(len(records) == 127, 'Unreviewed armor roster size')
        require(all(not any(item == row['carrier'] and entry['custom_model_data'] == row['custom_model_data']
                            for item, entry in old_rows) for row in records),
                'Source already maps a Supreme armor pair')
        with official.safe_zip(files[OLD_MCPACK]) as bedrock:
            nested_entries = list(bedrock.infolist())
            nested = {entry.filename: bedrock.read(entry) for entry in nested_entries}
        manifest = official.unique_json(nested['manifest.json'])
        original_manifest = copy.deepcopy(manifest)
        require(manifest['header']['version'] == [1, 0, 10]
                and all(module['version'] == [1, 0, 10] for module in manifest['modules']),
                'Source pack version differs')
        manifest['header']['version'] = [1, 0, 11]
        manifest['header']['description'] = 'Slimefun Legacy v84 - canonical armor inventory icon review'
        for module in manifest['modules']:
            module['version'] = [1, 0, 11]
        atlas = official.unique_json(nested['textures/item_texture.json'])
        require(len(atlas['texture_data']) == 3051, 'Unexpected source atlas size')
        for row, png in sourced:
            require(row['icon'] not in atlas['texture_data'] and row['texture'] not in nested,
                    'Supreme icon would overwrite existing art')
            atlas['texture_data'][row['icon']] = {'textures': row['texture'].removesuffix('.png')}
            nested[row['texture']] = png
        nested['manifest.json'] = pretty(manifest)
        nested['textures/item_texture.json'] = pretty(atlas)
        new_mcpack = repack(nested_entries, nested)
        del files[OLD_MCPACK]
        files[NEW_MCPACK] = new_mcpack
        new_definitions = mapping_rows(records)
        files[armor.MAPPING] = pretty(new_definitions)
        added_rows = [(carrier, row) for carrier, rows in new_definitions['items'].items() for row in rows]
        combined = old_rows + added_rows
        mapped_numbers = {row['custom_model_data'] for _, row in combined}
        mapped_ids = sum(number in mapped_numbers for number in models.values())
        provenance = official.unique_json(files[PROVENANCE])
        require(provenance['status'] == 'STAGING_NOT_APPROVED_FOR_PUBLICATION'
                and provenance['distribution_rights'] == 'NOT_CLEARED'
                and all(provenance[topic] == 'NOT_VERIFIED'
                        for topic in ('java_client', 'geyser_runtime', 'bedrock_client')),
                'Unexpected source approval status')
        provenance.update(slimefun_mcpack_sha256=digest(new_mcpack), legacy_pack_version=[1, 0, 11],
                          mcpack_unchanged=False,
                          counts={'assigned_slimefun_ids': 2596,
                                  'assigned_slimefun_ids_with_mapped_number': mapped_ids,
                                  'total_slimefun_mappings': len(combined),
                                  'atlas_entries': len(atlas['texture_data'])})
        provenance['notes'].extend([
            '127 armor inventory/guide routes added, including 36 Supreme; all 2607 original mapping rows and prior icon bytes preserved',
            str(mapped_ids) + ' means assigned IDs whose numeric CMD appears in at least one mapping; not exact carrier or full client coverage',
            'Top-tier inventory icons use static Java frame zero; animation, dye, worn armor and trims require separate client review',
            'Exact successor derivation: ' + AUDIT,
        ])
        files[PROVENANCE] = pretty(provenance)
        changed_carriers = set(new_definitions['items'])
        require(all(armor.select_legacy(old_rows, carrier, row['custom_model_data'])
                    == armor.select_legacy(combined, carrier, row['custom_model_data'])
                    for carrier, row in old_rows if carrier in changed_carriers),
                'An existing mapping selects a different definition')
        require([(carrier, row) for carrier, row in combined if carrier not in changed_carriers]
                == [(carrier, row) for carrier, row in old_rows if carrier not in changed_carriers],
                'Mappings on another carrier changed')
        registration_checks = registered_selection(old_rows, combined, records)
        counts = {'supreme_armor_routes': 36, 'additional_armor_routes': 91,
                  'added_armor_routes': 127, 'original_mapping_rows_preserved': 2607,
                  'total_mapping_rows': len(combined), 'atlas_entries': len(atlas['texture_data']),
                  'assigned_ids': 2596, 'assigned_ids_with_any_mapped_number': mapped_ids}
        audit = {'schema': 1, 'status': 'STATIC_REVIEW_ONLY_NOT_APPROVED_FOR_PUBLICATION',
                 'publication_allowed': False, 'java_client': 'NOT_VERIFIED',
                 'geyser_runtime': 'NOT_VERIFIED', 'bedrock_client': 'NOT_VERIFIED',
                 'distribution_rights': 'NOT_CLEARED', 'input_sha256': INPUTS,
                 'model_map_sha256': MAP_SHA, 'source_mcpack_sha256': OLD_MCPACK_SHA,
                 'mcpack': NEW_MCPACK, 'mcpack_sha256': digest(new_mcpack),
                 'source_version': [1, 0, 10], 'version': [1, 0, 11],
                 'header_uuid': original_manifest['header']['uuid'],
                 'module_uuids': [module['uuid'] for module in original_manifest['modules']],
                 'counts': counts, 'icons': records, 'registered_selection_checks': registration_checks,
                 'dye_policy': 'INTENTIONALLY_UNSET_NO_VERIFIED_LAYERED_DYED_ICON',
                 'dye_policy_reason': 'A whole-icon tint would also tint Java untinted overlay art; dye interaction and tint-layer parity are unverified',
                 'selection_semantics': 'Legacy CMD is a minimum threshold; no exact-equality or unverified predicates added',
                 'unchanged_selection_at_all_original_mapping_numbers': True,
                 'original_mapping_numbers_checked_on_changed_carriers': sum(
                     carrier in changed_carriers for carrier, _ in old_rows),
                 'limits': ['No real client acceptance', 'No dye, worn armor or trim rendering assertion',
                            'Four highest-tier icons are static frame zero; Java animation sources unchanged',
                            'Unknown model numbers retain legacy range matching semantics']}
        files[AUDIT] = pretty(audit)
        files['README.txt'] = readme()
        files['SHA256SUMS.txt'] = ('\n'.join(digest(value) + '  ' + name for name, value in sorted(files.items())
                                            if name != 'SHA256SUMS.txt') + '\n').encode('ascii')
        result = repack(entries, files, {OLD_MCPACK: NEW_MCPACK})
        with official.safe_zip(result) as new_outer, official.safe_zip(new_mcpack) as new_bedrock:
            checked = armor.verify(java, models, new_outer, new_bedrock)
            mapped = {row['custom_model_data'] for _, row in armor.legacy_rows(new_outer)}
            require(sum(number in mapped for number in models.values()) == mapped_ids, 'Mapped-number census differs')
            require(len(checked) == 127, 'Armor output census differs')
    report = {'status': 'STAGING_NOT_APPROVED_FOR_PUBLICATION', 'publication_allowed': False,
              'inputs_sha256': INPUTS, 'geyser_sha256': digest(result), 'geyser_size': len(result),
              'mcpack_path': NEW_MCPACK, 'mcpack_sha256': digest(new_mcpack),
              'mcpack_size': len(new_mcpack), 'outer_members': len(files), 'counts': counts,
              'armor_audit_sha256': digest(files[AUDIT]), 'registration_checks': registration_checks}
    return result, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--java', type=Path, required=True)
    parser.add_argument('--models', type=Path, required=True)
    parser.add_argument('--geyser', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True,
                        help='New directory; existing paths are never overwritten')
    args = parser.parse_args()
    require(not args.output.exists() and not args.output.is_symlink(), 'Output already exists')
    raw, report = prepare(*(official.regular_file(path) for path in (args.java, args.models, args.geyser)))
    require(args.output.parent.is_dir() and not args.output.parent.is_symlink(), 'Invalid output parent')
    with tempfile.TemporaryDirectory(prefix='.supreme-armor-', dir=args.output.parent) as temporary:
        staged = Path(temporary) / 'output'
        staged.mkdir()
        (staged / GEYSER_NAME).write_bytes(raw)
        (staged / 'supreme-armor-static-report.json').write_bytes(pretty(report))
        require(not args.output.exists(), 'Output appeared during preparation')
        staged.rename(args.output)
    print(pretty(report).decode(), end='')


if __name__ == '__main__':
    main()
