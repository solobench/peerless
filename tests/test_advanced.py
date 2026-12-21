"""Branches, settling by test, combined fixes, previews, pictures, receipts and adapters. Offline, synthetic projects."""
import json, os, shutil, subprocess, sys, threading, time, unittest
from pathlib import Path as P
from unittest.mock import patch
from peerless import adapters, builds, checks, decision, evidence, experiments, options, pixels, ready, receipt, staged, track
from peerless.evidence import Refused, config
from peerless.journal import Journal
from test_work import Work

PY = f'"{sys.executable}"'
CODE = 'def is_open(now, expiry):\n    return {}\n'


class Lab(Work):
    """invites.py has the deadline bug staged. check_a covers ordinary cases, check_b the exact deadline."""
    def setUp(self):
        super().setUp(); self.py = self.r / 'invites.py'; self.py.write_text(CODE.format('now < expiry')); (self.r / 'check_a.py').write_text('from invites import is_open\nassert is_open(9, 10) and not is_open(11, 10)\n'); (self.r / 'check_b.py').write_text('from invites import is_open\nassert not is_open(10, 10), "open at the deadline"\n'); self.g('add', '.'); self.g('commit', '-qm', 'base'); self.py.write_text(CODE.format('now <= expiry')); self.g('add', '.')
        self.a, self.b = f'{PY} check_a.py', f'{PY} check_b.py'; self.project = Journal(self.s, self.r).project

    def report(self, who='codex', **kw):
        bad = dict(path='invites.py', line=2, severity='high', kind='source', issue='still open exactly at the deadline', evidence='<=', impact='x', fix='<', test='is_open(10, 10) is False') | kw
        self.job(lambda p, x, n, c: self.reply(x, n, findings=[bad] if p == who else [], disposition='changes' if p == who else 'approve'), task='Review only what I staged', participation='both'); return track.standing(self.s, self.r)['findings'][0]['id']

    def branch(self, name, expression, **kw): m = experiments.branch(self.s, self.r, 'claude', name, **kw); (builds.home(self.s, self.project, m['id']) / 'work/invites.py').write_text(CODE.format(expression)); return m['id']


