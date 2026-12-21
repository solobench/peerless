"""What changed between review rounds, checked against a table. Deliberately wrong versions must fail it."""
import unittest
from unittest.mock import patch
from peerless import decision as D, progress as P, show
from test_decision import A, B, C, Log, issue, now


def gone(i='F-1', status='resolved', **kw): return dict(id=i, status=status, content=C[:40]) | kw
def first(i=A): return Log().ask('r1', i).answer('r1', 'codex', i, 'changes', [issue()]).answer('r1', 'antigravity', i).end('r1')


# name -> (events, what is staged now, buckets of the last round, stop code)
TABLE = {
    'one round has nothing to compare': (first(), now(A), dict(new=['F-1']), None),
    'still reported': (first().ask('r2', B).answer('r2', 'codex', B, 'changes', [issue()]).answer('r2', 'antigravity', B).end('r2'), now(B), dict(persisting=['F-1']), None),
    'not mentioned is not solved': (first().both('r2', B), now(B), dict(unassessed=['F-1']), None),
    'closed by someone else': (first().ask('r2', B).answer('r2', 'antigravity', B, closures=[gone()]).end('r2'), now(B), dict(closed=['F-1']), None),
    'closed only by the author of the fix': (first().ask('r2', B).answer('r2', 'codex', B, closures=[gone()], authors=['codex']).end('r2'), now(B), dict(author_only=['F-1']), None),
    'one says gone, one says still there': (first().ask('r2', B).answer('r2', 'codex', B, 'changes', closures=[gone(status='persists')]).answer('r2', 'antigravity', B, closures=[gone()]).end('r2'), now(B), dict(disputed=['F-1']), 'disputed'),
    'comes back': (first().ask('r2', B).answer('r2', 'antigravity', B, closures=[gone()]).end('r2').ask('r3', C).answer('r3', 'codex', C, 'changes', [issue()]).end('r3'), now(C), dict(reopened=['F-1']), None),
    'comes back twice': (first().ask('r2', B).answer('r2', 'antigravity', B, closures=[gone()]).ask('r3', A).answer('r3', 'codex', A, 'changes', [issue()]).ask('r4', B).answer('r4', 'antigravity', B, closures=[gone()]).ask('r5', C).answer('r5', 'codex', C, 'changes', [issue()]), now(C), dict(reopened=['F-1']), 'back_and_forth'),
    'same version, same answers': (first().ask('r2', A).answer('r2', 'codex', A, 'changes', [issue()]).answer('r2', 'antigravity', A).end('r2'), now(A), dict(persisting=['F-1']), 'repeating'),
    'same version, new problem found': (first().ask('r2', A).answer('r2', 'codex', A, 'changes', [issue(), issue('F-2')]).answer('r2', 'antigravity', A).end('r2'), now(A), dict(new=['F-2'], persisting=['F-1']), None),
    'same version, someone new answered': (Log().ask('r1', A, ['codex']).answer('r1', 'codex', A, 'changes', [issue()]).ask('r2', A, ['antigravity']).answer('r2', 'antigravity', A, 'changes', [issue()]), now(A), dict(persisting=['F-1']), None),
    'the same evidence is missing twice': (Log().ask('r1', A).answer('r1', 'codex', A, coverage='partial', missing=['contract.md: withheld']).ask('r2', A).answer('r2', 'codex', A, coverage='partial', missing=['contract.md: withheld']), now(A), {}, 'missing_evidence'),
    'the same evidence is missing, but a new problem was found': (Log().ask('r1', A).answer('r1', 'codex', A, coverage='partial', missing=['contract.md: withheld']).ask('r2', A).answer('r2', 'codex', A, 'changes', [issue()], coverage='partial', missing=['contract.md: withheld']), now(A), dict(new=['F-1']), None),
    'the missing part arrived': (Log().ask('r1', A).answer('r1', 'codex', A, 'changes', [issue()], coverage='partial', missing=['contract.md: withheld']).ask('r2', A).answer('r2', 'codex', A, 'changes', [issue()]), now(A), dict(persisting=['F-1']), None),
    'an answer about another version counts for nothing': (first().ask('r2', B).answer('r2', 'antigravity', A, closures=[gone()]).end('r2'), now(B), dict(new=['F-1']), None),
    'joined issues count once': (first().ask('r2', B).answer('r2', 'antigravity', B, 'changes', [issue('F-9')]).end('r2').add('finding.linked', id='F-9', same_as='F-1'), now(B), dict(persisting=['F-1']), None),
    'a round without any answer is no round': (first().ask('r2', B).fail('r2', 'codex', B).fail('r2', 'antigravity', B).end('r2'), now(B), dict(new=['F-1']), None),
}


