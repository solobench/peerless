import os, re, subprocess, sys, tempfile, unittest
from pathlib import Path
from peerless import __version__, help as H


def cli(*a):
    with tempfile.TemporaryDirectory() as t:
        os.chmod(t, 0o700); return subprocess.run([sys.executable, '-B', '-m', 'peerless.cli', *a], capture_output=True, text=True, env=os.environ | dict(PEERLESS_HOME=t, PEERLESS_STATE=t + '/s', PYTHONPATH=str(Path(H.__file__).parents[1]), COLUMNS='100'))


class Help(unittest.TestCase):
    def test_every_command_is_listed_and_every_listed_command_exists(self):
        wrong = cli('no-such-command'); self.assertEqual(wrong.returncode, 2); self.assertIn('there is no command', wrong.stderr);
        script = 'import argparse, sys, peerless.cli as c\ndef seen(self, *a):\n    print(*next(x.choices for x in self._actions if x.dest == "cmd")); sys.exit(0)\nc.Parser.parse_args = seen; sys.argv = ["peerless", "x"]; c.main()'
        with tempfile.TemporaryDirectory() as t:
            os.chmod(t, 0o700); r = subprocess.run([sys.executable, '-B', '-c', script], capture_output=True, text=True, env=os.environ | dict(PEERLESS_HOME=t, PEERLESS_STATE=t + '/s', PYTHONPATH=str(Path(H.__file__).parents[1])))
        real = set(r.stdout.split()); self.assertGreater(len(real), 40, r.stderr); listed = [v for _, rows in H.GROUPS for v, _ in rows]
        self.assertEqual(set(listed), real); self.assertEqual({v for v in listed if listed.count(v) > 1}, set()); self.assertLessEqual({v for v, _ in H.START}, real)

    def test_three_choices_first_and_the_rest_on_request(self):
        first = cli(); self.assertEqual(first.returncode, 0); self.assertEqual(len(re.findall(r'^  peerless ', first.stdout, re.M)), 3); self.assertLess(len(first.stdout.splitlines()), 10)
        for flag in ('help', '--help', '-h'): self.assertLess(len(cli(flag).stdout.splitlines()), 22); self.assertIn('peerless help --all', cli(flag).stdout)
        self.assertIn('Check a change, local', cli('help', '--all').stdout); self.assertEqual({v for v, _ in H.DAILY} - {v for _, rows in H.GROUPS for v, _ in rows}, set()); self.assertIn('get.sh | sh', cli('update').stdout)
        self.assertEqual(cli('--version').stdout.strip(), f'Peerless {__version__}'); self.assertTrue(cli('status', '--help').stdout.startswith('usage: peerless status'))

    def test_it_fits_a_narrow_terminal(self): self.assertLessEqual(max(map(len, (H.full() + '\n' + H.daily() + '\n' + H.short()).splitlines())), 96)


if __name__ == '__main__': unittest.main()
