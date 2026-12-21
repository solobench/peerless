"""Each opened folder sees only its own files and its own memory. Offline."""
import json, subprocess, tempfile, unittest
from pathlib import Path as P
from unittest.mock import patch
from test_adaptive import catalog
from peerless import lifecycle as life, registry
from peerless.engine import Store, run
from peerless.evidence import Refused
from peerless.fixtures import fake


def git(root, *a):
    subprocess.run(['/usr/bin/git', '-c', 'user.name=T', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', *a],
                   cwd=root, check=True, capture_output=True, env={'PATH': '/usr/bin:/bin', 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1'})


class Isolation(unittest.TestCase):
    """One repository with two apps. NEIGHBOUR marks everything that belongs to the other app."""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.t = P(d.name).resolve(); self.repo = self.t / 'repo'
        self.a, self.b = self.repo / 'app_a', self.repo / 'app_b'
        for folder in (self.a, self.b): folder.mkdir(parents=True)
        (self.a / 'quote.py').write_text('def accept(age):\n    return age <= 5\n')
        (self.b / 'neighbour.py').write_text('NEIGHBOUR = 1\n')
        git(self.repo, 'init', '-q'); git(self.repo, 'add', '-A'); git(self.repo, 'commit', '-qm', 'Start')
        (self.b / 'neighbour.py').write_text('NEIGHBOUR = 2\n'); git(self.repo, 'commit', '-qam', 'NEIGHBOUR work')
        (self.b / 'neighbour_new.py').write_text('NEIGHBOUR = 3\n')
        (self.a / 'quote.py').write_text('def accept(age):\n    return age <= 5  # edited\n')
        p = patch.object(registry, 'read', return_value=catalog()); p.start(); self.addCleanup(p.stop)
        self.s = Store(self.t / 'state')

    def op(self, root, action='open', p='claude', **kw):
        return life.operate(self.s, root, p, action, **kw)

    def facts(self, root, level='full'):
        project = self.op(root)['binding']['project']
        with self.s.db() as db: return life.review_facts(db, project, root, level)

    def test_memory_belongs_to_the_opened_folder(self):
        self.op(self.b, 'checkpoint', kind='decision', task='NEIGHBOUR decision', paths=['neighbour.py'])
        for other in (self.a, self.repo):
            self.assertNotIn('NEIGHBOUR', json.dumps(self.op(other, 'recover')['memory']), other)
        self.assertIn('NEIGHBOUR', json.dumps(self.op(self.b, 'recover')['memory']))

    def test_git_facts_stay_inside_the_folder(self):
        f = self.facts(self.a)
        self.assertNotIn('NEIGHBOUR', json.dumps(f).upper())
        self.assertEqual(f['uncommitted_files'], ['quote.py'])
        self.assertEqual([c['files'] for c in f['recent_commits']], [['quote.py']])

    def test_nothing_sent_to_reviewers_mentions_the_neighbour(self):
        self.op(self.b, 'checkpoint', kind='decision', task='NEIGHBOUR decision', paths=['neighbour.py'])
        sent = []
        def spy(p, payload, phase, *rest):
            sent.append(json.dumps(payload)); return fake(p, payload, phase, *rest)
        req = self.s.start(self.a, 'claude', 'Ask both to review my changes with full project memory', '', launch=False, participation='both')
        run(self.s, self.a, 'claude', req['job'], req['owner'], spy)
        self.assertTrue(sent)
        self.assertNotIn('NEIGHBOUR', ''.join(sent).upper())

    def test_files_outside_the_folder_cannot_be_attached(self):
        for path in ('../app_b/neighbour.py', str(self.b / 'neighbour.py')):
            with self.assertRaises(Refused):
                self.op(self.a, 'checkpoint', task='note', paths=[path])

    def test_notes_without_files_or_about_deleted_files_are_not_sent(self):
        (self.a / 'old.py').write_text('x = 1\n')
        self.op(self.a, 'checkpoint', kind='decision', task='GENERAL remark')
        self.op(self.a, 'checkpoint', kind='decision', task='DELETED file remark', paths=['old.py'])
        self.op(self.a, 'checkpoint', kind='decision', task='KEPT remark', paths=['quote.py'])
        (self.a / 'old.py').unlink()
        self.assertEqual([n['note'] for n in self.facts(self.a)['notes']], ['KEPT remark'])

    def test_a_commit_across_folders_does_not_share_its_message(self):
        (self.a / 'quote.py').write_text('def accept(age):\n    return age < 5\n'); (self.b / 'neighbour.py').write_text('NEIGHBOUR = 4\n')
        git(self.repo, 'add', '-A'); git(self.repo, 'commit', '-qm', 'NEIGHBOUR launch plan and a small quote fix')
        git(self.repo, 'mv', 'app_a/quote.py', 'app_a/price.py'); git(self.repo, 'commit', '-qm', 'Rename quote')
        f = self.facts(self.a)
        self.assertNotIn('NEIGHBOUR', json.dumps(f).upper())
        self.assertEqual([c['subject'] for c in f['recent_commits']][:2], [None, None])            # inside a larger repository, messages are never read
        self.assertIn('NEIGHBOUR launch plan', json.dumps(self.facts(self.repo)))      # the whole repository may see it

    def test_a_note_is_withheld_when_any_of_its_files_is_off_limits(self):
        (self.a / 'sub').mkdir(); (self.a / 'sub/own.py').write_text('x = 1\n')
        self.op(self.a, 'checkpoint', kind='decision', task='MIXED remark', paths=['quote.py', 'sub/own.py'])
        self.assertIn('MIXED', json.dumps(self.facts(self.a)))
        self.op(self.a / 'sub', 'nested')                       # now independent, hidden from its parent
        self.assertNotIn('MIXED', json.dumps(self.facts(self.a)))

    def test_linked_folders_do_not_reach_outside(self):
        (self.a / 'link').mkdir(); (self.a / 'link/neighbour.py').write_text('x = 1\n')
        self.op(self.a, 'checkpoint', kind='decision', task='LINKED remark', paths=['link/neighbour.py'])
        (self.a / 'link/neighbour.py').unlink(); (self.a / 'link').rmdir(); (self.a / 'link').symlink_to(self.b)
        self.assertNotIn('LINKED', json.dumps(self.facts(self.a)))

    def test_useful_notes_are_not_crowded_out_and_size_is_limited(self):
        self.op(self.a, 'checkpoint', kind='decision', task='USEFUL remark', paths=['quote.py'])
        for i in range(15): self.op(self.a, 'checkpoint', kind='decision', task=f'General remark {i}')
        self.assertIn('USEFUL', json.dumps(self.facts(self.a)))
        for i in range(20): (self.a / ('long_file_name_' * 9 + f'{i}.py')).write_text('x = 1\n')
        self.assertLessEqual(len(json.dumps(self.facts(self.a), separators=(',', ':'))), 2400)

    def test_unknown_memory_setting_is_refused(self):
        with self.assertRaisesRegex(Refused, 'memory must be'):
            self.s.start(self.a, 'claude', 'Ask both to review my changes', '', launch=False, memory='off')

    def test_opening_the_parent_still_shows_files_in_its_subfolders(self):
        self.op(self.a)
        from peerless.evidence import snapshot
        m, _, _ = snapshot(self.repo, 'Review the whole project', 'project', self.s.settings(self.repo))
        self.assertIn('app_a/quote.py', m['files'])


if __name__ == '__main__':
    unittest.main()
