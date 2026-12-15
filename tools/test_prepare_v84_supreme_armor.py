"""Pinned artifact controls for Supreme armor; no live acceptance is fabricated."""
from __future__ import annotations

import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from zipfile import ZipFile

if __package__:
    from . import prepare_v84_supreme_armor as p, verify_v84_supreme_armor as a
else:
    import prepare_v84_supreme_armor as p
    import verify_v84_supreme_armor as a

FIXTURE_DIR = Path(os.environ.get('SFL_V84_SUPREME_SOURCE_DIR',
                                Path(__file__).resolve().parents[1] / 'fixtures'))
FILES = {'java': FIXTURE_DIR / 'SlimefunLegacyRPv2.zip',
         'models': FIXTURE_DIR / 'SlimefunRP-item-models-yml.zip',
         'geyser': FIXTURE_DIR / 'SlimefunLegacyRP_Geyser.zip'}
AVAILABLE = all(path.is_file() for path in FILES.values())
EXPECTED_IDS = '''
SUPREME_TITANIUM_HELMET SUPREME_AURUM_HELMET SUPREME_ADAMANTIUM_HELMET
SUPREME_HELMET_THORNIUM SUPREME_HELMET_MAGIC SUPREME_HELMET_RARE
SUPREME_HELMET_EPIC SUPREME_HELMET_LEGENDARY SUPREME_HELMET_SUPREME
SUPREME_TITANIUM_CHESTPLATE SUPREME_AURUM_CHESTPLATE SUPREME_ADAMANTIUM_CHESTPLATE
SUPREME_CHESTPLATE_THORNIUM SUPREME_CHESTPLATE_MAGIC SUPREME_CHESTPLATE_RARE
SUPREME_CHESTPLATE_EPIC SUPREME_CHESTPLATE_LEGENDARY SUPREME_CHESTPLATE_SUPREME
SUPREME_TITANIUM_LEGGINGS SUPREME_AURUM_LEGGINGS SUPREME_ADAMANTIUM_LEGGINGS
SUPREME_LEGGINGS_THORNIUM SUPREME_LEGGINGS_MAGIC SUPREME_LEGGINGS_RARE
SUPREME_LEGGINGS_EPIC SUPREME_LEGGINGS_LEGENDARY SUPREME_LEGGINGS_SUPREME
SUPREME_TITANIUM_BOOTS SUPREME_AURUM_BOOTS SUPREME_ADAMANTIUM_BOOTS
SUPREME_BOOTS_THORNIUM SUPREME_BOOTS_MAGIC SUPREME_BOOTS_RARE
SUPREME_BOOTS_EPIC SUPREME_BOOTS_LEGENDARY SUPREME_BOOTS_SUPREME
'''.split()
FRAME_ZERO_SHA = {
    'SUPREME_HELMET_SUPREME': '4a9767ac43ac722cb21f54fbd3a146c17c46d88b3e13b21984d9729f34d5f98f',
    'SUPREME_CHESTPLATE_SUPREME': 'a570ab0b6f6a889f39f31dbe9a31d03c1696b93a5d27fb4a012cf8be67933e06',
    'SUPREME_LEGGINGS_SUPREME': '5dd50fa8278b066088002039912aec5c81c4b1009ea5aac1abe4cfe6a71b31b0',
    'SUPREME_BOOTS_SUPREME': 'ae8a38f14bae3b094b42fe145ff53389cec0147ab46a713a1f200756f3b79c7f',
}


def changed(raw, replacements):
    output = io.BytesIO()
    with ZipFile(io.BytesIO(raw)) as old, ZipFile(output, 'w') as new:
        for entry in old.infolist():
            new.writestr(entry, replacements.get(entry.filename, old.read(entry)))
    return output.getvalue()


