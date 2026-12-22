"""Reviewers see project-folder facts (who changed what), not conversation. Offline."""
import json, os, subprocess, tempfile, unittest
from pathlib import Path as P
from unittest.mock import patch
from test_adaptive import catalog
from peerless import lifecycle as life, registry
from peerless.engine import Store, run
from peerless.fixtures import seed, TASK


def git(root, *a, env=None):
    subprocess.run(['/usr/bin/git', '-c', 'commit.gpgsign=false', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', *a], cwd=root, check=True, capture_output=True,
                   env={'PATH': '/usr/bin:/bin', 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1',
                        'GIT_AUTHOR_NAME': 'Private Person', 'GIT_AUTHOR_EMAIL': 'private@example.invalid',
                        'GIT_COMMITTER_NAME': 'Private Person', 'GIT_COMMITTER_EMAIL': 'private@example.invalid'})


class ProjectMemory(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.t = P(d.name).resolve()
        cat = patch.object(registry, 'read', return_value=catalog()); cat.start(); self.addCleanup(cat.stop)
        self.r = seed(self.t / 'project', True)
        git(self.r, 'add', '-A')
        git(self.r, 'commit', '-qm', 'Fix boundary in quote.py\n\nCo-Authored-By: Claude <noreply@anthropic.com>')
        (self.r / 'quote.py').write_text('def accept(age):\n    return age < 5\n')
        self.s = Store(self.t / 'state')

    def facts(self, task=TASK, memory='facts', caller='claude'):
        self.s = Store(self.t / ('state-' + os.urandom(4).hex()))   # one queued job per store
        life.operate(self.s, self.r, 'codex', 'open')
        life.operate(self.s, self.r, 'codex', 'handoff', provider='claude', task='Check the new boundary.', paths=['quote.py'])
        life.operate(self.s, self.r, 'codex', 'checkpoint', kind='decision', task='Ages are integers.', paths=['quote.py'])
        req = self.s.start(self.r, caller, task, '', scope='project', launch=False, memory=memory)
        with self.s.db() as db:
            return json.loads(db.execute('SELECT data FROM jobs WHERE id=?', (req['job'],)).fetchone()[0])['project_facts'], req

    def test_default_facts_show_who_changed_what_without_names(self):
        f, _ = self.facts()
        self.assertEqual(f['memory'], 'facts')
        self.assertEqual(f['recent_commits'][0]['ai'], ['claude'])
        self.assertIn('README.md', f['recent_commits'][0]['files'])
        self.assertIn('quote.py', f['uncommitted_files'])
        self.assertEqual([n['kind'] for n in f['notes']], ['handoff'])           # decisions and checkpoints stay hidden by default
        self.assertEqual(f['notes'][0]['by'], 'codex')
        self.assertNotIn('Private Person', json.dumps(f))
        self.assertNotIn('private@example', json.dumps(f))

    def test_full_memory_on_request_and_blind_on_request(self):
        f, _ = self.facts(task='Review with full project memory: ' + TASK, memory='auto')
        self.assertIn('decision', [n['kind'] for n in f['notes']])
        f, _ = self.facts(memory='auto'); self.assertIsNone(f)          # nobody asked, so nothing of it goes along
        f, _ = self.facts(memory='none')
        self.assertIsNone(f)

    def test_exclusions_beat_full_memory_wording(self):
        for task in ('Blind review, without the full project memory', 'Review with no notes', 'Ignore the project decisions. Full memory is not needed, blind please'):
            self.assertEqual(life.memory_level(task), 'none', task)
        self.assertEqual(life.memory_level('Review with full project memory'), 'full')
        self.assertEqual(life.memory_level('Review it with project memory'), 'facts')
        for task in ('Review the boundary', 'Free all memory on exit', 'Export invoices with notes', 'A page with history', 'Fix the crash with project memory pressure', 'The page with project notes sidebar', 'Use the full memory of the device'):          # about the code, not a request to send more
            self.assertEqual(life.memory_level(task), 'none', task)

    def test_renamed_files_are_listed_once_with_the_real_name(self):
        git(self.r, 'mv', 'README.md', 'GUIDE.md')
        f, _ = self.facts()
        self.assertIn('GUIDE.md', f['uncommitted_files'])
        self.assertFalse([n for n in f['uncommitted_files'] if not (self.r / n).exists()])

    def test_reviewers_receive_facts_in_round_one(self):
        seen = []
        from peerless.fixtures import fake
        def spy(p, payload, phase, *rest):
            seen.append((phase, 'project_facts' in payload))
            return fake(p, payload, phase, *rest)
        _, req = self.facts()
        run(self.s, self.r, 'claude', req['job'], req['owner'], spy)
        self.assertIn((1, True), seen)
        self.assertNotIn((2, True), seen)


if __name__ == '__main__':
    unittest.main()
