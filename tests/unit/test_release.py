import os
import sys
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import release

CHANGELOG = """# Changelog

Intro.

## Unreleased

- New thing.
- Fixed thing.

## 1.0.0 - 2026-12-02

- First release.
"""


class Release(unittest.TestCase):
    def test_cut_moves_the_unreleased_notes_under_the_version(self):
        text, notes = release.cut_release(CHANGELOG, '1.1.0', '2027-01-05')
        self.assertEqual(notes, '- New thing.\n- Fixed thing.')
        self.assertIn('## Unreleased\n\n## 1.1.0 - 2027-01-05\n\n- New thing.\n- Fixed thing.\n\n## 1.0.0 - 2026-12-02\n', text)
        self.assertEqual(release.newest_release(text), '1.1.0')
        self.assertEqual(release.unreleased_notes(text), '')

    def test_cut_refuses_an_empty_or_missing_unreleased_section(self):
        empty = CHANGELOG.replace('- New thing.\n- Fixed thing.\n', '')
        with self.assertRaises(ValueError):
            release.cut_release(empty, '1.1.0', '2027-01-05')
        with self.assertRaises(ValueError):
            release.cut_release(CHANGELOG.replace('## Unreleased', '## Later'), '1.1.0', '2027-01-05')

    def test_newest_release_and_versions(self):
        self.assertEqual(release.newest_release(CHANGELOG), '1.0.0')
        self.assertIsNone(release.newest_release('## Unreleased\n\n- x\n'))
        self.assertEqual(release.semver('1.10.2'), (1, 10, 2))
        self.assertGreater(release.semver('1.10.0'), release.semver('1.9.9'))
        self.assertIsNone(release.semver('v1.0'))

    def test_tests_run_without_the_release_token(self):
        with mock.patch.dict(os.environ, {'GITHUB_TOKEN': 'secret'}), mock.patch('subprocess.run') as run:
            release.run_tests()
        self.assertEqual(run.call_args.args[0], ['make', 'test'])
        self.assertNotIn('GITHUB_TOKEN', run.call_args.kwargs['env'])
        self.assertIn('PATH', run.call_args.kwargs['env'])

    def test_spices_checks_download_pinned_commits(self):
        script = (SCRIPTS / 'spices-check.sh').read_text()
        self.assertNotIn('master', script)
        self.assertRegex(script, r'SPICES_COMMIT=[0-9a-f]{40}\n')
        self.assertRegex(script, r'CHECKER_COMMIT=[0-9a-f]{40}\n')


if __name__ == '__main__':
    unittest.main()
