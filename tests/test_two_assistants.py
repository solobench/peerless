"""People with only two of the three assistants. Offline: fake CLIs, fake reviewers."""
import os, shutil, tempfile, unittest
from pathlib import Path as P
from unittest.mock import patch
from test_adaptive import catalog
from peerless import registry
from peerless.engine import Store, run
from peerless.evidence import Refused
from peerless.fixtures import seed, fake, TASK

FAKE = P(__file__).parent / 'fake_cli'


class TwoAssistants(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.t = P(d.name).resolve()
        self.bin = self.t / 'bin'; self.bin.mkdir()
        for name in ('codex', 'claude'):          # no Antigravity on this machine
            shutil.copy2(FAKE / name, self.bin / name)
        env = patch.dict(os.environ, {'PEERLESS_BIN_DIR': str(self.bin)}); env.start(); self.addCleanup(env.stop)
        cat = patch.object(registry, 'read', return_value=catalog()); cat.start(); self.addCleanup(cat.stop)
        self.r = seed(self.t / 'project')
        self.s = Store(self.t / 'state')

    def review(self, caller='claude', task=TASK, **opts):
        req = self.s.start(self.r, caller, task, 'Boundary matters', scope='project', launch=False, **opts)
        run(self.s, self.r, caller, req['job'], req['owner'], fake)
        return self.s.view(self.r, caller, req['job'], 'detail')

    def test_ask_both_uses_the_one_other_assistant_and_completes(self):
        j = self.review(participation='both')
        self.assertEqual(j['state'], 'complete', j.get('missing'))
        self.assertEqual({c['provider'] for c in j['calls']}, {'codex'})
        self.assertTrue(any('antigravity skipped' in n for n in j['notices']))

    def test_naming_the_missing_assistant_explains_why(self):
        with self.assertRaisesRegex(Refused, 'antigravity is not available here: not installed'):
            self.review(peer='antigravity')

    def test_reviewer_named_in_the_text_is_never_substituted(self):
        with self.assertRaisesRegex(Refused, 'antigravity is not available here'):
            self.review(task='Ask Antigravity to review the age boundary in quote.py')

    def test_unnamed_single_review_prefers_the_available_assistant_over_solo(self):
        (self.bin / 'codex').rename(self.bin / 'agy')          # only Claude and Antigravity installed
        j = self.review(task='Give me a second opinion on the age boundary in quote.py')
        self.assertEqual({c['provider'] for c in j['calls']}, {'antigravity'})
        self.assertFalse(any(n.startswith('solo') for n in j['notices']))

    def test_high_impact_council_runs_with_one_reviewer(self):
        j = self.review(task='Security audit of the payment boundary: ' + TASK, mode='council')
        self.assertIn(j['state'], ('complete', 'partial'))
        self.assertEqual({c['provider'] for c in j['calls']}, {'codex'})

    def test_disabled_counts_as_unavailable(self):
        from peerless import peers
        status = peers.available({'disabled': ['codex']}, exclude=('claude',))
        self.assertEqual(status['codex'], 'disabled in config.json')
        self.assertTrue(status['antigravity'].startswith('not installed'))


class TwoAssistantInstall(unittest.TestCase):
    def test_install_registers_only_present_assistants(self):
        from peerless import install
        from test_bridge import fake_release
        with tempfile.TemporaryDirectory() as d:
            h = P(d).resolve()
            (h / '.codex').mkdir(); (h / '.claude').mkdir()
            (h / '.codex/config.toml').write_text('model = "own"\n')
            (h / '.claude.json').write_text('{"keep":1}')
            fake_release(h / '.peerless')
            bin_dir = h / 'bin'; bin_dir.mkdir()
            for name in ('codex', 'claude'):
                shutil.copy2(FAKE / name, bin_dir / name)
            with patch.dict(os.environ, {'PEERLESS_BIN_DIR': str(bin_dir)}), patch.dict(os.environ, {'PEERLESS_HOME': ''}):
                out = install.manage(h, 'install')
                self.assertEqual(out['assistants'], ['codex', 'claude'])
                self.assertFalse((h / '.gemini').exists())
                self.assertTrue(install.registered(h, 'codex') and install.registered(h, 'claude'))
                install.manage(h, 'uninstall')
                self.assertEqual((h / '.codex/config.toml').read_text(), 'model = "own"\n')

    def test_install_without_any_assistant_connects_nothing(self):
        from peerless import install
        from test_bridge import fake_release
        with tempfile.TemporaryDirectory() as d:
            h = P(d).resolve(); fake_release(h / '.peerless')
            empty = h / 'bin'; empty.mkdir()
            with patch.dict(os.environ, {'PEERLESS_BIN_DIR': str(empty), 'PEERLESS_HOME': ''}):
                out = install.manage(h, 'install'); self.assertEqual(out['assistants'], []); self.assertTrue((h / '.peerless/bin/peerless').is_file())          # local checks work without one
                self.assertEqual([x for x in out['changed'] if not x.startswith(('.peerless', '.local'))], []); self.assertFalse(any((h / d).exists() for d in ('.codex', '.claude', '.claude.json', '.gemini')))


class OneAssistant(unittest.TestCase):
    """Only Claude installed: a fresh blind Claude session reviews instead of refusing."""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.t = P(d.name).resolve()
        self.bin = self.t / 'bin'; self.bin.mkdir()
        shutil.copy2(FAKE / 'claude', self.bin / 'claude')
        env = patch.dict(os.environ, {'PEERLESS_BIN_DIR': str(self.bin)}); env.start(); self.addCleanup(env.stop)
        cat = patch.object(registry, 'read', return_value=catalog()); cat.start(); self.addCleanup(cat.stop)
        self.r = seed(self.t / 'project')
        self.s = Store(self.t / 'state')

    def test_solo_review_uses_a_fresh_session_of_the_same_assistant(self):
        seen = []
        def spy(p, payload, phase, *rest):
            seen.append((p, 'conversation' in payload or 'chat' in payload))
            return fake(p, payload, phase, *rest)
        req = self.s.start(self.r, 'claude', 'Ask both to review this: ' + TASK, '', scope='project', launch=False)
        run(self.s, self.r, 'claude', req['job'], req['owner'], spy)
        j = self.s.view(self.r, 'claude', req['job'], 'detail')
        self.assertEqual(j['state'], 'complete', j.get('missing'))
        self.assertEqual({c['provider'] for c in j['calls']}, {'claude'})
        self.assertTrue(any(n.startswith('solo review') for n in j['notices']))
        self.assertTrue(seen and not any(chat for _, chat in seen))

    def test_other_caller_gets_the_installed_assistant(self):
        req = self.s.start(self.r, 'codex', TASK, '', scope='project', launch=False)
        self.assertEqual(req['seats'], ['claude'])

    def test_refuses_when_no_assistant_cli_at_all(self):
        (self.bin / 'claude').unlink()
        with self.assertRaisesRegex(Refused, 'no other assistant is available'):
            self.s.start(self.r, 'claude', TASK, '', scope='project', launch=False)


if __name__ == '__main__':
    unittest.main()
