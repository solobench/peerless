"""Cross-AI handoff and compact lifecycle views. Offline: no model calls."""
import json, tempfile, unittest
from pathlib import Path as P
from unittest.mock import patch
from test_adaptive import catalog
from test_lifecycle import marker
from peerless import lifecycle as life, registry, routing
from peerless.engine import Store


class Handoff(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.base = P(d.name).resolve()
        self.r = self.base / marker(); self.r.mkdir()
        (self.r / 'quote.py').write_text('def ok(age):\n    return age <= 5\n')
        self.s = Store(self.base / 'db')
        p = patch.object(registry, 'read', return_value=catalog()); p.start(); self.addCleanup(p.stop)

    def op(self, action, p='claude', **kw):
        return life.operate(self.s, self.r, p, action, **kw)

    def test_handoff_gives_paste_line_and_receiver_sees_card(self):
        self.op('open')
        out = self.op('handoff', provider='codex', task='Fix the boundary on quote.py line 2.', paths=['quote.py'])
        self.assertIn('Codex', out['next'])
        self.assertIn('Continue the Peerless handoff from claude', out['next'])
        self.assertEqual(life.intent('Continue the Peerless handoff from claude.'), 'recover')
        got = life.compact(self.op('recover', p='codex'))
        card = got['handoffs'][0]
        self.assertEqual(card['author'], 'claude')
        self.assertEqual(set(card['files']), {'quote.py'})
        self.assertEqual(len(card['files']['quote.py']), 12)

    def test_compact_is_much_smaller_and_keeps_stream(self):
        self.op('open')
        self.op('handoff', provider='antigravity', task='Review the boundary.', paths=['quote.py'])
        full = self.op('recover', p='antigravity')
        short = life.compact(full)
        self.assertEqual(short['stream'], full['binding']['stream'])
        self.assertNotIn('conversations', short)
        self.assertLess(len(json.dumps(short)), 0.6 * len(json.dumps(full)))

    def test_handoff_to_self_is_refused(self):
        self.op('open')
        with self.assertRaises(Exception):
            self.op('handoff', provider='claude', task='x', paths=['quote.py'])


class Usage(unittest.TestCase):
    def test_normalized_totals_count_claude_cache_fields(self):
        calls = [dict(provider='claude', usage=dict(input_tokens=3, cache_creation_input_tokens=5000,
                                                    cache_read_input_tokens=2000, output_tokens=300)),
                 dict(provider='codex', usage=dict(input_tokens=11000, cached_input_tokens=4000, output_tokens=200))]
        u = routing.usage(calls)
        self.assertEqual(u['claude']['normalized'], dict(input=7003, cache_read=2000, output=300))
        self.assertEqual(u['codex']['normalized'], dict(input=11000, cache_read=4000, output=200))


if __name__ == '__main__':
    unittest.main()