class Branches(Lab):
    def test_only_the_exact_case_tells_two_fixes_apart(self):
        good, half = self.branch('strict', 'now < expiry'), self.branch('negated', 'not now > expiry'); d = experiments.compare(self.s, self.r, 'claude', [good, half], [self.a, self.b]); out = {r['id']: [c['outcome'] for c in r['checks']] for r in d['rows']}
        self.assertEqual(out, {'unchanged': ['passed', 'failed'], good: ['passed', 'passed'], half: ['passed', 'failed']}); self.assertEqual(d['told_apart_by'], [self.b]); self.assertEqual(d['model_calls'], 0); self.assertTrue(builds.home(self.s, self.project, half).exists())          # the losing one is kept
        self.assertEqual(experiments.compare(self.s, self.r, 'claude', [good, half], [self.a])['told_apart_by'], []); self.assertEqual(self.py.read_text(), CODE.format('now <= expiry'))

    def test_an_earlier_version_is_rebuilt_exactly_or_refused(self):
        self.report(); self.py.write_text(CODE.format('now < expiry') + '# fixed\n'); self.g('add', '.'); m = experiments.branch(self.s, self.r, 'claude', 'old', letter='A'); self.assertEqual((builds.home(self.s, self.project, m['id']) / 'base/invites.py').read_text(), CODE.format('now <= expiry'))
        with self.assertRaisesRegex(Refused, 'no version'): experiments.branch(self.s, self.r, 'claude', 'x', letter='Q')
        self.g('commit', '-qm', 'moved on')
        with self.assertRaisesRegex(Refused, 'cannot be rebuilt'): experiments.branch(self.s, self.r, 'claude', 'x', letter='A')
        Journal(self.s, self.r).forget()
        with self.assertRaises(Refused): experiments.branch(self.s, self.r, 'claude', 'x', letter='A')

    def test_one_alternative_is_compared_with_the_unchanged_version(self):
        p = self.t / 'p.patch'; p.write_text('--- a/invites.py\n+++ b/invites.py\n@@ -1,2 +1,2 @@\n def is_open(now, expiry):\n-    return now <= expiry\n+    return now < expiry\n'); good = experiments.branch(self.s, self.r, 'claude', 'good', patch=str(p))['id']
        d = experiments.compare(self.s, self.r, 'claude', [good], [self.a]); self.assertEqual([r['id'] for r in d['rows']], ['unchanged', good]); self.assertEqual(d['told_apart_by'], [self.a] if d['rows'][0]['checks'][0]['outcome'] != d['rows'][1]['checks'][0]['outcome'] else [])
        self.assertNotEqual(d['rows'][0]['checks'][0]['outcome'], 'error'); same = experiments.compare(self.s, self.r, 'claude', [good], ['true']); self.assertEqual(same['told_apart_by'], [])
        with self.assertRaisesRegex(Refused, 'at least one'): experiments.compare(self.s, self.r, 'claude', [], [self.a])

    def test_long_commands_that_differ_only_at_the_end_are_not_mixed_up(self):
        p = self.t / 'p.patch'; p.write_text('--- a/invites.py\n+++ b/invites.py\n@@ -1,2 +1,2 @@\n def is_open(now, expiry):\n-    return now <= expiry\n+    return now < expiry\n'); good = experiments.branch(self.s, self.r, 'claude', 'good', patch=str(p))['id']
        same = 'true ' + 'x' * 90 + ' && true'; told = 'true ' + 'x' * 90 + " && grep -q 'now < expiry' invites.py"; self.assertEqual(same[:80], told[:80])
        for order in ([same, told], [told, same]): self.assertEqual(experiments.compare(self.s, self.r, 'claude', [good], order)['told_apart_by'], [told])

    def test_patches_and_unfair_comparisons(self):
        p = self.t / 'p.patch'; p.write_text('--- a/invites.py\n+++ b/invites.py\n@@ -1,2 +1,2 @@\n def is_open(now, expiry):\n-    return now <= expiry\n+    return now < expiry\n'); m = experiments.branch(self.s, self.r, 'claude', 'patched', patch=str(p)); self.assertEqual([x['path'] for x in m['changes']], ['invites.py'])
        p.write_text('--- a/../x\n+++ b/../x\n@@ -0,0 +1 @@\n+x\n')
        with self.assertRaisesRegex(Refused, 'leaves this folder'): experiments.branch(self.s, self.r, 'claude', 'bad', patch=str(p))
        self.py.write_text(CODE.format('True')); other = self.branch('later', 'False')
        with self.assertRaisesRegex(Refused, 'different versions'): experiments.compare(self.s, self.r, 'claude', [m['id'], other], [self.a])


class Settling(Lab):
    def test_a_correct_minority_is_confirmed_by_evidence(self):
        i = self.report(); good = self.branch('fix', 'now < expiry', side='staged'); d = experiments.settle(self.s, self.r, 'claude', i, self.b, others=[good]); self.assertEqual((d['result'], d['correct_minority']), ('claim confirmed', ['codex'])); self.assertEqual(track.standing(self.s, self.r)['findings'][0]['reproduces'], 'yes, its check fails')

    def test_an_irrelevant_test_settles_nothing(self):
        i = self.report(); good = self.branch('fix', 'now < expiry', side='staged'); d = experiments.settle(self.s, self.r, 'claude', i, self.a, others=[good]); self.assertEqual(d['result'], 'not settled'); self.assertIn('does not tell', d['why']); self.assertEqual(track.standing(self.s, self.r)['findings'][0]['reproduces'], 'no check is linked to it')
        self.assertEqual(experiments.settle(self.s, self.r, 'claude', i, 'no-such-program')['result'], 'not settled')

    def test_taste_goes_to_the_user(self):
        i = self.report(severity='low', kind='preference', test='', issue='a longer name would be nicer'); d = experiments.settle(self.s, self.r, 'claude', i, 'true'); self.assertEqual(d['result'], 'your decision'); self.assertIn('matter of taste', d['for_you'])

    def test_a_kept_test_arrives_as_a_candidate_only(self):
        i = self.report(); t = self.t / 'deadline_test.py'; t.write_text('from invites import is_open\nassert not is_open(10, 10)\n'); d = experiments.settle(self.s, self.r, 'claude', i, f'{PY} deadline_test.py', test=str(t)); self.assertEqual(d['result'], 'claim reproduced'); m = experiments.keep_test(self.s, self.r, 'claude', i, str(t), 'tests/deadline_test.py'); self.assertFalse((self.r / 'tests').exists())
        with self.assertRaisesRegex(Refused, 'not ready'): builds.integrate(self.s, self.r, 'claude', builds.meta(self.s, self.project, m['id']) | dict(changes=[dict(path='tests/deadline_test.py', change='added')]))


