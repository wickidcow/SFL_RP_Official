"""Static contracts for the retired single-asset resource-pack publisher.

These guards must fail closed before any future tag or previously published
asset is changed. They do not qualify the separate v84 four-asset publisher.
"""
from pathlib import Path
import unittest

HERE=Path(__file__).resolve().parents[1]
SCRIPT=HERE/'.github/workflows/publish-resource-pack.yml'


class HistoricalPublishSafety(unittest.TestCase):
    def setUp(self):
        self.workflow=SCRIPT.read_text(encoding='utf-8')
        self.assertIn('on:', self.workflow)

    def test_overwrite_and_release_edit_are_removed(self):
        self.assertNotIn('release upload "$TAG"',self.workflow)
        self.assertNotIn('--clobber',self.workflow)
        self.assertNotIn('release edit "$TAG"',self.workflow)

    def test_existing_release_refusal_is_fail_closed(self):
        self.assertIn('gh release view "$TAG" --repo "$GITHUB_REPOSITORY"', self.workflow)
        self.assertIn('Refusing to overwrite an existing release',self.workflow)
        self.assertIn('git ls-remote --exit-code --tags origin',self.workflow)
        self.assertIn('if [[ "$TAG_STATUS" -ne 2 ]]',self.workflow)

    def test_future_four_asset_versions_are_refused(self):
        self.assertIn('tuple(int(part) for part in match.groups()) > (4,0,3)',self.workflow)
        self.assertIn('use reviewed four-asset publisher',self.workflow)

    def test_old_source_publish_is_single_creating_action(self):
        self.assertEqual(self.workflow.count('gh release create "$TAG"'),1)


if __name__=='__main__':
    unittest.main()
