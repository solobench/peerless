"""The one-line installer, with a small made-up release in a folder. Nothing is downloaded and the real home is not touched."""
import hashlib, os, re, shutil, subprocess, sys, tarfile, tempfile, unittest
from pathlib import Path
from peerless import __version__

SCRIPT = Path(__file__).resolve().parents[1] / 'get.sh'


@unittest.skipUnless(sys.platform == 'darwin', 'the script is for Mac')
class Get(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree, self.t, True); self.release = self.t / 'release'; self.home = self.t / 'home'; self.release.mkdir(); self.home.mkdir(); sums = []
        for arch in ('arm64', 'x86_64'):
            name = f'peerless-{__version__}-macos-{arch}'; d = self.t / name; d.mkdir()
            for f in ('peerless', 'install.sh'): (d / f).write_text(f'#!/bin/sh\necho "{f} got: $*"\necho ran > "$HOME/ran-{f}"\n'); (d / f).chmod(0o755)
            with tarfile.open(self.release / f'{name}.tar.gz', 'w:gz') as z: z.add(d, name)
            sums.append(f"{hashlib.sha256((self.release / f'{name}.tar.gz').read_bytes()).hexdigest()}  {name}.tar.gz")
        (self.release / 'SHA256SUMS').write_text('\n'.join(sums) + '\n')
    def run_(self, *a, text=None):
        env = dict(HOME=str(self.home), TMPDIR=str(self.home), PATH='/usr/bin:/bin:/usr/sbin:/sbin', PEERLESS_FROM='file://' + str(self.release)); r = subprocess.run(['sh', '-s', *a], input=text or SCRIPT.read_text(), env=env, capture_output=True, text=True, timeout=120); return r.returncode, r.stdout + r.stderr
    def left(self): return sorted(p.name for p in self.home.iterdir())

    def test_it_fetches_this_version(self): self.assertEqual(re.search(r'^VERSION=(.+)$', SCRIPT.read_text(), re.M)[1], __version__)

    def test_its_own_sums(self):
        sums = re.findall(r'^SUM_(?:arm64|x86_64)=(.*)$', SCRIPT.read_text(), re.M); self.assertEqual(len(sums), 2); self.assertTrue(all(re.fullmatch('[0-9a-f]{64}', x) for x in sums) or not any(sums))
        fixed = re.sub(r'^FROM=.*$', f"FROM='file://{self.release}'", re.sub(r'^(SUM_\w+)=.*$', r'\1=' + '0' * 64, SCRIPT.read_text(), flags=re.M), flags=re.M).replace('PEERLESS_FROM', 'PEERLESS_OTHER')
        code, out = self.run_('demo', text=fixed); self.assertEqual((code, self.left()), (1, []), out); self.assertIn('not the one this script was made for', out)
        code, out = self.run_('demo', text=fixed.replace('0' * 64, '')); self.assertEqual((code, self.left()), (1, []), out)          # forgotten sums stop it too

    def test_demo_and_the_two_ways_to_install(self):
        code, out = self.run_('demo'); self.assertEqual((code, self.left()), (0, ['ran-peerless']), out); self.assertIn('peerless got: demo', out); self.assertIn('Nothing was installed', out)
        code, out = self.run_(); self.assertEqual(code, 0, out); self.assertIn('install.sh got: \n', out); self.assertIn('install.sh got: --no-hosts', self.run_('no-hosts')[1]); self.assertEqual(self.left(), ['ran-install.sh', 'ran-peerless'])          # no temporary folder stays

    def test_a_changed_file_or_a_missing_sum_runs_nothing(self):
        for f in self.release.glob('*.gz'): f.write_bytes(f.read_bytes() + b'x')
        code, out = self.run_(); self.assertEqual((code, self.left()), (1, []), out); self.assertIn('does not match its published sum', out)
        (self.release / 'SHA256SUMS').write_text(''); code, out = self.run_(); self.assertEqual((code, self.left()), (1, [])); self.assertIn('no published sum', out)
        (self.release / 'SHA256SUMS').unlink(); code, out = self.run_(); self.assertEqual((code, self.left()), (1, [])); self.assertIn('Nothing was installed', out)

    def test_a_script_that_was_cut_off_runs_nothing(self):
        whole = SCRIPT.read_text()
        end = len(whole.rstrip())
        for cut in [int(end * part) for part in (.3, .6, .9)] + list(range(end - 26, end)):          # the last characters matter most: 'main' without its word would install
            for word in ('demo', 'no-hosts'): self.run_(word, text=whole[:cut]); self.assertEqual(self.left(), [], whole[max(0, cut - 12):cut])

    def test_an_unknown_word_is_refused(self): self.assertEqual(self.run_('everything')[0], 1)
    def test_a_second_word_is_not_dropped(self):
        code, out = self.run_('install', '--no-hosts'); self.assertEqual((code, self.left()), (1, []), out)          # it used to connect the assistants anyway


if __name__ == '__main__': unittest.main()