class CombinedFixes(Lab):
    def setUp(self):
        super().setUp(); (self.r / 'size.py').write_text('LIMIT = 4\n'); (self.r / 'load.py').write_text('COUNT = 2\n'); (self.r / 'name.py').write_text('NAME = "a"\n'); (self.r / 'both.py').write_text('from size import LIMIT\nfrom load import COUNT\nassert LIMIT * COUNT <= 16, "too much together"\n'); self.g('add', '.'); self.g('commit', '-qm', 'parts'); self.c = f'{PY} both.py'

    def made(self, *edits): return [self.produce(m, [dict(path=p, action='write', old='', new=t)])['id'] for m, (p, t) in zip([builds.create(self.s, self.r, 'claude', 'change ' + p, ['codex'], [p], 'working', [self.c])[0] for p, _ in edits], edits)]

    def test_good_alone_and_bad_together_names_the_pair(self):
        a, b, c = self.made(('size.py', 'LIMIT = 8\n'), ('load.py', 'COUNT = 4\n'), ('name.py', 'NAME = "b"\n')); d = experiments.combine(self.s, self.r, 'claude', [a, b, c], [self.c]); self.assertEqual(d['state'], 'fails together'); self.assertEqual(set(d['interacting']), {a, b}); self.assertTrue(all(x['outcome'] == 'passed' for xs in d['alone'].values() for x in xs))
        m = builds.meta(self.s, self.project, d['build']); self.assertNotEqual(builds.standing(self.s, self.r, 'claude', m)['decision'], 'verified'); self.assertEqual((self.r / 'size.py').read_text(), 'LIMIT = 4\n')
        with self.assertRaises(Refused): builds.integrate(self.s, self.r, 'claude', m)

    def test_independent_fixes_combine_and_still_need_an_inspection(self):
        a, c = self.made(('size.py', 'LIMIT = 8\n'), ('name.py', 'NAME = "b"\n')); d = experiments.combine(self.s, self.r, 'claude', [a, c], [self.c]); self.assertEqual(d['state'], 'works together'); m = builds.meta(self.s, self.project, d['build']); self.assertEqual(builds.standing(self.s, self.r, 'claude', m)['decision'], 'incomplete'); self.inspect(m); self.assertEqual(builds.standing(self.s, self.r, 'claude', m)['decision'], 'verified')

    def test_the_same_line_twice_is_a_conflict(self):
        a, b = self.made(('size.py', 'LIMIT = 5\n'), ('size.py', 'LIMIT = 6\n')); self.assertEqual(experiments.combine(self.s, self.r, 'claude', [a, b], [self.c])['files'], ['size.py'])

    def test_the_queue_keeps_connected_files_together(self):
        for p in ('size.py', 'name.py', 'both.py'): f = self.r / p; f.write_text(f.read_text() + '# touched\n')
        self.g('add', '.'); bad = lambda p, w: dict(path=p, line=1, severity='high', kind='source', issue=w, evidence='x', impact='x', fix='x', test='x'); self.job(lambda p, x, n, c: self.reply(x, n, findings=[bad('size.py', 'limit too low'), bad('both.py', 'wrong sum'), bad('name.py', 'bad label')] if p == 'codex' else [], disposition='changes' if p == 'codex' else 'approve'), task='Review only what I staged', participation='both')
        q = experiments.queue(self.s, self.r, 'claude'); self.assertEqual(sorted(len(x['findings']) for x in q), [1, 2])


class Previews(Lab):
    def test_a_shortfall_is_shown_before_anything_is_sent(self):
        with patch.object(evidence, 'DEFAULT', evidence.DEFAULT): d = options.options(self.s, self.r, 'claude', ['codex', 'antigravity'], max_calls=1)
        two = next(x for x in d['options'] if x['option'] == 'two blind reviewers'); self.assertFalse(two['possible']); self.assertIn('at least 2', two['shortfall']); self.assertEqual(d['model_calls'], 0); self.assertTrue(next(x for x in d['options'] if x['option'] == 'one named reviewer')['possible'])

    def test_one_answer_and_one_outage_offers_the_missing_one_only(self):
        q = self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both')
        from peerless.engine import run
        run(self.s, self.r, 'claude', q['job'], q['owner'], lambda p, x, n, *a: (dict(provider=p, round=n, status='blocked: quota or rate limit'), None) if p == 'antigravity' else (dict(provider=p, nonce=x['nonce'], round=n, status='ok'), self.reply(x, n)))
        d = options.options(self.s, self.r, 'claude', ['codex', 'antigravity']); self.assertIn('Only Gemini is missing', d['cheapest_continuation']); self.assertIn('already answered', next(x for x in d['options'] if x['option'] == 'one named reviewer')['note'])

    def test_a_large_change_says_what_one_packet_leaves_out(self):
        (self.r / 'big.py').write_text('\n'.join(f'value_{i} = compute_something_long({i}, "{i * 7}")  # row' for i in range(2500)) + '\n'); self.g('add', '.'); d = options.options(self.s, self.r, 'claude', ['codex', 'antigravity']); self.assertTrue(any(not x['covers_every_changed_line'] for x in d['options'])); self.assertIn('every page of a large change', [x['option'] for x in d['options']])


