"""One table of observations and required outcomes, written independently of the reducer. Wrong reducers must fail it."""
import copy, itertools, json, random, unittest
from unittest.mock import patch
from peerless import decision as D

A, B, C = 'a' * 64, 'b' * 64, 'c' * 64
PAIR = ['codex', 'antigravity']


class Log(list):
    def add(self, kind, eid='', **d): self.append(dict(seq=len(self) + 1, id=eid or f'e{len(self)}', kind=kind, at=1000.0 + len(self), actor='claude', data=d)); return self
    def seen(self, i, path='app.py', scope='staged'): return self.add('scope.seen', identity=i, scope=scope, files={path: ['0', i[:40]]}, omitted=[])
    def ask(self, r, i, who=PAIR, **kw): return self.seen(i).add('review.requested', review=r, reviewers=list(who), identity=i, scope='staged', **kw)
    def answer(self, r, p, i, says='approve', findings=(), coverage='full', **kw): return self.add('review.answered', review=r, reviewer=p, identity=i, scope='staged', disposition=says, findings=list(findings), coverage=coverage, missing=kw.pop('missing', []), **kw)
    def fail(self, r, p, i, cause='timeout, uncertain completion'): return self.add('review.failed', review=r, reviewer=p, identity=i, scope='staged', cause=cause, certain=False)
    def end(self, r): return self.add('review.finished', review=r, state='complete')
    def test(self, i, outcome='passed', target='staged', environment='copy', required=True, covers=(), check='t'): return self.add('check.finished', check=check, name='tests', outcome=outcome, identity=i, target=target, environment=environment, required=required, covers=list(covers))
    def both(self, r, i, **kw): return self.ask(r, i).answer(r, 'codex', i, **kw).answer(r, 'antigravity', i).end(r)


def issue(i='F-1', severity='high', **kw): return dict(id=i, path='app.py', line=3, severity=severity, issue='accepts the deadline', test='', content=B[:40]) | kw
def now(i, state='ok', omitted=(), path='app.py'): return dict(state=state, scope='staged', identity=i, observed=2000.0, files={path: ['0', (i or '')[:40]]}, omitted=list(omitted))


class SetAside(unittest.TestCase):
    """A command that was only tried does not block for ever. It is recorded, shown, and a new run counts again."""
    def test_it_stops_counting_and_stays_visible(self):
        log = Log().both('r', A).test(A, 'failed'); self.assertEqual(D.decide(log, now(A))['decision'], 'changes_requested')
        log.add('check.set_aside', check='t', name='tests', reason='only a try'); d = D.decide(log, now(A))
        self.assertEqual(d['decision'], 'verified'); self.assertIn('tests was set aside by you: only a try', [r['text'] for r in d['reasons']])
        self.assertEqual(D.decide(log.test(A, 'failed'), now(A))['decision'], 'changes_requested')

    def test_a_saved_check_is_still_required(self):
        log = Log().both('r', A).test(A, 'failed').add('check.set_aside', check='t', name='tests', reason='no')
        self.assertEqual(D.decide(log, now(A), [dict(check='t', name='tests')])['decision'], 'incomplete')


