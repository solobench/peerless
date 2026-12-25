"""Model tiers come from data/models.json plus an optional user override. Offline."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path as P

SRC = str(P(__file__).resolve().parent.parent / 'src')
PROBE = ("import json;from peerless import routing;from peerless.evidence import config;"
         "print(json.dumps(dict(codex=routing.CODEX,claude={k:v[0] for k,v in routing.CLAUDE.items()},"
         "math=routing.MATH_ALIAS,gemini=routing.GEMINI,prefix=routing.GEMINI_PREFIX,models=config()['models'])))")


def probe(home):
    env = dict(os.environ, PEERLESS_HOME=str(home), PYTHONPATH=SRC)
    out = subprocess.run([sys.executable, '-B', '-c', PROBE], env=env, capture_output=True, text=True, timeout=30)
    return out.returncode, (json.loads(out.stdout) if out.returncode == 0 else out.stderr)


class ModelTiers(unittest.TestCase):
    def test_defaults_match_shipped_table(self):
        table = json.loads((P(SRC) / 'peerless/data/models.json').read_text())
        with tempfile.TemporaryDirectory() as d:
            code, got = probe(d)
        self.assertEqual(code, 0, got)
        self.assertEqual(got['codex'], {k: table['codex'][k] for k in ('reading', 'bounded', 'complex')})
        self.assertEqual(got['models'], table['config_defaults'])

    def test_user_override_renames_models_without_code_changes(self):
        with tempfile.TemporaryDirectory() as d:
            (P(d) / 'models.json').write_text(json.dumps({
                'codex': {'complex': 'gpt-7-nova'}, 'claude': {'math': 'sage'},
                'antigravity': {'prefix': 'gemini-5', 'bounded': 'argon'},
                'config_defaults': {'codex': 'gpt-7-nova'}}))
            code, got = probe(d)
        self.assertEqual(code, 0, got)
        self.assertEqual(got['codex']['complex'], 'gpt-7-nova')
        self.assertEqual(got['codex']['reading'], 'luna')       # untouched keys keep defaults
        self.assertEqual(got['math'], 'sage')
        self.assertEqual((got['prefix'], got['gemini']['bounded']), ('gemini-5', 'argon'))
        self.assertEqual(got['models']['codex'], 'gpt-7-nova')

    def test_bad_override_is_refused(self):
        for bad in ({'codex': {'complex': 'rm -rf /'}}, {'mistral': {}}, {'codex': {'huge': 'x'}}):
            with tempfile.TemporaryDirectory() as d:
                (P(d) / 'models.json').write_text(json.dumps(bad))
                code, err = probe(d)
            self.assertNotEqual(code, 0, bad)
            self.assertIn('models.json', err)


def models(*names, **more):
    return dict(version='x', models={n: dict(id=n, efforts=[n.rsplit('-', 1)[1]] if n.startswith('gemini') else ['low', 'medium', 'high', 'xhigh'], aliases=[]) | more.get(n.replace('-', '_').replace('.', '_'), {}) for n in names})


class Newest(unittest.TestCase):
    """The names here are made up on purpose. No version may be written into the program."""
    def pick(self, p, entry):
        from peerless import routing
        return routing.picks(entry, p)

    def test_no_version_is_written_into_the_table(self):
        table = json.loads((P(SRC) / 'peerless/data/models.json').read_text())
        for k, v in table.items():
            if not k.startswith('_'): self.assertFalse([x for x in v.values() if any(c.isdigit() for c in x)], k)

    def test_a_new_version_is_used_without_a_change_here(self):
        self.assertEqual(self.pick('codex', models('gpt-6.3-astra', 'gpt-6.10-astra', 'gpt-6.9-astra', 'gpt-7-sol', 'gpt-6.2-sol', 'gpt-6-luna', 'gpt-9-astra-preview')), dict(complex='gpt-6.10-astra', bounded='gpt-7-sol', reading='gpt-6-luna'))
        self.assertEqual(self.pick('claude', models('claude-opus-5-5', 'claude-opus-5-6', 'claude-opus-5', 'claude-sonnet-6', 'claude-sonnet-5-6', 'claude-haiku-5-5', 'claude-haiku-4-5-20251001')), dict(complex='claude-opus-5-6', bounded='claude-sonnet-6', reading='claude-haiku-5-5'))
        both = [f'gemini-{v}-{l}' for v in ('4-carbon', '4.5-carbon', '4-neon', '5-neon', 'helium', '4-hydrogen') for l in ('low', 'medium', 'high')]
        self.assertEqual(self.pick('antigravity', models(*both)), dict(complex='gemini-4.5-carbon-high', bounded='gemini-5-neon-medium', reading='gemini-helium-medium'))

    def test_a_new_family_counts_only_when_codex_calls_it_its_best(self):
        self.assertEqual(self.pick('codex', models('gpt-7-nova', 'gpt-6.3-astra'))['complex'], 'gpt-6.3-astra')
        self.assertEqual(self.pick('codex', models('gpt-7-nova', 'gpt-6.3-astra', gpt_7_nova=dict(top=True)))['complex'], 'gpt-7-nova')
        self.assertEqual(self.pick('codex', models('gpt-5-old', 'gpt-6.3-astra', gpt_5_old=dict(top=True)))['complex'], 'gpt-6.3-astra')
        from peerless import registry
        rows = [dict(id=i, supportedReasoningEfforts=[dict(reasoningEffort='high')], description=d) for i, d in (('gpt-7-nova', 'Our most capable model.'), ('gpt-6.3-astra', 'Previous generation model'), ('gpt-7-x', None))]
        self.assertEqual({k for k, v in registry.parse('codex', rows).items() if v.get('top')}, {'gpt-7-nova'})

    def test_an_exact_name_keeps_that_version(self):
        code = ("import json;from peerless import routing as r;m=lambda *n:dict(models={x:dict(id=x,efforts=[x.rsplit('-',1)[1]] if x[:2]=='ge' else ['high'],aliases=[]) for x in n});"
                "print(json.dumps([r.picks(m('gpt-6.3-astra','gpt-6.2-astra'),'codex')['complex'],r.picks(m('claude-opus-5-6','claude-opus-5-5'),'claude')['complex'],r.picks(m('gemini-5-carbon-high','gemini-4-neon-high','gemini-5-neon-high'),'antigravity')['complex']]));"
                "r.check_overrides(dict(codex='gpt-6.2-astra',claude='claude-opus-5-5',antigravity='gemini-4-neon-high'),{},'x')")
        with tempfile.TemporaryDirectory() as d:
            (P(d) / 'models.json').write_text(json.dumps(dict(codex=dict(complex='gpt-6.2-astra'), claude=dict(complex='claude-opus-5-5'), antigravity=dict(complex='gemini-4-neon'))))
            out = subprocess.run([sys.executable, '-B', '-c', code], env=dict(os.environ, PEERLESS_HOME=d, PYTHONPATH=SRC), capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr); self.assertEqual(json.loads(out.stdout), ['gpt-6.2-astra', 'claude-opus-5-5', 'gemini-4-neon-high'])

    def test_a_retired_model_is_not_used(self):
        import time
        from unittest.mock import patch
        from peerless import registry
        def at(moment):
            rows = [dict(id=i, supportedReasoningEfforts=[dict(reasoningEffort='low')], upgradeInfo=u) for i, u in (('gpt-6.4-sol', dict(retirementAt=1000)), ('gpt-6.2-sol', None), ('gpt-6.1-sol', dict(retirementAt=None)))]
            with patch.object(time, 'time', return_value=moment): return self.pick('codex', dict(models=registry.parse('codex', rows)))['bounded']
        self.assertEqual([at(999), at(1000), at(1001)], ['gpt-6.4-sol', 'gpt-6.2-sol', 'gpt-6.2-sol'])

    def test_blocked_hidden_or_missing_models(self):
        self.assertEqual(self.pick('codex', models('gpt-6.4-astra', 'gpt-6.3-astra', gpt_6_4_astra=dict(hidden=True)))['complex'], 'gpt-6.3-astra')
        self.assertEqual(self.pick('claude', models('claude-opus-6', 'claude-opus-5-6', claude_opus_6=dict(restriction='needs credits')))['complex'], 'claude-opus-5-6')
        self.assertEqual(self.pick('antigravity', models('gemini-4-neon-high', 'gemini-4-hydrogen-low'))['complex'], 'gemini-4-neon-high'); self.assertEqual(self.pick('antigravity', models('gemini-4-neon-high', 'gemini-4-hydrogen-low'))['reading'], 'gemini-4-hydrogen-low')
        for p in ('codex', 'claude', 'antigravity'): self.assertEqual(set(self.pick(p, models()).values()), {None})

    def test_what_is_chosen_is_also_allowed_to_be_sent(self):
        from peerless import routing
        entry = models('gpt-7-nova', 'gpt-6.3-astra', 'gpt-6.3-sol', gpt_7_nova=dict(top=True)); c = routing.plan('deep', dict(codex=entry), ['codex'], task='Review the architecture')['codex']; self.assertEqual((c['model'], c.get('blocked')), ('gpt-7-nova', None))
        routing.enforce('codex', c['model'], c['effort'], entry, 'Review the architecture', c['target_effort'], None, c['tier'])
        with self.assertRaises(routing.Refused): routing.enforce('codex', 'gpt-6.3-astra', 'high', entry, 'Review the architecture', 'high', None, 'complex')

    def test_a_slow_first_start_is_not_a_missing_program(self):
        from unittest.mock import patch
        from peerless import peers, registry
        with tempfile.TemporaryDirectory() as d:
            h = P(d).resolve(); slow = h / 'claude'; slow.write_text('#!/bin/sh\nsleep 7\necho "2.1.400 (Claude Code)"\n'); slow.chmod(0o755); state = h / 'state'; state.mkdir(mode=0o700)
            with patch.object(peers, 'binary', return_value=slow):
                self.assertEqual(registry.version('claude', h), '2.1.400')
                with patch.object(peers, 'START', 0.2): said = registry.read(state, providers=['claude'])['claude']['error']
                self.assertIn('did not answer in time', said); self.assertNotIn('absent', said)
            with patch.object(peers, 'binary', return_value=h / 'nothing'): self.assertIn('CLI absent', registry.read(state, providers=['claude'])['claude']['error'])

    def test_the_newest_claude_program_is_asked(self):
        from unittest.mock import patch
        from peerless import peers
        with tempfile.TemporaryDirectory() as d:
            h = P(d).resolve()
            def program(path): f = h / path; f.parent.mkdir(parents=True, exist_ok=True); f.write_text('#!/bin/sh\n'); f.chmod(0o755); return f
            app = 'Library/Application Support/Claude/claude-code'
            with patch.object(peers, 'HOME', h):
                self.assertIsNone(peers.newer_claude(None)); old = program('.local/share/claude/versions/2.1.352'); link = h / '.local/bin/claude'; link.parent.mkdir(parents=True); link.symlink_to(old); self.assertIsNone(peers.newer_claude(link))
                program(f'{app}/2.1.9/a/claude.app/Contents/MacOS/claude'); self.assertIsNone(peers.newer_claude(link)); new = program(f'{app}/2.1.358/b/claude.app/Contents/MacOS/claude'); program(f'{app}/predownload-version/c/claude.app/Contents/MacOS/claude')
                self.assertEqual(peers.newer_claude(link), new); self.assertEqual(peers.newer_claude(None), new)
                link.unlink(); link.symlink_to(program('.local/share/claude/versions/bundles/2.1.352@ab4e.17/claude.app/Contents/MacOS/claude')); self.assertEqual(peers.newer_claude(link), new)
                link.unlink(); link.symlink_to(program('.local/share/claude/versions/2.1.358')); self.assertIsNone(peers.newer_claude(link)); other = program('npm/bin/claude'); self.assertIsNone(peers.newer_claude(other))


class Doctor(unittest.TestCase):
    def test_doctor_runs_offline(self):
        from unittest.mock import patch
        from test_adaptive import catalog
        from peerless import cli, registry
        with patch.object(registry, 'read', return_value=catalog()):
            out = cli.doctor()
        self.assertEqual(set(out['clients']), {'codex', 'claude', 'antigravity'})
        from peerless import __version__
        self.assertIn(__version__, json.dumps(out))


if __name__ == '__main__':
    unittest.main()
