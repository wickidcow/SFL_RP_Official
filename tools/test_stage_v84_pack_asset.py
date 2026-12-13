"""Negative and exact-byte fixtures for the v84 artwork patch (no Minecraft runtime)."""
from pathlib import Path
import unittest
import stage_v84_pack_asset as stage

HERE = Path(__file__).resolve().parent


class StagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        java = HERE / 'SlimefunLegacyRPv2.zip'
        models = HERE / 'SlimefunRP-item-models-yml.zip'
        if not java.is_file() or not models.is_file():
            raise unittest.SkipTest('Requires separately reviewed private source ZIP fixtures')
        cls.java, cls.models = java.read_bytes(), models.read_bytes()

    def test_produces_exact_previously_reviewed_assets(self):
        a, b = stage.candidate(self.java, self.models)
        self.assertEqual(stage.JAVA_OUT, stage.sha(a))
        self.assertEqual(stage.MODELS_OUT, stage.sha(b))
        self.assertEqual((a,b), stage.candidate(self.java, self.models))

    def test_exact_synced_yaml_header_and_unchanged_numeric_values(self):
        from zipfile import ZipFile
        import io
        with ZipFile(io.BytesIO(self.models)) as original:
            old = original.read('item-models.yml')
        a, b = stage.candidate(self.java, self.models)
        with ZipFile(io.BytesIO(b)) as updated:
            new = updated.read('item-models.yml')
            self.assertEqual(stage.YAML_OUT, stage.sha(new))
            self.assertEqual(old.splitlines()[5:], new.splitlines()[5:])
            self.assertEqual(new.count(stage.YAML_PACK_HEADER + stage.JAVA_OUT.encode()), 1)
            self.assertNotIn(stage.YAML_PACK_HEADER + stage.JAVA_IN.encode(), new)

    def test_modified_java_rejected(self):
        with self.assertRaisesRegex(ValueError, 'unreviewed input'):
            stage.candidate(self.java + b'changed', self.models)

    def test_modified_model_map_rejected(self):
        with self.assertRaisesRegex(ValueError, 'unreviewed input'):
            stage.candidate(self.java, self.models + b'changed')

    def test_264_overlay_must_cover_format_104(self):
        with stage.pack(self.java) as source:
            import json
            meta=json.loads(source.read('pack.mcmeta'))
        meta['overlays']['entries'][1]['max_format']=103
        bad=stage.rewrite(self.java, {'pack.mcmeta': json.dumps(meta).encode()})
        # A valid but unknown pack is rejected before any mutation.
        with self.assertRaisesRegex(ValueError, 'unreviewed input'):
            stage.candidate(bad, self.models)

    def test_duplicate_member_rejected(self):
        import io, zipfile
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('a', b'1')
            z.writestr('a', b'2')
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            stage.pack(buf.getvalue())


if __name__ == '__main__':
    unittest.main()
