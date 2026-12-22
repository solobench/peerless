"""Every place where a new user got stuck: a plain sentence and the next step, never the name of a Python error."""
import os, subprocess, sys, unittest
from pathlib import Path
from peerless import evidence
from test_staged import Repo


class DeadEnds(Repo):
    def go(self, *words, code=None):
        env = os.environ | dict(PYTHONPATH=str(Path(evidence.__file__).parents[1]), PEERLESS_STATE=str(self.t / 'state'), COLUMNS='90')
        r = subprocess.run([sys.executable, '-B', '-c', 'from peerless.cli import run_cli; run_cli()', *words], cwd=self.r, capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
        out = ' '.join((r.stdout + r.stderr).split()); self.assertNotIn('Traceback', out); self.assertNotIn('Error', out)
        if code is not None: self.assertEqual(r.returncode, code, out)
        return out

    def test_a_command_without_quotes(self):
        self.assertIn('peerless test "python3 check.py"', self.go('test', 'python3', 'check.py', code=1)); self.assertIn('in quotes', self.go('test', 'python3', '-m', 'pytest', '-q', code=2))

    def test_a_mistyped_command(self):
        out = self.go('reveiw', code=2); self.assertIn('Did you mean: peerless review', out); self.assertLess(len(out), 160)
        self.assertIn('--with', self.go('help', 'review', code=0))

    def test_a_folder_that_is_not_there(self): self.assertIn('there is no folder', self.go('savings', str(self.r / 'gone'), code=1))

    def test_nothing_staged(self):
        self.g('reset', '-q'); self.assertIn('git add', self.go('review', code=1)); self.assertIn('nothing is staged', self.go('test', 'true', code=0))

    def test_a_tried_command_can_be_set_aside(self):
        self.f.write_text(self.f.read_text() + '# more\n'); self.g('add', '-A'); self.go('test', 'false', code=5); self.assertIn('--set-aside', self.go('check', code=5))
        out = self.go('test', 'false', '--set-aside', 'only a try', code=0); self.assertIn('set aside by you: only a try', out); self.assertIn('set aside by you', self.go('check', code=4))
        self.assertIn('no result of', self.go('test', 'other', '--set-aside', 'x', code=1))

    def test_a_saved_check_cannot_be_set_aside(self):
        self.f.write_text(self.f.read_text() + '# more\n'); self.g('add', '-A'); self.go('test', 'false', '--save', 'must', code=5)
        self.assertNotIn('--set-aside', self.go('check', code=5)); self.assertIn('saved check', self.go('test', 'must', '--set-aside', 'x', code=1)); self.go('check', code=5)


if __name__ == '__main__': unittest.main()