def buckets(events, scope):
    d = D.decide(events, scope); p = P.progress(events, d); r = p['rounds'][-1]; return {k: r[k] for k in P.WORDS if r[k]}, (p['stop'] or {}).get('code'), p, d


class Rounds(unittest.TestCase):
    def test_table(self):
        for name, (events, scope, want, stop) in TABLE.items():
            with self.subTest(name): got = buckets(events, scope); self.assertEqual(got[:2], (want, stop))

    def test_wrong_versions_are_caught(self):
        real = P.rounds
        def silence_is_solved(e, side='staged'):
            rows, back = real(e, side)
            for r in rows: r['closed'] += r['unassessed']; r['unassessed'] = []
            return rows, back
        def author_may_close(e, side='staged'):
            rows, back = real(e, side)
            for r in rows: r['closed'] += r['author_only']; r['author_only'] = []
            return rows, back
        def majority_wins(e, side='staged'):
            rows, back = real(e, side)
            for r in rows: r['closed'] += r['disputed']; r['disputed'] = []
            return rows, back
        for wrong in (silence_is_solved, author_may_close, majority_wins):
            with self.subTest(wrong.__name__), patch.object(P, 'rounds', wrong): self.assertTrue(any(buckets(e, s)[:2] != (w, c) for e, s, w, c in TABLE.values()))
        with patch.object(P, 'stop', lambda *a: None): self.assertTrue(any(buckets(e, s)[1] != c for e, s, w, c in TABLE.values()))

    def test_gaps_are_named_and_never_hidden(self):
        e = first().ask('r2', B).answer('r2', 'codex', B, 'changes', [issue()]).fail('r2', 'antigravity', B).end('r2'); p = buckets(e, now(B))[2]
        self.assertFalse(p['rounds'][-1]['comparable']); self.assertIn('Gemini did not answer', P.line(p)); self.assertIn('Not fully comparable', P.line(p))
        e = first().ask('r2', B, ['antigravity'], focus=['F-1']).answer('r2', 'antigravity', B, closures=[gone()]).end('r2'); self.assertIn('only F-1 was asked about', P.line(buckets(e, now(B))[2]))

    def test_five_rounds_then_a_person_decides(self):
        e = Log()
        for n in range(5): e.ask(f'r{n}', str(n) * 64).answer(f'r{n}', 'codex', str(n) * 64, 'changes', [issue(f'F-{n}')]).answer(f'r{n}', 'antigravity', str(n) * 64).end(f'r{n}')
        _, code, p, d = buckets(e, now('4' * 64)); self.assertEqual(code, 'round_limit'); self.assertIn('--anyway', P.enough(p, d, ['codex']))
        _, code, _, _ = buckets(Log(e[:-5]), now('3' * 64)); self.assertIsNone(code)

    def test_finished_changes_do_not_count_against_the_next_one(self):
        e = Log()
        for n in range(7): e.both(f'r{n}', str(n) * 64)
        e.ask('x', A).answer('x', 'codex', A, 'changes', [issue()]).answer('x', 'antigravity', A).end('x'); self.assertIsNone(buckets(e, now(A))[1])

    def test_someone_new_may_always_be_asked_on_the_same_version(self):
        for name in ('the same evidence is missing twice', 'one says gone, one says still there', 'same version, same answers'):
            events, scope, _, _ = TABLE[name]; _, _, p, d = buckets(events, scope); self.assertEqual(P.enough(p, d, ['claude']), '', name); self.assertTrue(P.enough(p, d, ['codex']), name)

    def test_new_code_or_a_new_reviewer_is_a_reason_to_go_on(self):
        events, scope, _, _ = TABLE['same version, same answers']; _, _, p, d = buckets(events, scope)
        self.assertIn('repeated earlier answers', P.enough(p, d, ['codex'])); self.assertEqual(P.enough(p, d, ['claude']), '')
        self.assertIsNone(buckets(events, now(B))[1])                                   # the code changed since

    def test_finished_work_needs_no_advice(self):
        e = first().ask('r2', C).answer('r2', 'codex', C, closures=[gone()]).answer('r2', 'antigravity', C).end('r2').test(C); _, code, p, d = buckets(e, now(C)); self.assertEqual((d['decision'], code), ('verified', None))

    def test_the_person_sees_it(self):
        events, scope, _, _ = TABLE['comes back twice']; events = Log(events).end('r5'); d = D.decide(events, scope); d |= dict(progress=P.progress(events, d), changes=[], working_differs=[]); text = ' '.join(show.standing(d, on=False, w=90).split())
        for part in ('Round 5', 'came back', 'peerless settle F-1'): self.assertIn(part, text)
        self.assertIn('Last round came back', ' '.join(show.findings(d, on=False, w=90).split()))


if __name__ == '__main__': unittest.main()