class Confirmed(unittest.TestCase):
    """What counts as confirmed: a failing check, or two companies that said it separately about this very version."""
    def proof(self, log, at=A): return {k['id']: k['proof'] for k in D.decide(log, now(at))['findings']}
    def said(self, *rows, at=A):
        log = Log().ask('r', at)
        for p, fam, alone in rows: log.answer('r', p, at, 'changes', [issue(alone=alone)], family=fam)
        return log.end('r')

    def test_two_separate_reports_and_everything_that_is_not_that(self):
        both = (('codex', 'OpenAI', True), ('antigravity', 'Google', True))
        self.assertEqual(self.proof(self.said(*both)), {'F-1': 'two'})
        self.assertEqual(self.proof(self.said(both[0], ('antigravity', 'Google', False))), {'F-1': 'one'})          # agreed after reading the other
        self.assertEqual(self.proof(self.said(both[0], ('claude', 'OpenAI', True))), {'F-1': 'one'})          # the same company twice
        self.assertEqual(self.proof(self.said(both[0], ('local', 'adapter', True))), {'F-1': 'one'})          # nobody knows which model that is
        self.assertEqual(self.proof(self.said(*both), at=B), {'F-1': 'one'})          # about an earlier version

    def test_two_bugs_on_one_line_stay_two(self):
        from peerless.journal import match_finding
        first = dict(id='F-a', path='a.py', line=3, issue='Boundary comparison accepts expired tokens', anchor='x'); other = dict(path='a.py', line=3, issue='Timezone naive datetimes crash the parser', anchor='x'); same = dict(other, issue='The comparison accepts expired tokens at the boundary')
        self.assertEqual(match_finding(other, [first], None, [first])[0], ''); self.assertEqual(match_finding(same, [first], None, [first])[0], 'F-a'); self.assertEqual(match_finding(other, [first])[0], 'F-a')          # from an earlier round the line still helps

    def test_a_check_decides(self):
        one = lambda: self.said(('codex', 'OpenAI', True)); self.assertEqual(self.proof(one().test(A, 'failed', covers=['F-1'])), {'F-1': 'test'})
        both = self.said(('codex', 'OpenAI', True), ('antigravity', 'Google', True)); self.assertEqual(self.proof(both.test(A, 'passed', covers=['F-1'])), {'F-1': 'one'})          # two said so, and its check passes

    def test_confirmed_comes_first_and_a_serious_one_is_never_cut(self):
        from peerless import show
        log = Log().ask('r', A); log.answer('r', 'codex', A, 'changes', [issue(f'F-{i}', issue=f'problem {i}', line=i) for i in range(1, 10)], family='OpenAI').end('r').test(A, 'failed', covers=['F-9']); d = D.decide(log, now(A)); text = show.standing(d | dict(working_differs=[], progress=None), on=False, w=100)
        self.assertLess(text.index('Confirmed (1)'), text.index('Not confirmed yet (8)')); self.assertLess(text.index('F-9'), text.index('F-1')); self.assertTrue(all(f'F-{i}' in text for i in range(1, 10)), text)


# name -> (events, what is staged now, required decision, reason codes that must be present, codes that must be absent)
GONE = lambda s: dict(id='F-1', status=s, content=C[:40])
FOUND = Log().ask('r', A).answer('r', 'codex', A, 'changes', [issue()]).answer('r', 'antigravity', A).end('r')


def versions(*steps):
    """(identity, files, closure) per review by both. For issues whose fix is in another file."""
    e = Log()
    for n, (i, files, closures, found) in enumerate(steps): e.add('scope.seen', identity=i, scope='staged', files={k: ['0', v] for k, v in files.items()}, omitted=[]).add('review.requested', review=f'v{n}', reviewers=PAIR, identity=i, scope='staged').answer(f'v{n}', 'codex', i, 'changes' if found else 'approve', found).answer(f'v{n}', 'antigravity', i, closures=closures).end(f'v{n}')
    return e, dict(state='ok', scope='staged', identity=steps[-1][0], observed=2000.0, files={k: ['0', v] for k, v in steps[-1][1].items()}, omitted=[])


