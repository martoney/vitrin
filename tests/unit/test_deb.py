import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXT = './usr/share/cinnamon/extensions/vitrin/'


class Deb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.deb = subprocess.run([ROOT / 'scripts' / 'deb.sh', cls.tmp.name], check=True, capture_output=True, text=True).stdout.strip()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def field(self, name):
        return subprocess.run(['dpkg-deb', '-f', self.deb, name], check=True, capture_output=True, text=True).stdout.strip()

    def test_control_follows_metadata(self):
        meta = json.loads((ROOT / 'src' / 'metadata.json').read_text())
        self.assertEqual(Path(self.deb).name, f'vitrin_{meta["version"]}_all.deb')
        self.assertEqual(self.field('Package'), 'vitrin')
        self.assertEqual(self.field('Version'), meta['version'])
        self.assertEqual(self.field('Architecture'), 'all')
        self.assertEqual(self.field('Depends'), f'cinnamon (>= {meta["cinnamon-version"][0]})')

    def test_ships_the_extension_as_in_src_without_po(self):
        listing = subprocess.run(['dpkg-deb', '-c', self.deb], check=True, capture_output=True, text=True).stdout.splitlines()
        files = {line.split()[-1] for line in listing if line.startswith('-')}
        owners = {line.split()[1] for line in listing}
        shipped = {EXT + str(p.relative_to(ROOT / 'src')) for p in (ROOT / 'src').rglob('*')
                   if p.is_file() and p.parts[len(ROOT.parts) + 1] != 'po' and '__pycache__' not in p.parts}
        self.assertEqual({f for f in files if f.startswith(EXT)}, shipped)
        self.assertIn('./usr/share/doc/vitrin/copyright', files)
        self.assertEqual(owners, {'root/root'})


if __name__ == '__main__':
    unittest.main()
