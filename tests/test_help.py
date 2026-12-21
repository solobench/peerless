import os, re, subprocess, sys, tempfile, unittest
from pathlib import Path
from peerless import __version__, help as H


def cli(*a):
    with tempfile.TemporaryDirectory() as t:
        os.chmod(t, 0o700); return subprocess.run([sys.executable, '-B', '-m', 'peerless.cli', *a], capture_output=True, text=True, env=os.environ | dict(PEERLESS_HOME=t, PEERLESS_STATE=t + '/s', PYTHONPATH=str(Path(H.__file__).parents[1]), COLUMNS='100'))


class Help(unittest.TestCase):
    def test_every_command_is_listed_and_every_listed_command_exists(self):
        wrong = cli('no-such-command'); self.assertEqual(wrong.returncode, 2); real = set(re.findall(r"'?([a-z-]+)'?", wrong.stderr.split('choose from', 1)[1])); listed = [v for _, rows in H.GROUPS for v, _ in rows]
        self.assertEqual(set(listed), real); self.assertEqual({v for v in listed if listed.count(v) > 1}, set()); self.assertLessEqual({v for v, _ in H.START}, real)

    def test_three_choices_first_and_the_rest_on_request(self):
        first = cli(); self.assertEqual(first.returncode, 0); self.assertEqual(len(re.findall(r'^  peerless ', first.stdout, re.M)), 3); self.assertLess(len(first.stdout.splitlines()), 10)
        for flag in ('help', '--help', '-h'): self.assertIn('Check a change, local', cli(flag).stdout)
        self.assertEqual(cli('--version').stdout.strip(), f'Peerless {__version__}'); self.assertTrue(cli('status', '--help').stdout.startswith('usage: peerless status'))

    def test_it_fits_a_narrow_terminal(self): self.assertLessEqual(max(map(len, (H.full() + H.short()).splitlines())), 96)


if __name__ == '__main__': unittest.main()
