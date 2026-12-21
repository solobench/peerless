"""Automatic changes-first scope. Offline."""
import subprocess, tempfile, unittest
from pathlib import Path as P
from peerless.evidence import auto_scope
from peerless.fixtures import seed


def git(root, *a):
    subprocess.run(['/usr/bin/git', '-c', 'user.name=T', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', *a],
                   cwd=root, check=True, capture_output=True, env={'PATH': '/usr/bin:/bin', 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1'})


class AutoScope(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.base = P(d.name).resolve()

    def test_uncommitted_changes_mean_changes_scope(self):
        root = seed(self.base / 'repo', True)          # fixture leaves staged and unstaged edits
        self.assertEqual(auto_scope(root, 'Is this change right?'), 'changes')

    def test_whole_project_wording_wins(self):
        root = seed(self.base / 'repo', True)
        for task in ('Review the whole project', 'Audit the entire codebase', 'Check all the files'):
            self.assertEqual(auto_scope(root, task), 'project', task)

    def test_clean_tree_and_non_git_use_project(self):
        root = seed(self.base / 'plain', False)
        self.assertEqual(auto_scope(root, 'Review this'), 'project')
        repo = seed(self.base / 'clean', True)
        git(repo, 'add', '-A'); git(repo, 'commit', '-qm', 'all')
        self.assertEqual(auto_scope(repo, 'Review this'), 'project')
        (repo / 'quote.py').write_text('def accept(age):\n    return age < 5\n')
        self.assertEqual(auto_scope(repo, 'Review my change'), 'changes')

    def test_behaviour_questions_are_never_narrowed_to_the_diff(self):
        root = seed(self.base / 'repo', True)          # README changed, the buggy quote.py is committed
        for task in ('Does the age check meet the README requirement? Leave files unchanged.',
                     'Is the boundary right? No edits.', 'Review this without changes'):
            self.assertEqual(auto_scope(root, task), 'project', task)
        for task in ('Review my uncommitted changes', 'Check the diff', 'Is this change right?', 'Review what I just added'):
            self.assertEqual(auto_scope(root, task), 'changes', task)

    def test_changes_scope_includes_unchanged_code_the_tests_import(self):
        from peerless.evidence import config, snapshot
        root = seed(self.base / 'repo', True)
        _, ev, _ = snapshot(root, 'Review my changes', 'changes', config())
        self.assertIn('quote.py', [x['path'] for x in ev['excerpts']])


if __name__ == '__main__':
    unittest.main()