class Pictures(Lab):
    def setUp(self):
        super().setUp(); self.paint('before.png', 100); self.paint('after.png', 100)

    def paint(self, name, width, shade=(255, 255, 255), marker=None):
        f = self.r / name; f.unlink(missing_ok=True); pixels.save_test_picture(f, 160, 80, [(0, 0, 160, 80, shade), (20, 20, width, 24, (31, 90, 82))] + ([(140, 60, 8, 8, marker)] if marker else []))

    def test_pixel_change_suspicion_and_violation_are_three_things(self):
        c = self.s.settings(self.r); self.assertEqual(pixels.compare(self.s, self.r, 'claude', 'before.png', 'after.png')['says'], 'no visible change'); self.paint('after.png', 130); d = pixels.compare(self.s, self.r, 'claude', 'before.png', 'after.png', out=str(self.t / 'marked.png')); self.assertEqual((d['says'], len(d['regions'])), ('pixels changed', 1)); self.assertIn('that a change is a defect', d['does_not_say']); self.assertEqual(pixels.png((self.t / 'marked.png').read_bytes())[:2], (160, 80))
        self.paint('after.png', 100, (250, 252, 250)); self.assertEqual(pixels.compare(self.s, self.r, 'claude', 'before.png', 'after.png')['says'], 'only shades differ')
        self.assertFalse(pixels.clipped(self.r, c, 'before.png', (10, 10, 120, 44))['broken']); self.paint('after.png', 130); self.assertEqual(pixels.clipped(self.r, c, 'after.png', (10, 10, 120, 44))['sides'], ['right'])          # the button runs out of its area
        with self.assertRaisesRegex(Refused, 'really opened'): pixels.claim(self.s, self.r, 'claude', 'after.png', 'looks cut off', 'verified')

    def test_a_replaced_render_under_the_same_name_is_stale(self):
        pixels.claim(self.s, self.r, 'claude', 'after.png', 'the corner marker looks green'); self.assertEqual(pixels.standing(self.s, self.r)[0]['state'], 'current'); self.paint('after.png', 100, marker=(200, 30, 30)); x = pixels.standing(self.s, self.r)[0]; self.assertEqual((x['state'], x['counts']), ('file replaced', False)); (self.r / 'after.png').unlink(); self.assertEqual(pixels.standing(self.s, self.r)[0]['state'], 'file missing')

    def test_text_only_reviewers_cannot_confirm_pixels(self):
        self.assertFalse(adapters.describe('antigravity')['vision'])
        with self.assertRaisesRegex(Refused, 'vision is not supported'): adapters.allowed('local', ('vision',))
        with self.assertRaises(Refused): pixels.picture(self.r, self.s.settings(self.r), '../x.png')