CALLER = dict(id='F-1', status='resolved', content='same')
UNDONE = versions((A, {'app.py': 'same', 'lib.py': 'bad'}, [], [issue(content='same')]), (B, {'app.py': 'same', 'lib.py': 'good'}, [CALLER], []), (C, {'app.py': 'same', 'lib.py': 'bad'}, [], []))
INTACT = versions((A, {'app.py': 'same', 'lib.py': 'bad', 'x.md': '1'}, [], [issue(content='same')]), (B, {'app.py': 'same', 'lib.py': 'good', 'x.md': '1'}, [CALLER], []), (C, {'app.py': 'same', 'lib.py': 'good', 'x.md': '2'}, [], []))
TABLE = {
    'local rules never replace the reviewers': (Log().ask('r', A, ['codex']).answer('r', 'codex', A).end('r').ask('s', B, ['local']).answer('s', 'local', B).end('s'), now(B), 'stale', {'reviewed_older_version'}, set()),
    'only local rules looked at it': (Log().ask('s', B, ['local']).answer('s', 'local', B).end('s'), now(B), 'incomplete', {'never_reviewed'}, set()),
    'one still sees the issue, another says solved': (Log(FOUND).both('s', B).ask('t', B, PAIR, focus=['F-1']).answer('t', 'codex', B, 'changes', closures=[GONE('persists')], focus=['F-1']).answer('t', 'antigravity', B, closures=[GONE('resolved')], focus=['F-1']).end('t'), now(B), 'changes_requested', {'finding_open'}, set()),
    'the same in the other order': (Log(FOUND).both('s', B).ask('t', B, PAIR, focus=['F-1']).answer('t', 'antigravity', B, closures=[GONE('resolved')], focus=['F-1']).answer('t', 'codex', B, 'changes', closures=[GONE('persists')], focus=['F-1']).end('t'), now(B), 'changes_requested', {'finding_open'}, set()),
    'a reviewer may change its own mind': (Log(FOUND).both('s', B).ask('t', B, PAIR, focus=['F-1']).answer('t', 'codex', B, 'changes', closures=[GONE('persists')], focus=['F-1']).end('t').ask('u', B, PAIR, focus=['F-1']).answer('u', 'codex', B, closures=[GONE('resolved')], focus=['F-1']).answer('u', 'antigravity', B, closures=[GONE('resolved')], focus=['F-1']).end('u'), now(B), 'verified', set(), {'finding_open'}),
    'the fix in another file was undone': (*UNDONE, 'incomplete', {'recheck_pending'}, set()),
    'the fix in another file is still there': (*INTACT, 'verified', set(), {'recheck_pending'}),
    'nothing asked': (Log().seen(A), now(A), 'incomplete', {'never_reviewed'}, set()),
    'both answered, check passed': (Log().both('r', C).test(C), now(C), 'verified', set(), set()),
    'both answered on B, tests pass on C': (Log().both('r', B).test(C), now(C), 'stale', {'reviewed_older_version'}, {'check_missing'}),
    'both on C, one material defect': (Log().ask('r', C).answer('r', 'codex', C, 'changes', [issue(content=C[:40])]).answer('r', 'antigravity', C).end('r'), now(C), 'changes_requested', {'finding_open'}, {'reviewer_missing', 'partial_evidence'}),
    'approval without the contract': (Log().ask('r', C).answer('r', 'codex', C, coverage='partial', missing=['contract.md: withheld']).answer('r', 'antigravity', C).end('r'), now(C), 'incomplete', {'partial_evidence'}, set()),
    'tests passed on other bytes': (Log().both('r', C).test(A, target='working'), now(C), 'incomplete', {'check_missing'}, set()),
    'fix proven, issue not closed': (Log().ask('r', B).answer('r', 'codex', B, 'changes', [issue()]).answer('r', 'antigravity', B).end('r').test(B, 'failed', covers=['F-1']).both('s', C).test(C, covers=['F-1']), now(C), 'incomplete', {'recheck_pending'}, {'finding_open'}),
    'issue closed by a reviewer': (Log().ask('r', B).answer('r', 'codex', B, 'changes', [issue()]).answer('r', 'antigravity', B).end('r').both('s', C, closures=[dict(id='F-1', status='resolved', content=C[:40])]), now(C), 'verified', set(), {'recheck_pending'}),
    'issue closed by the author of the fix': (Log().ask('r', B).answer('r', 'codex', B, 'changes', [issue()]).answer('r', 'antigravity', B).end('r').both('s', C, closures=[dict(id='F-1', status='resolved', content=C[:40])], authors=['codex']), now(C), 'incomplete', {'recheck_pending'}, set()),
    'issue comes back': (Log().ask('r', B).answer('r', 'codex', B, 'changes', [issue()]).answer('r', 'antigravity', B).both('s', C, closures=[dict(id='F-1', status='resolved', content=C[:40])]).ask('t', A).answer('t', 'codex', A, 'changes', [issue(content=A[:40])]).answer('t', 'antigravity', A), now(A), 'changes_requested', {'finding_open'}, set()),
    'answer after cancellation': (Log().ask('r', C).answer('r', 'codex', C).add('review.cancelled', review='r').answer('r', 'antigravity', C), now(C), 'incomplete', {'reviewer_missing', 'ignored_late_result'}, set()),
    'revoked answer': (Log().ask('r', C).answer('r', 'codex', C, eid='x').answer('r', 'antigravity', C).add('revoked', target='x'), now(C), 'incomplete', {'reviewer_missing'}, set()),
    'flaky required test': (Log().both('r', C).test(C, 'failed').test(C, 'passed'), now(C), 'incomplete', {'check_missing'}, {'check_failed'}),
    'required test could not run': (Log().both('r', C).test(C, 'error'), now(C), 'incomplete', {'check_missing'}, set()),
    'optional test could not run': (Log().both('r', C).test(C, 'error', required=False), now(C), 'verified', set(), {'check_missing'}),
    'test with other files mixed in': (Log().both('r', C).test(C, environment='mixed'), now(C), 'incomplete', {'check_missing'}, set()),
    'failing test beats two approvals': (Log().both('r', C).test(C, 'failed'), now(C), 'changes_requested', {'check_failed'}, set()),
    'unsigned report is advice': (Log().add('imported', identity=C, claims='approved by everyone'), now(C), 'incomplete', {'never_reviewed', 'unsigned_report'}, set()),
    'one reviewer still running': (Log().ask('r', C).answer('r', 'codex', C), now(C), 'incomplete', {'waiting'}, set()),
    'one timed out': (Log().ask('r', C).answer('r', 'codex', C).fail('r', 'antigravity', C).end('r'), now(C), 'incomplete', {'reviewer_missing'}, set()),
    'one on B, one on C': (Log().both('r', B).ask('s', C).answer('s', 'codex', C).fail('s', 'antigravity', C), now(C), 'incomplete', {'reviewed_older_version'}, {'reviewer_missing'}),
    'recheck by one does not replace two': (Log().ask('r', B).answer('r', 'codex', B, 'changes', [issue()]).answer('r', 'antigravity', B).seen(C).add('review.requested', review='s', reviewers=['codex'], identity=C, scope='staged', focus=['F-1']).answer('s', 'codex', C, focus=['F-1'], closures=[dict(id='F-1', status='resolved', content=C[:40])]), now(C), 'stale', {'reviewed_older_version'}, {'recheck_pending'}),
    'low severity does not block': (Log().ask('r', C).answer('r', 'codex', C, 'approve', [issue(severity='low', content=C[:40])]).answer('r', 'antigravity', C), now(C), 'verified', set(), {'finding_open'}),
    'asks for changes without details': (Log().ask('r', C).answer('r', 'codex', C, 'changes').answer('r', 'antigravity', C), now(C), 'changes_requested', {'reviewer_asks_for_changes'}, set()),
    'could not judge': (Log().ask('r', C).answer('r', 'codex', C, 'blocked').answer('r', 'antigravity', C), now(C), 'incomplete', {'reviewer_could_not_judge'}, set()),
    'part of the change was withheld': (Log().both('r', C), now(C, omitted=[dict(path='key.pem', reason='withheld')]), 'incomplete', {'not_covered'}, set()),
    'waived': (Log().both('r', B).add('waived', identity=C, reason='hotfix'), now(C), 'waived', {'reviewed_older_version'}, set()),
    'waiver for another version': (Log().both('r', B).add('waived', identity=B, reason='hotfix'), now(C), 'stale', {'reviewed_older_version'}, set()),
    'waiver is not needed': (Log().both('r', C).add('waived', identity=C, reason='hotfix'), now(C), 'verified', set(), set()),
    'rejected by the user': (Log().ask('r', C).answer('r', 'codex', C, 'approve', [issue(content=C[:40])]).answer('r', 'antigravity', C).add('finding.decided', id='F-1', decision='rejected', reason='by design'), now(C), 'verified', set(), {'finding_open'}),
    'two reports of one issue': (Log().ask('r', C).answer('r', 'codex', C, 'changes', [issue(content=C[:40])]).answer('r', 'antigravity', C, 'changes', [issue('F-2', content=C[:40])]).add('finding.linked', id='F-2', same_as='F-1'), now(C), 'changes_requested', {'finding_open'}, set()),
    'nothing staged': (Log().both('r', C), now(C, 'empty'), 'nothing_staged', {'nothing_staged'}, set()),
    'folder unreadable': (Log().both('r', C), now(None, 'unavailable') | dict(reason='not a repository'), 'unavailable', {'unavailable'}, set()),
    'other scope does not count': (Log().seen(C).add('review.requested', review='r', reviewers=PAIR, identity=C, scope='working').add('review.answered', review='r', reviewer='codex', identity=C, scope='working', disposition='approve', coverage='full', findings=[]), now(C), 'incomplete', {'never_reviewed'}, set()),
}


