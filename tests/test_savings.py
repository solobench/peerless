"""What was sent, next to the whole files. Low rather than high, and honest when nothing was saved."""
import json, os, subprocess, sys, time, unittest
from peerless import commands, decision, engine, savings, show
from test_staged import BAD, Repo


class Savings(Repo):
    def big(self, n=4000): self.f.write_text('# filler line that is never needed\n' * n + 'now <= expiry\n'); self.g('add', str(self.f))
    def review(self, status='ok', usage=None):
        q = self.s.start(self.r, 'claude', 'Review only what I staged', participation='both', launch=False)
        def ad(p, payload, n, *a): return dict(status=status, actual_model='x', estimated_input=500, usage=usage or {}), None
        engine.run(self.s, self.r, 'claude', q['job'], q['owner'], ad)
    def report(self, **kw): return savings.report(self.s, self.r, 'claude', **kw)
    def text(self, d): return savings.text(d, decision.name, show.wrap)

    def test_nothing_yet(self):
        d = self.report(); self.assertEqual((d['reviews'], d['percent_not_sent']), (0, 0)); self.assertIn('nothing to compare yet', self.text(d))

    def test_a_large_file(self):
        self.g('commit', '-q', '--allow-empty', '-m', 'x'); self.big(); full = savings.whole(self.r, self.s.settings(self.r)); self.review(usage=dict(input_tokens=700, output_tokens=5)); d = self.report()
        self.assertEqual(d['reviews'], 1); self.assertEqual(d['whole_file_tokens'], full * len(d['assistants'])); self.assertEqual(d['sent_tokens'], sum(r['sent_tokens'] for r in d['assistants'])); self.assertEqual(d['not_sent_tokens'], d['whole_file_tokens'] - d['sent_tokens']); self.assertGreater(d['percent_not_sent'], 50)
        self.assertIn('Estimates', self.text(d)); self.assertIn('not proof of an equally good review', ' '.join(self.text(d).split()))

    def test_a_small_file_saves_nothing_and_says_so(self):
        self.stage_bug(); self.review(); d = self.report(); self.assertEqual((d['not_sent_tokens'], d['percent_not_sent']), (0, 0)); self.assertGreater(d['more_than_files'], 0); self.assertIn('nothing. The changed files are small', self.text(d)); self.assertIn('not reported', self.text(d))

    def test_calls_that_never_started_and_old_reviews_do_not_count(self):
        self.stage_bug(); self.review(status='blocked: sign-in'); self.assertEqual(self.report()['reviews'], 0)
        self.f.write_bytes(BAD + b'# 2\n'); self.g('add', str(self.f)); self.review(); self.assertEqual(self.report()['reviews'], 1)
        with self.s.db() as db:
            for r in db.execute('SELECT id, data FROM jobs').fetchall(): j = json.loads(r[1]); j['created'] = time.time() - 40 * 86400; db.execute('UPDATE jobs SET data=? WHERE id=?', (json.dumps(j), r[0]))
        self.assertEqual((self.report()['reviews'], self.report(days=60)['reviews']), (0, 1))

    def test_the_reason_is_true(self):
        w = lambda tier, **k: savings.why('codex', dict(model='m', effort='medium', target_effort='medium') | k.pop('item', {}), dict(tier=tier), decision.name, **k)
        self.assertIn('in a fresh session', w('bounded', solo=True)); self.assertIn('you named it', w('bounded', named=True)); self.assertIn('not Claude', w('bounded', author='claude')); self.assertIn('high-impact', w('complex')); self.assertIn('(planned: high)', w('complex', item=dict(target_effort='high')))
        for tier in ('bounded', 'complex', 'reading'): self.assertNotIn('small change', w(tier))

    def test_the_preview_names_the_exact_size(self):
        self.stage_bug(); p = commands.plan_review(self.s, self.r, 'claude', ['codex', 'antigravity'], 'staged', commands.DEFAULT_TASK) | dict(confirm='x'); t = show.preview(p, on=False, w=80); self.assertIn('why: ', t); self.assertIn('nothing is saved this time', ' '.join(t.split())); self.assertEqual(p['whole_file_tokens'], savings.whole(self.r, self.s.settings(self.r)))

    def test_the_size_in_the_preview_is_the_size_that_is_sent(self):
        from unittest.mock import patch
        from peerless import peers, registry
        self.stage_bug(); task = commands.DEFAULT_TASK + ' It is meant to close invitations at the deadline.'; p = commands.plan_review(self.s, self.r, 'claude', ['codex', 'antigravity'], 'staged', task); sent = []
        q = self.s.start(self.r, 'claude', task, scope='staged', mode='standard', participation='both', launch=False, memory='none')
        def ad(p_, payload, n, c, *a): sent.append(savings.tokens(peers.prompt(payload, n, c))) if n == 1 else None; return dict(status='ok', actual_model='x'), None
        engine.run(self.s, self.r, 'claude', q['job'], q['owner'], ad); said = [r['tokens'] for r in p['reviewers']]
        self.assertTrue(sent); self.assertLessEqual(abs(max(sent) - max(said)), 12, (sent, said))

    def test_the_command_works_as_it_is_written_everywhere(self):
        env = os.environ | dict(PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(savings.__file__))), PEERLESS_STATE=str(self.s.state if hasattr(self.s, 'state') else self.t / 'state'))
        for words in ([], ['--days', '7'], ['--json'], ['.'], [str(self.r)]):
            r = subprocess.run([sys.executable, '-B', '-c', 'from peerless.cli import run_cli; run_cli()', 'savings', *words], cwd=self.r, capture_output=True, text=True, env=env); self.assertEqual((r.returncode, r.stderr), (0, ''), words); self.assertTrue(r.stdout.strip())

    def test_forget_also_deletes_what_a_preview_noted(self):
        self.stage_bug(); commands.plan_review(self.s, self.r, 'claude', ['codex'], 'staged', commands.DEFAULT_TASK); count = lambda: self.s_rows()
        self.assertGreater(count(), 0); self.s.history(self.r, 'claude', 'forget'); self.assertEqual(count(), 0)
    def s_rows(self):
        with self.s.db() as db: return db.execute('SELECT COUNT(*) FROM symbols').fetchone()[0]


if __name__ == '__main__': unittest.main()