class Receipts(Lab):
    def setUp(self): super().setUp(); self.py.write_text(CODE.format('now < expiry') + '# checked\n'); self.g('add', '.'); self.job(lambda p, x, n, c: self.reply(x, n), task='Review only what I staged', participation='both'); self.file = self.t / 'r.json'; self.file.write_text(json.dumps(receipt.export(self.s, self.r)))
    def verify(self, commit='', store=True, root=None): return receipt.verify(root or self.r, str(self.file), commit, self.s if store else None)['result']

    def test_commit_amend_rebase_alteration_and_folder(self):
        self.assertEqual(self.verify(), 'match'); self.g('commit', '-qm', 'reviewed'); self.assertEqual(self.verify('HEAD'), 'match'); self.assertEqual(self.verify('HEAD', False), 'match')
        self.g('branch', 'keep'); self.py.write_text(CODE.format('True')); self.g('commit', '-qa', '--amend', '-m', 'changed'); self.assertEqual(self.verify('HEAD'), 'other_content')
        self.g('checkout', '-q', 'keep'); self.g('checkout', '-qb', 'base2', 'HEAD~1'); (self.r / 'unrelated.py').write_text('u = 1\n'); self.g('add', '.'); self.g('commit', '-qm', 'other work'); self.g('cherry-pick', 'keep'); self.assertEqual(self.verify('HEAD'), 'same_change_other_base')
        (self.r / 'app/own.txt').write_text('x\n'); self.assertEqual(receipt.verify(self.app, str(self.file), 'keep', self.s)['result'], 'other_content')
        r = json.loads(self.file.read_text()); r['reviewers'][0]['answer'] = 'changes'; self.file.write_text(json.dumps(r)); self.assertEqual(self.verify('keep'), 'damaged')

    def test_nothing_private_is_in_it(self):
        text = self.file.read_text() + receipt.markdown(json.loads(self.file.read_text())); s = staged.Scope(self.r, config()); [self.assertNotIn(x, text) for x in ('invites', 'is_open', str(self.t), self.r.name, s.identity, s.content()['full'], s.content()['patch'], s.now['invites.py'][1])]; again = receipt.export(self.s, self.r); self.assertNotEqual(again['content'], json.loads(self.file.read_text())['content'])          # salted, so two files cannot be linked

    def test_an_unsigned_statement_is_not_trusted_here_and_can_be_withdrawn(self):
        r = json.loads(self.file.read_text()); r['id'] = 'RC-000000000000'; from peerless.evidence import digest, pack; r['check'] = digest(pack(receipt.body(r))); self.file.write_text(json.dumps(r)); d = receipt.verify(self.r, str(self.file), '', self.s); self.assertEqual((d['result'], d['content']), ('untrusted', 'match')); self.assertIn('nobody signed', d['origin'])
        receipt.imported(self.s, self.r, 'claude', str(self.file)); self.assertIn('unsigned_report', {x['code'] for x in track.standing(self.s, self.r)['reasons']}); own = receipt.export(self.s, self.r); self.file.write_text(json.dumps(own)); self.assertEqual(self.verify(), 'match'); receipt.revoke(self.s, self.r, 'claude', own['id']); self.assertEqual(self.verify(), 'untrusted')

    def test_an_unfinished_review_never_passes(self):
        self.py.write_text(CODE.format('now < expiry - 1')); self.g('add', '.'); self.file.write_text(json.dumps(receipt.export(self.s, self.r))); d = receipt.verify(self.r, str(self.file), '', self.s); self.assertEqual((d['result'], d['content']), ('not_verified', 'match')); self.assertNotEqual(d['exit'], 0)