def misses(decide):
    """Names of table rows that this reducer gets wrong."""
    bad = []
    for name, (events, scope, want, has, lacks) in TABLE.items():
        try: d = decide(copy.deepcopy(list(events)), copy.deepcopy(scope))
        except Exception: bad.append(name); continue
        codes = {r['code'] for r in d['reasons']}
        if d['decision'] != want or not has <= codes or lacks & codes: bad.append(name)
    return bad


class Decisions(unittest.TestCase):
    def test_every_required_outcome(self):
        self.assertEqual(len(TABLE), 41)                                    # removing a row must be noticed
        for name, (events, scope, want, has, lacks) in TABLE.items():
            with self.subTest(name):
                d = D.decide(list(events), scope); codes = {r['code'] for r in d['reasons']}
                self.assertEqual(d['decision'], want, d['reasons']); self.assertLessEqual(has, codes); self.assertFalse(lacks & codes)
                self.assertEqual(d['exit'], D.EXIT[want]); self.assertEqual(d['exit'] == 0, want == 'verified')

    def test_order_of_storage_repeats_and_replay_change_nothing(self):
        for name, (events, scope, *_) in TABLE.items():
            with self.subTest(name):
                want = json.dumps(D.decide(list(events), scope), sort_keys=True); mixed = list(events) + [dict(e, seq=e['seq'] + 500) for e in events]; random.Random(7).shuffle(mixed)
                self.assertEqual(json.dumps(D.decide(mixed, scope), sort_keys=True), want)

    def test_an_interruption_never_looks_finished(self):
        for name in ('both answered, check passed', 'issue closed by a reviewer', 'optional test could not run'):
            events, scope = TABLE[name][:2]
            for n in range(len(events)):
                with self.subTest(name, n=n):
                    last = max((e['seq'] for e in events if e['kind'] == 'review.answered'), default=0)
                    if n < last: self.assertNotEqual(D.decide(list(events)[:n], scope)['decision'], 'verified')

    def test_a_neighbour_changes_nothing(self):
        events, scope = TABLE['both answered, check passed'][:2]; self.assertEqual(D.decide(list(events), scope), D.decide(list(events), copy.deepcopy(scope)))

    def test_unknown_future_events_are_ignored(self):
        events, scope = TABLE['both answered, check passed'][:2]; self.assertEqual(D.decide(list(events) + [dict(seq=99, id='z', kind='from.the.future', at=1, actor='x', data=dict(identity=None))], scope)['decision'], 'verified')

    def test_wrong_reducers_fail_the_table(self):
        real = D.decide; self.assertEqual(misses(real), [])
        def any_version(events, scope): return real([dict(e, data=dict(e['data'], identity=scope.get('identity')) if 'identity' in e['data'] else e['data']) for e in events], scope)
        def ignores_coverage(events, scope): return real([dict(e, data=dict(e['data'], coverage='full')) if e['kind'] == 'review.answered' else e for e in events], scope)
        def any_test_counts(events, scope): return real([dict(e, data=dict(e['data'], identity=scope.get('identity'), environment='copy')) if e['kind'] == 'check.finished' else e for e in events], scope)
        def silence_closes(events, scope): return dict(d := real(events, scope), reasons=(r := [x for x in d['reasons'] if x['code'] != 'recheck_pending']), decision='verified' if not r and d['decision'] == 'incomplete' else d['decision'])
        def majority(events, scope): d = real(events, scope); yes = sum(r.get('disposition') == 'approve' for r in d['reviewers']); return dict(d, decision='verified') if yes * 2 >= len(d['reviewers']) > 0 else d
        def revives(events, scope): return real([e for e in events if e['kind'] not in ('review.cancelled', 'revoked')], scope)
        def one_is_enough(events, scope): return real([e for e in events if e['kind'] != 'review.failed'] + [dict(e, id='p' + e['id'], data=dict(e['data'], reviewer=q)) for e in events if e['kind'] == 'review.answered' for q in PAIR], scope)
        def always_yes(events, scope): return dict(real(events, scope), decision='verified', reasons=[])
        def always_no(events, scope): return dict(real(events, scope), decision='incomplete')
        def no_waiver_mark(events, scope): d = real(events, scope); return dict(d, decision='verified') if d['decision'] == 'waived' else d
        for wrong in (any_version, ignores_coverage, any_test_counts, silence_closes, majority, revives, one_is_enough, always_yes, always_no, no_waiver_mark):
            with self.subTest(wrong.__name__): self.assertTrue(misses(wrong))



class Required(unittest.TestCase):
    def test_a_required_check_that_never_ran_is_missing(self):
        need = [dict(check='t', name='tests')]; e = Log().both('r', C); self.assertEqual(D.decide(e, now(C))['decision'], 'verified'); d = D.decide(e, now(C), need); self.assertEqual((d['decision'], [c['state'] for c in d['checks']]), ('incomplete', ['not run on this version'])); self.assertIn('check_missing', {r['code'] for r in d['reasons']})
        self.assertEqual(D.decide(Log(e).test(C), now(C), need)['decision'], 'verified'); revoked = Log(Log().both('r', C)).add('check.finished', 'run', check='t', name='tests', outcome='passed', identity=C, target='staged', environment='copy', required=True, covers=[]).add('revoked', target='run'); self.assertEqual(D.decide(revoked, now(C), need)['decision'], 'incomplete')


if __name__ == '__main__': unittest.main()
