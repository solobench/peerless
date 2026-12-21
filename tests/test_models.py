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
        self.assertEqual(got['codex']['reading'], 'gpt-6-luna')       # untouched keys keep defaults
        self.assertEqual(got['math'], 'sage')
        self.assertEqual((got['prefix'], got['gemini']['bounded']), ('gemini-5-', 'argon'))
        self.assertEqual(got['models']['codex'], 'gpt-7-nova')

    def test_bad_override_is_refused(self):
        for bad in ({'codex': {'complex': 'rm -rf /'}}, {'mistral': {}}, {'codex': {'huge': 'x'}}):
            with tempfile.TemporaryDirectory() as d:
                (P(d) / 'models.json').write_text(json.dumps(bad))
                code, err = probe(d)
            self.assertNotEqual(code, 0, bad)
            self.assertIn('models.json', err)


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
