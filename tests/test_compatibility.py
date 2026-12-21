"""Behaviour that must survive every change: routes, refusals, cut-off replies, freshness and honest states. No model calls."""
import json, os, subprocess, tempfile, unittest
from pathlib import Path as P
from unittest.mock import patch
from test_adaptive import catalog
from peerless import engine, peers, registry
from peerless.engine import Store, run
from peerless.evidence import PROVIDERS, Refused, digest, pack
from peerless.fixtures import TASK, fake, seed


class Compatibility(unittest.TestCase):
    def setUp(self):
        p = patch.object(registry, 'read', return_value=catalog()); p.start(); self.addCleanup(p.stop)
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.t = P(d.name).resolve(); self.r = seed(self.t / 'app'); self.s = Store(self.t / 'state')

    def review(self, caller='claude', adapter=fake, task=TASK, **kw):
        sent = []
        def spy(p, payload, phase, *rest): sent.append((p, phase, json.loads(json.dumps(payload)))); return adapter(p, payload, phase, *rest)
        q = self.s.start(self.r, caller, task, '', scope='project', launch=False, **kw)
        if 'owner' in q: run(self.s, self.r, caller, q['job'], q['owner'], spy)
        return self.s.view(self.r, caller, q['job'], 'detail'), sent, q

    def test_all_six_directions_and_never_the_host(self):
        for caller in PROVIDERS:
            for peer in [p for p in PROVIDERS if p != caller]:
                with self.subTest(f'{caller} asks {peer}'):
                    j, sent, _ = self.review(caller, peer=peer, task='Review the boundary'); self.assertEqual({p for p, *_ in sent}, {peer}); self.assertEqual(j['state'], 'complete')
            with self.subTest(f'{caller} asks both'):
                _, sent, _ = self.review(caller, participation='both', task='Review the boundary'); self.assertEqual({p for p, *_ in sent}, set(PROVIDERS) - {caller})
            with self.subTest(f'{caller} cannot ask itself as a peer'):
                try: _, sent, _ = self.review(caller, peer=caller, task='Review the boundary')
                except Refused: sent = []
                self.assertNotIn(caller, {p for p, *_ in sent})

    def test_a_rejected_model_is_reported_and_not_swapped_silently(self):
        self.assertTrue(peers.classify('model gpt-x is not supported').startswith('blocked'))
        def rejected(p, payload, n, *a):
            if p == 'codex': return dict(status=peers.classify('unsupported model'), provider=p, round=n), None
            return fake(p, payload, n, *a)
        j, sent, _ = self.review(adapter=rejected, participation='both')
        self.assertEqual(j['state'], 'partial'); self.assertTrue(j['health']['codex'].startswith('blocked')); self.assertIn('codex', json.dumps(j['missing']) + json.dumps(j['notices']))

    def test_a_reply_cut_off_anywhere_is_never_accepted(self):
        _, reply = fake('codex', dict(nonce='n1', evidence=dict(excerpts=[dict(lines=['3 x <= 5'])])), 1, {}, None, None, None); raw = json.dumps(reply)
        self.assertEqual(peers.validate(raw, 'n1', 1)['verdict'], 'reviewed')                             # control: the whole reply is fine
        for cut in range(1, len(raw), max(1, len(raw) // 40)):
            with self.subTest(cut), self.assertRaises(Exception): peers.validate(raw[:cut], 'n1', 1)
        def short(p, payload, n, *a): return (dict(status='malformed or wrong nonce', provider=p, round=n), None) if p == 'codex' else fake(p, payload, n, *a)
        self.assertEqual(self.review(adapter=short, participation='both')[0]['state'], 'partial')

    def test_a_dependency_change_under_the_same_commit_makes_a_result_stale(self):
        head = lambda: subprocess.run(['/usr/bin/git', 'rev-parse', 'HEAD'], cwd=self.r, capture_output=True, text=True).stdout
        j, _, q = self.review(participation='both', task='Review the boundary'); before = head(); self.assertEqual(self.s.view(self.r, 'claude', q['job'])['state'], 'complete')
        (self.r / 'quote.py').write_text('def accept(age):\n    return age < 5\n'); self.assertEqual(head(), before)
        self.assertEqual(self.s.view(self.r, 'claude', q['job'])['state'], 'stale')
        again, sent, _ = self.review(participation='both', task='Review the boundary'); self.assertNotEqual(again['snapshot'], j['snapshot']); self.assertIn('age < 5', json.dumps(sent))

    def test_the_same_request_is_delivered_once_until_something_changes(self):
        _, sent, q = self.review(participation='both', task='Review the boundary', request_id='one'); self.assertTrue(sent)
        _, sent, again = self.review(participation='both', task='Review the boundary', request_id='one'); self.assertEqual((sent, again['job'], again['reused']), ([], q['job'], True))
        (self.r / 'quote.py').write_text('def accept(age):\n    return age < 5\n')
        _, sent, new = self.review(participation='both', task='Review the boundary', request_id='one'); self.assertNotEqual(new['job'], q['job']); self.assertTrue(sent)

    def test_different_packets_from_one_snapshot_never_share_a_cached_reading(self):
        from peerless import memory
        m = dict(project='p'); choice = dict(model='m', version='1', effort='low')
        key = lambda packet, **kw: memory.fact_key(m | kw, 'codex', choice, 'task', 'policy', packet, 'auth')
        a, b = dict(excerpts=[dict(path='a.py', lines=['1 x'])]), dict(excerpts=[dict(path='a.py', lines=['1 x', '2 y'])])
        self.assertNotEqual(key(a), key(b)); self.assertNotEqual(key(a), key(a, project='q')); self.assertEqual(key(a), key(json.loads(json.dumps(a))))

    def test_transport_coverage_freshness_and_verdict_stay_separate(self):
        def half(p, payload, n, *a): return (dict(status='timeout, uncertain completion', provider=p, round=n), None) if p == 'codex' else fake(p, payload, n, *a)
        j, _, q = self.review(adapter=half, participation='both')
        self.assertEqual(j['state'], 'partial'); self.assertTrue(j['health']['codex'].startswith('timeout')); self.assertEqual(j['health']['antigravity'], 'ok')
        self.assertTrue(j['findings'], 'a useful partial answer is kept'); self.assertIn('snapshot', j)
        (self.r / 'quote.py').write_text('changed = 1\n'); self.assertEqual(self.s.view(self.r, 'claude', q['job'])['state'], 'stale')

    def test_the_stale_episode_regression(self):
        """Synthetic copy of the old failure: an archived brief, a current one, a replaced render and a changed dependency."""
        from peerless import live_evidence as live
        root = self.t / 'studio'; old = root / 'archive' / 'ep11'; new = root / 'episodes' / 'ep11'
        for d in (old, new): d.mkdir(parents=True)
        (old / 'brief.md').write_text('# Brief\nThe lamp is RED-ARCHIVED.\n'); (new / 'brief.md').write_text('# Brief\nThe lamp is GREEN-CURRENT.\n')
        (new / 'scene.py').write_text('LAMP = "green"\n'); (new / 'render.mp4').write_bytes(b'not a real film'); s = Store(self.t / 'studio-state'); sent = []
        def look(p, payload, n, c, *a):
            sent.append(json.dumps(payload)); return dict(provider=p, status='ok', images=[]), peers.SHAPE | dict(nonce=payload['nonce'], verdict='text checked', findings=[], requests=[], stance='initial' if n == 1 else 'uphold')
        def ask(paths, **kw):
            q = s.start(root, 'claude', 'Independent review of the episode', '', scope='project', paths=paths, launch=False, participation='both', **kw)
            if 'owner' in q: run(s, root, 'claude', q['job'], q['owner'], look)
            return s.view(root, 'claude', q['job'], 'detail'), q
        j, q = ask(['episodes/ep11/brief.md', 'episodes/ep11/scene.py']); text = ''.join(sent)
        self.assertIn('GREEN-CURRENT', text); self.assertNotIn('RED-ARCHIVED', text); self.assertEqual(j['state'], 'complete')
        (new / 'scene.py').write_text('LAMP = "blue"\n'); self.assertEqual(s.view(root, 'claude', q['job'])['state'], 'stale')
        sent.clear(); j, _ = ask(['episodes/ep11/brief.md', 'episodes/ep11/render.mp4'])                  # a whole film is not reviewable evidence
        self.assertNotEqual(j['state'], 'complete'); self.assertEqual(j['calls'], [])


if __name__ == '__main__': unittest.main()