@unittest.skipUnless(AVAILABLE, 'Exact three original v84 fixture ZIPs required')
class SupremeArmor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = {key: path.read_bytes() for key, path in FILES.items()}
        cls.output, cls.report = p.prepare(cls.inputs['java'], cls.inputs['models'], cls.inputs['geyser'])
        with ZipFile(io.BytesIO(cls.inputs['models'])) as z:
            cls.models = p.official.parse_map(z.read('item-models.yml'))
        with ZipFile(io.BytesIO(cls.output)) as z:
            cls.nested = z.read(p.NEW_MCPACK)
            cls.audit = json.loads(z.read(p.AUDIT))
            cls.additions = json.loads(z.read(a.MAPPING))
            cls.rows = a.legacy_rows(z)
        with ZipFile(io.BytesIO(cls.inputs['java'])) as java:
            cls.expected_sources = a.sources(java, cls.models)
        with ZipFile(io.BytesIO(cls.nested)) as b:
            cls.atlas = json.loads(b.read('textures/item_texture.json'))['texture_data']

    def verify(self, outer=None, nested=None, java=None, models=None):
        with ZipFile(io.BytesIO(java or self.inputs['java'])) as j, \
                ZipFile(io.BytesIO(outer or self.output)) as o, \
                ZipFile(io.BytesIO(nested or self.nested)) as b:
            return a.verify(j, self.models if models is None else models, o, b)

    def test_all_127_exact_ids_numbers_carriers_and_art(self):
        checked = self.verify()
        self.assertEqual(len(checked), 127)
        self.assertEqual([row['slimefun_id'] for row in checked[:36]], EXPECTED_IDS)
        self.assertEqual([row['custom_model_data'] for row in checked[:36]], list(range(2201937, 2201973)))
        registry = json.loads(p.REGISTRATION_PATH.read_text())['rows']
        registered = {(row['id'], row['carrier'], row['assigned_cmd']) for row in registry}
        registered.add(('RANDOM_HELMET', 'minecraft:diamond_helmet', 2201401))
        for row in checked:
            self.assertIn((row['slimefun_id'], row['carrier'], row['custom_model_data']), registered)
        for index, row in enumerate(checked[:36]):
            slot = ('helmet', 'chestplate', 'leggings', 'boots')[index // 9]
            metal = 'diamond' if index % 9 < 3 else 'netherite'
            self.assertEqual(row['carrier'], 'minecraft:' + metal + '_' + slot)
            self.assertEqual(row['icon_sha256'], self.audit['icons'][index]['icon_sha256'])

    def test_original_chestplate_card_fallback_is_reproduced(self):
        with ZipFile(io.BytesIO(self.inputs['geyser'])) as old, ZipFile(io.BytesIO(self.output)) as new:
            before, after = a.legacy_rows(old), a.legacy_rows(new)
        for row in a.roster()[9:18]:
            with self.subTest(item=row['slimefun_id']):
                selected = a.select_legacy(before, row['carrier'], row['custom_model_data'])
                self.assertEqual(selected['custom_model_data'], 2200672)
                self.assertEqual(selected['display_name'], 'Witch Data Card')
                self.assertEqual(a.select_legacy(after, row['carrier'], row['custom_model_data'])
                                 ['bedrock_identifier'], row['bedrock_identifier'])

    def test_eight_other_reported_chestplates_select_villager_before_repair(self):
        with ZipFile(io.BytesIO(self.inputs['geyser'])) as old:
            before = a.legacy_rows(old)
        for number in (2201202, 2201206, 2201214, 2201218, 2201222, 2201226, 2201230, 2201234):
            old = a.select_legacy(before, 'minecraft:iron_chestplate', number)
            new = a.select_legacy(self.rows, 'minecraft:iron_chestplate', number)
            self.assertEqual(old['display_name'], 'Villager Data Card')
            self.assertEqual(old['custom_model_data'], 2200671)
            self.assertEqual(new['custom_model_data'], number)

    def test_existing_rows_and_every_existing_changed_carrier_selection_are_preserved(self):
        with ZipFile(io.BytesIO(self.inputs['geyser'])) as old, ZipFile(io.BytesIO(self.output)) as new:
            before, after = a.legacy_rows(old), a.legacy_rows(new)
            for name in old.namelist():
                if '/custom_mappings/' in name:
                    self.assertEqual(new.read(name), old.read(name), name)
        carriers = {row['carrier'] for row in a.roster()}
        checked = 0
        for carrier, row in before:
            if carrier in carriers:
                self.assertEqual(a.select_legacy(before, carrier, row['custom_model_data']),
                                 a.select_legacy(after, carrier, row['custom_model_data']))
                checked += 1
        self.assertEqual(checked, 348)
        self.assertEqual([(c, row) for c, row in before if c not in carriers],
                         [(c, row) for c, row in after if c not in carriers])

    def test_source_backed_helmet_targets_prevent_new_fallback_regressions(self):
        # Actual registration sources, not cross-carrier Java reset aliases:
        # Gastronomicon6e10ac80 GastroStacks.java: GN_CHEFS_HAT=LEATHER_HELMET.
        # Bump8952c73f BumpItems.java: RANDOM_HELMET=DIAMOND_HELMET.
        # The unchanged core item-model map assigns 2203016 and 2201401.
        self.assertEqual(self.models['GN_CHEFS_HAT'], 2203016)
        self.assertEqual(self.models['RANDOM_HELMET'], 2201401)
        with ZipFile(io.BytesIO(self.inputs['geyser'])) as old, ZipFile(io.BytesIO(self.output)) as new:
            before, after = a.legacy_rows(old), a.legacy_rows(new)
        for carrier, cmd in (('minecraft:leather_helmet', 2203016), ('minecraft:diamond_helmet', 2201401)):
            self.assertNotEqual(a.select_legacy(before, carrier, cmd), a.select_legacy(after, carrier, cmd))
            self.assertEqual(a.select_legacy(after, carrier, cmd)['custom_model_data'], cmd)

    def test_all_known_stored_and_assigned_observations_are_distinguished(self):
        report = self.audit['registered_selection_checks']
        self.assertEqual(report['registered_rows'], 282)
        self.assertEqual(report['stored_observation_controls'], 554)
        self.assertEqual(report['stored_numeric_controls'], 226)
        self.assertEqual(report['stored_no_cmd_controls'], 328)
        self.assertEqual(report['nonconflicting_assigned_model_controls'], 247)
        conflict, = report['conflicting_detached_assignment_diagnostics']
        self.assertEqual(conflict['slimefun_id'], 'IE_MOB_DATA_CARD')
        self.assertEqual(conflict['actual_model_before'], ['-'])
        self.assertEqual(conflict['proposed_cmd'], 2303000)
        self.assertNotEqual(conflict['before_if_conflict_were_written'], conflict['after_if_conflict_were_written'])
        self.assertEqual(a.select_legacy(self.rows, 'minecraft:leather_chestplate', None), None)

    def test_a_conflicting_generic_card_cannot_hide_an_actual_stored_regression(self):
        receipt = json.loads(p.REGISTRATION_PATH.read_text())
        generic = next(row for row in receipt['rows'] if row['id'] == 'IE_MOB_DATA_CARD')
        generic['observations'][0]['model_before'] = '2303000.0'
        raw = p.pretty(receipt)
        with ZipFile(io.BytesIO(self.inputs['geyser'])) as old:
            before = a.legacy_rows(old)
        with tempfile.TemporaryDirectory() as temporary:
            file = Path(temporary) / 'test-only-roster.json'
            file.write_bytes(raw)
            with patch.object(p, 'REGISTRATION_PATH', file), \
                    patch.object(a, 'REGISTRATION_ROSTER_SHA256', a.digest(raw)), \
                    self.assertRaisesRegex(ValueError, 'Registered non-target selection changed'):
                p.registered_selection(before, self.rows, a.roster())

    def test_cross_carrier_java_alias_cannot_be_claimed_as_registration(self):
        targets = copy.deepcopy(a.roster())
        target = next(row for row in targets if row['slimefun_id'] == 'COPPER_CHESTPLATE')
        target['carrier'] = 'minecraft:iron_chestplate'
        with self.assertRaisesRegex(ValueError, 'not a confirmed registration'):
            p.registered_selection([], [], targets)

    def test_original_art_bytes_preserved_and_only_127_icons_added(self):
        with ZipFile(io.BytesIO(self.inputs['geyser'])) as old:
            original = old.read(p.OLD_MCPACK)
        with ZipFile(io.BytesIO(original)) as old, ZipFile(io.BytesIO(self.nested)) as new:
            extras = set(new.namelist()) - set(old.namelist())
            self.assertEqual(extras, {row['texture'] for row in a.roster()})
            for name in old.namelist():
                if name not in ('manifest.json', 'textures/item_texture.json'):
                    self.assertEqual(new.read(name), old.read(name), name)
            old_atlas = json.loads(old.read('textures/item_texture.json'))['texture_data']
            new_atlas = json.loads(new.read('textures/item_texture.json'))['texture_data']
            self.assertTrue(all(new_atlas[key] == value for key, value in old_atlas.items()))
            self.assertEqual(len(new_atlas), 3178)

    def test_source_frame_policy_and_reviewed_frame_hashes(self):
        with ZipFile(io.BytesIO(self.inputs['java'])) as java, ZipFile(io.BytesIO(self.nested)) as b:
            for row in self.audit['icons']:
                png = b.read(row['texture'])
                if row['slimefun_id'] in FRAME_ZERO_SHA:
                    self.assertEqual(a.digest(png), FRAME_ZERO_SHA[row['slimefun_id']])
                    self.assertEqual(row['source_frame'], 0)
                    self.assertEqual(row['icon_policy'], 'FIRST_JAVA_FRAME_STATIC')
                    self.assertNotEqual(png, java.read(row['source_texture']))
                else:
                    self.assertEqual(png, java.read(row['source_texture']))
                    self.assertEqual(row['icon_policy'], 'BYTE_IDENTICAL')
                self.assertEqual(a.png_chunks(png)[0][1][:8], b'\x00\x00\x00\x10' * 2)

    def test_all_127_missing_routes_are_refused(self):
        with ZipFile(io.BytesIO(self.nested)) as b:
            for expected in a.roster():
                rows = [(c, row) for c, row in self.rows if (c, row['custom_model_data'])
                        != (expected['carrier'], expected['custom_model_data'])]
                with self.subTest(item=expected['slimefun_id']), self.assertRaisesRegex(ValueError, 'Missing/duplicate'):
                    a.verify_bindings(self.expected_sources, rows, self.atlas, b)

    def test_all_127_card_art_substitutions_are_refused(self):
        with ZipFile(io.BytesIO(self.nested)) as b:
            wrong = b.read('textures/items/sfl_legacy/netherite_chestplate_2200671.png')
            for expected in a.roster():
                replaced = SimpleNamespace(read=lambda name: wrong if name == expected['texture'] else b.read(name))
                with self.subTest(item=expected['slimefun_id']), self.assertRaisesRegex(ValueError, 'Wrong Supreme icon'):
                    a.verify_bindings(self.expected_sources, self.rows, self.atlas, replaced)

    def test_actual_carrier_protection_and_unreviewed_dye_changes_are_guarded(self):
        with ZipFile(io.BytesIO(self.nested)) as b:
            for carrier, cmd, protection in (('minecraft:iron_chestplate', 2201202, 6),
                                             ('minecraft:leather_chestplate', 2201210, 3),
                                             ('minecraft:golden_boots', 2200554, 1)):
                exact = next(row for c, row in self.rows if c == carrier and row['custom_model_data'] == cmd)
                self.assertEqual(exact['bedrock_options']['protection_value'], protection)
                for field, value, error in (('protection_value', 8, 'carrier armor protection'),
                                            ('dyeable', {'default_color': '#a06540'}, 'whole-icon dye')):
                    rows = copy.deepcopy(self.rows)
                    target = next(row for c, row in rows if c == carrier and row['custom_model_data'] == cmd)
                    target['bedrock_options'][field] = value
                    with self.subTest(carrier=carrier, field=field), self.assertRaisesRegex(ValueError, error):
                        a.verify_bindings(self.expected_sources, rows, self.atlas, b)

    def test_wrong_carrier_atlas_or_identity_is_refused(self):
        expected = a.roster()[9]
        mapping = copy.deepcopy(self.additions)
        row = mapping['items'][expected['carrier']].pop(0)
        mapping['items'].setdefault('minecraft:iron_chestplate', []).append(row)
        with self.assertRaisesRegex(ValueError, 'Missing/duplicate'):
            self.verify(outer=changed(self.output, {a.MAPPING: p.pretty(mapping)}))
        with ZipFile(io.BytesIO(self.nested)) as z:
            atlas = json.loads(z.read('textures/item_texture.json'))
        atlas['texture_data'][expected['icon']] = {'textures': 'textures/items/sfl_legacy/netherite_chestplate_2200671'}
        with self.assertRaisesRegex(ValueError, 'Wrong Supreme atlas'):
            self.verify(nested=changed(self.nested, {'textures/item_texture.json': p.pretty(atlas)}))
        mapping = copy.deepcopy(self.additions)
        mapping['items'][expected['carrier']][0]['bedrock_identifier'] = 'sfl_legacy:wrong'
        with self.assertRaisesRegex(ValueError, 'identity/icon'):
            self.verify(outer=changed(self.output, {a.MAPPING: p.pretty(mapping)}))

    def test_java_route_and_yaml_drift_are_refused(self):
        expected = a.roster()[9]
        changed_models = dict(self.models, SUPREME_TITANIUM_CHESTPLATE=2200671)
        with self.assertRaisesRegex(ValueError, 'canonical CMD'):
            self.verify(models=changed_models)
        path = 'assets/minecraft/items/diamond_chestplate.json'
        with ZipFile(io.BytesIO(self.inputs['java'])) as z:
            raw = z.read(path).replace(expected['model'].encode(), b'minecraft:item/diamond_chestplate')
        with self.assertRaisesRegex(ValueError, 'Java route'):
            self.verify(java=changed(self.inputs['java'], {path: raw}))

    def test_one_successor_identity_and_self_checksums(self):
        with ZipFile(io.BytesIO(self.inputs['geyser'])) as z:
            with ZipFile(io.BytesIO(z.read(p.OLD_MCPACK))) as b:
                before = json.loads(b.read('manifest.json'))
        with ZipFile(io.BytesIO(self.output)) as z, ZipFile(io.BytesIO(self.nested)) as b:
            self.assertEqual([name for name in z.namelist() if name.endswith('.mcpack')], [p.NEW_MCPACK])
            after = json.loads(b.read('manifest.json'))
            self.assertEqual(after['header']['uuid'], before['header']['uuid'])
            self.assertEqual(after['header']['version'], [1, 0, 11])
            self.assertEqual([row['uuid'] for row in after['modules']], [row['uuid'] for row in before['modules']])
            self.assertTrue(all(row['version'] == [1, 0, 11] for row in after['modules']))
            self.assertEqual(z.read('SHA256SUMS.txt').decode().splitlines(),
                             [a.digest(z.read(name)) + '  ' + name for name in sorted(z.namelist())
                              if name != 'SHA256SUMS.txt'])

    def test_approval_stays_pending_and_no_finalization_evidence_is_added(self):
        self.assertFalse(self.report['publication_allowed'])
        self.assertFalse(self.audit['publication_allowed'])
        self.assertEqual(self.audit['status'], 'STATIC_REVIEW_ONLY_NOT_APPROVED_FOR_PUBLICATION')
        with ZipFile(io.BytesIO(self.output)) as z:
            self.assertNotIn('AUDIT/FINALIZATION-EVIDENCE.json', z.namelist())
            provenance = json.loads(z.read(p.PROVENANCE))
        self.assertEqual(provenance['status'], 'STAGING_NOT_APPROVED_FOR_PUBLICATION')
        self.assertEqual(provenance['distribution_rights'], 'NOT_CLEARED')
        for topic in ('java_client', 'geyser_runtime', 'bedrock_client'):
            self.assertEqual(provenance[topic], 'NOT_VERIFIED')

    def test_repeat_preparation_is_byte_identical_and_inputs_untouched(self):
        self.assertEqual(p.prepare(self.inputs['java'], self.inputs['models'], self.inputs['geyser']),
                         (self.output, self.report))
        self.assertEqual({key: a.digest(path.read_bytes()) for key, path in FILES.items()}, p.INPUTS)

    def test_any_foreign_input_is_refused(self):
        for key in self.inputs:
            inputs = dict(self.inputs)
            inputs[key] += b'x'
            with self.subTest(input=key), self.assertRaisesRegex(ValueError, 'Unreviewed ' + key):
                p.prepare(inputs['java'], inputs['models'], inputs['geyser'])

    def test_cli_does_not_overwrite_an_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'keep'
            folder.mkdir()
            marker = folder / 'marker'
            marker.write_text('untouched')
            argv = [sys.executable, str(Path(p.__file__)), '--java', str(FILES['java']),
                    '--models', str(FILES['models']), '--geyser', str(FILES['geyser']), '--output', str(folder)]
            result = subprocess.run(argv, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Output already exists', result.stderr)
            self.assertEqual(marker.read_text(), 'untouched')
            self.assertEqual(list(folder.iterdir()), [marker])


if __name__ == '__main__':
    unittest.main()