class Adapters(Lab):
    def setUp(self):
        super().setUp(); p = patch.object(adapters, 'BASE', self.t / 'base'); p.start(); self.addCleanup(p.stop); self.prog = self.t / 'reviewer'; self.write("r = json.load(sys.stdin)\nprint(json.dumps(dict(nonce=r['nonce'], verdict='read ' + str(len(r['evidence']['excerpts'])), findings=[], assumptions='', counterexample='', falsifier='', uncertainty='', stance='initial', requests=[], disposition='approve', closures=[])))")

    def write(self, body): self.prog.write_text(f'#!{sys.executable}\nimport json, os, sys, time\n{body}\n'); self.prog.chmod(0o755)

    def test_a_new_reviewer_needs_no_change_anywhere_else(self):
        with self.assertRaisesRegex(Refused, 'unknown adapter'): adapters.review(self.s, self.r, 'claude', 'mine')
        adapters.add('mine', str(self.prog)); self.assertEqual(adapters.review(self.s, self.r, 'claude', 'mine')['status'], 'ok'); d = track.standing(self.s, self.r); self.assertEqual([(r['reviewer'], r['state'], r['disposition']) for r in d['reviewers']], [('mine', 'current', 'approve')]); self.assertEqual(receipt.export(self.s, self.r)['reviewers'][0]['family'], 'adapter')
        self.job(lambda p, x, n, c: self.reply(x, n), task='Review only what I staged', participation='both'); self.assertEqual([r['reviewer'] for r in track.standing(self.s, self.r)['reviewers']], ['mine', 'codex', 'antigravity'])          # added, never replacing

    def test_it_starts_without_rights(self):
        self.write(f"r = json.load(sys.stdin)\ntry: open({str(self.py)!r}).read(); seen = 'yes'\nexcept OSError: seen = 'no'\nimport socket\ntry: socket.create_connection(('1.1.1.1', 80), 2); net = 'yes'\nexcept OSError: net = 'no'\nprint(json.dumps(dict(nonce=r['nonce'], verdict=seen + net, findings=[], assumptions='', counterexample='', falsifier='', uncertainty='', stance='initial', requests=[])))")
        adapters.add('mine', str(self.prog)); adapters.review(self.s, self.r, 'claude', 'mine'); log = Journal(self.s, self.r); self.assertEqual(next(e['data']['verdict'][-2:] for e in log.events(log.current()) if e['kind'] == 'review.answered'), 'no')          # no network. The folder rule is tested by the sandbox profile
        for bad in ('relative', str(self.t / 'missing'), str(self.r / 'invites.py')):
            with self.assertRaises(Refused): adapters.add('other', bad, root=self.r)
        inside = self.r / 'tool'; shutil.copy2(self.prog, inside)
        with self.assertRaisesRegex(Refused, 'inside the reviewed project'): adapters.add('other', str(inside), root=self.r)
        with self.assertRaises(Refused): adapters.add('mine2', str(self.prog), ['write'])

    def test_changed_removed_and_broken_programs(self):
        adapters.add('mine', str(self.prog)); self.write('print("hello")')
        with self.assertRaisesRegex(Refused, 'changed since'): adapters.review(self.s, self.r, 'claude', 'mine')
        adapters.add('mine', str(self.prog)); self.assertNotEqual(adapters.review(self.s, self.r, 'claude', 'mine')['status'], 'ok'); self.assertEqual(track.standing(self.s, self.r)['reviewers'][0]['state'], 'failed')
        self.write('time.sleep(30)'); adapters.add('mine', str(self.prog)); real = checks.wrapped; begun = []
        def started(*a, **k): begun.append(time.time()); threading.Timer(0.8, lambda: adapters.remove('mine')).start(); return real(*a, **k)          # revoked while the program runs
        with patch.object(checks, 'wrapped', started): self.assertIn('removed while it ran', adapters.review(self.s, self.r, 'claude', 'mine')['status'])
        self.assertLess(time.time() - begun[0], 20)
        with self.assertRaises(Refused): adapters.review(self.s, self.r, 'claude', 'mine')

    def test_local_rules_help_without_an_account_but_are_not_a_review(self):
        self.assertEqual(adapters.review(self.s, self.r, 'claude', 'local')['status'], 'ok'); d = track.standing(self.s, self.r); self.assertNotEqual(d['decision'], 'verified'); self.assertIn('never_reviewed', {x['code'] for x in d['reasons']})
        self.py.write_text('def broken(:\n    breakpoint()\n'); self.g('add', '.'); adapters.review(self.s, self.r, 'claude', 'local'); d = track.standing(self.s, self.r); self.assertEqual(d['decision'], 'changes_requested'); self.assertEqual(len(d['findings']), 2)


class Readiness(Lab):
    def test_states_are_kept_apart(self):
        with patch.object(ready.peers, 'binary', return_value=self.t / 'none'): self.assertEqual({r['state'] for r in ready.look(self.s)}, {'not installed'})
        fake = P(__file__).parent / 'fake_cli/codex'
        with patch.object(ready.peers, 'binary', return_value=fake):
            self.assertEqual({(r['state'], r['sign_in']) for r in ready.look(self.s)}, {('installed, sign-in unknown', 'unknown')})
            with patch.object(ready.peers, 'login', return_value='blocked: cannot confirm subscription'): r = ready.look(self.s, ['codex'])[0]; self.assertEqual((r['state'], r['sign_in']), ('installed, sign-in unknown', 'could not be checked'))          # a failed look is not a logout
            with patch.object(ready.peers, 'login', return_value='blocked: subscription sign-in required (x)'): self.assertEqual(ready.look(self.s, ['codex'])[0]['state'], 'not signed in')
            with patch.object(ready.peers, 'login', side_effect=AssertionError('probed')): ready.look(self.s)

    def test_the_support_report_has_no_project_details(self):
        self.report(); text = json.dumps(ready.support(self.s)); [self.assertNotIn(x, text) for x in ('invites', 'deadline', str(self.t), self.r.name, os.environ.get('USER', 'nobody-here'))]; self.assertIn('review.answered', text)


if __name__ == '__main__': unittest.main()
