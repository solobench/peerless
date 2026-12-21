"""Plans bound to exact text, builds in private copies, and passing a task on. Simulated assistants, no model calls."""
import json, os, shutil, subprocess, sys, threading, time, unittest
from pathlib import Path as P
from unittest.mock import patch
from peerless import builds, checks, decision, demo, handover, plans, track
from peerless.engine import Store, run
from peerless.evidence import PROVIDERS, Refused, config
from peerless.journal import Journal, Lost
from test_staged import Repo

PLAN = """# Plan: deadline
## Goal
Refuse invitations at the deadline.
## Acceptance checks
- R1: is_open(10, 10) is False
- R2: is_open(9, 10) is True
## Files
- app/
## Commands
- `{py} -c "t=open('app/expiry.txt').read(); assert '<=' not in t"`
## Undo
Revert the commit.
"""


class Work(Repo):
    def reply(self, payload, n, **kw): return dict(nonce=payload['nonce'], verdict='looks right', findings=[], assumptions='', counterexample='', falsifier='', uncertainty='', stance='initial' if n == 1 else 'uphold', requests=[], disposition='approve', closures=[]) | kw

    def job(self, answer, caller='claude', **kw):
        q = self.s.start(self.r, caller, launch=False, memory='none', assessment='', **kw)
        run(self.s, self.r, caller, q['job'], q['owner'], lambda p, payload, n, c, *a: (dict(provider=p, nonce=payload['nonce'], round=n, status='ok'), answer(p, payload, n, c)))
        return self.s.view(self.r, caller, q['job'], 'detail')

    def review_plan(self, answer=None, path='PLAN.md'):
        s = plans.status(self.s, self.r, path); text = (self.r / path).read_text()
        return self.job(answer or (lambda p, x, n, c: self.reply(x, n)), task=plans.TASK.format(path=path), scope='project', paths=[path], participation='both', mode='standard', subject=plans.subject(s, text))

    def build(self, edits, task='Refuse at the deadline', who=('codex',), checks_=(), files=('app/',), side='working', **kw):
        out = []
        for m in builds.create(self.s, self.r, 'claude', task, list(who), files, side, checks_, **kw): out.append(self.produce(m, edits)); 
        return out if len(out) > 1 else out[0]

    def produce(self, m, edits):
        sub = builds.subject(self.s, Journal(self.s, self.r).project, m)
        self.job(lambda p, x, n, c: dict(nonce=x['nonce'], summary='done', edits=edits(p, x) if callable(edits) else edits, deviations=[], unverified=[], blocked=''), task='Build ' + m['id'], scope='build', peer=m['builder'], participation='single', subject=sub)
        return builds.meta(self.s, Journal(self.s, self.r).project, m['id'])

    def inspect(self, m, p='antigravity', says='approve', findings=()):
        sub = builds.subject(self.s, Journal(self.s, self.r).project, m)
        return self.job(lambda q, x, n, c: self.reply(x, n, disposition=says, findings=list(findings)), task='Inspect this change', scope='candidate', peer=p, participation='single', subject=sub, authors=m['authors'], label=m['run'])

    def fix(self): return [dict(path='app/expiry.txt', action='replace', old='now <= expiry', new='now < expiry')]
    def stand(self, m): return builds.standing(self.s, self.r, 'claude', m)


class Plans(Work):
    def setUp(self): super().setUp(); (self.r / 'PLAN.md').write_text(PLAN.format(py='python3'))

    def test_approval_needs_a_review_of_exactly_this_text(self):
        with self.assertRaisesRegex(Refused, 'nobody independent'): plans.approve(self.s, self.r, 'PLAN.md')
        self.review_plan(); s = plans.status(self.s, self.r, 'PLAN.md'); self.assertEqual((s['state'], len(s['reviews'])), ('ready to approve', 2)); s = plans.approve(self.s, self.r, 'PLAN.md'); self.assertEqual((s['state'], s['reviewed']), ('approved', True)); plans.require(self.s, self.r, 'PLAN.md')
        f = self.r / 'PLAN.md'; f.write_text(f.read_text() + ' '); s = plans.status(self.s, self.r, 'PLAN.md'); self.assertEqual((s['state'], s['approved'], s['revision'], s['reviews']), ('edited after approval', False, 2, []))
        with self.assertRaisesRegex(Refused, 'not approved'): plans.require(self.s, self.r, 'PLAN.md')
        f.write_text(f.read_text()[:-1]); self.assertEqual(plans.status(self.s, self.r, 'PLAN.md')['state'], 'approved')                       # the same bytes again

    def test_contradicting_partial_and_unsure_answers_do_not_approve(self):
        bad = dict(path='PLAN.md', line=3, severity='high', kind='source', issue='breaks callers', evidence='x', impact='x', fix='x', test='x')
        for name, kw in dict(approves_with_a_blocker=dict(findings=[bad]), changes_without_reason=dict(disposition='changes'), no_opinion=dict(disposition='no_opinion'), blocked_without_reason=dict(disposition='blocked')).items():
            with self.subTest(name):
                self.setUp(); self.review_plan(lambda p, x, n, c: self.reply(x, n, **(kw if p == 'codex' else {})))
                with self.assertRaises(Refused): plans.approve(self.s, self.r, 'PLAN.md')

    def test_an_edit_during_the_review_counts_for_nothing(self):
        def slow(p, x, n, c): (self.r / 'PLAN.md').write_text(PLAN.format(py='python') + '\nnew line\n'); return self.reply(x, n)
        self.review_plan(slow); self.assertEqual(plans.status(self.s, self.r, 'PLAN.md')['reviews'], [])

    def test_an_unreviewed_approval_stays_marked(self):
        s = plans.approve(self.s, self.r, 'PLAN.md', unreviewed=True); self.assertEqual((s['state'], s['reviewed']), ('approved without review', False))
        with self.assertRaisesRegex(Refused, 'without review'): plans.require(self.s, self.r, 'PLAN.md')
        self.assertIn('without review', plans.review_log(self.s, self.r, 'PLAN.md'))

    def test_incomplete_plans_are_named(self):
        (self.r / 'b.md').write_text('# Plan: x\n## Goal\n(todo)\n## Acceptance checks\n- works\n- R1: a\n- R1: b\n## Files\n- ../other\n## Assumptions and sources\n- Research: web\n'); p = plans.status(self.s, self.r, 'b.md')['problems']; text = ' '.join(p)
        for x in ('"Goal"', 'same number', 'inside this folder', '"Commands"', 'no source is linked'): self.assertIn(x, text)
        with self.assertRaises(Refused): plans.read(self.r, '../PLAN.md')
        with self.assertRaises(Refused): plans.write(self.r, 'plan', path='PLAN.md')                                                        # never overwritten


class Builds(Work):
    def setUp(self): super().setUp(); self.f.write_bytes(b'now <= expiry\n')                                              # uncommitted work is the starting point

    def test_build_check_inspect_apply_and_undo(self):
        cmd = f'''"{sys.executable}" -c "t=open('app/expiry.txt').read(); assert '<=' not in t"'''
        m = self.build(self.fix(), checks_=[cmd]); self.assertEqual((m['state'], [x['path'] for x in m['changes']]), ('produced', ['app/expiry.txt'])); self.assertEqual(self.f.read_bytes(), b'now <= expiry\n')          # the project is untouched
        with self.assertRaisesRegex(Refused, 'not ready'): builds.integrate(self.s, self.r, 'claude', m)
        self.assertEqual(builds.check(self.s, self.r, 'claude', m)[0]['outcome'], 'passed'); self.inspect(m); self.assertEqual(self.stand(m)['decision'], 'verified')
        r = builds.integrate(self.s, self.r, 'claude', m); self.assertEqual((r['label'], self.f.read_bytes()), ('inspected', b'now < expiry\n')); self.assertEqual(self.g('diff', '--cached'), b'')                          # nothing staged or committed
        with self.assertRaisesRegex(Refused, 'already'): builds.integrate(self.s, self.r, 'claude', builds.meta(self.s, Journal(self.s, self.r).project, m['id']))
        self.assertEqual(builds.rollback(self.s, self.r, 'claude', builds.meta(self.s, Journal(self.s, self.r).project, m['id']))['restored'], ['app/expiry.txt']); self.assertEqual(self.f.read_bytes(), b'now <= expiry\n')

    def test_the_builder_cannot_leave_its_files(self):
        m = self.build(self.fix() + [dict(path=p, action='write', old='', new='x\n') for p in ('other.txt', '../out.txt', '/tmp/out.txt', '.git/config', 'app/.env', 'credentials.txt')]); self.assertEqual([x['path'] for x in m['changes']], ['app/expiry.txt']); self.assertEqual(len(m['unexpected']), 6); self.assertEqual((self.r / 'other.txt').read_bytes(), b'outside-scope\n')

    def test_broken_edits_change_nothing(self):
        for e in (dict(path='app/expiry.txt', action='replace', old='not there', new='x'), dict(path='app/none.txt', action='delete', old='', new=''), dict(path='app/expiry.txt', action='write', old='', new='x = [redacted]\n')):
            with self.subTest(e['action']): m = self.build([e]); self.assertEqual((m['state'], m.get('changes')), ('failed', None))

    def test_a_concurrent_edit_stops_the_write(self):
        m = self.build(self.fix()); self.f.write_bytes(b'my own edit\n')
        with self.assertRaisesRegex(Refused, 'edited since'): builds.integrate(self.s, self.r, 'claude', m, True)
        self.assertEqual(self.f.read_bytes(), b'my own edit\n')

    def test_undo_keeps_later_edits(self):
        m = self.build(self.fix() + [dict(path='app/new.txt', action='write', old='', new='n\n')]); r = builds.integrate(self.s, self.r, 'claude', m, True); self.assertEqual(r['label'], 'not inspected'); self.f.write_bytes(b'edited by me afterwards\n')
        u = builds.rollback(self.s, self.r, 'claude', builds.meta(self.s, Journal(self.s, self.r).project, m['id'])); self.assertEqual((u['restored'], u['kept_because_edited_later']), (['app/new.txt'], ['app/expiry.txt'])); self.assertEqual(self.f.read_bytes(), b'edited by me afterwards\n')

    def test_an_interrupted_write_is_undone(self):
        (self.app / 'b.txt').write_text('old\n'); edits = [dict(path='app/b.txt', action='write', old='', new='new\n')] + self.fix(); m = self.build(edits)
        with self.assertRaises(OSError): builds.integrate(self.s, self.r, 'claude', m, True, fail=1)
        self.assertEqual(((self.app / 'b.txt').read_text(), self.f.read_bytes()), ('old\n', b'now <= expiry\n'))
        m = self.build(edits); project = Journal(self.s, self.r).project                                                  # a killed process: no cleanup ran at all
        with patch.object(builds, '_rollback', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): builds.integrate(self.s, self.r, 'claude', m, True, fail=1)
        self.assertEqual((self.app / 'b.txt').read_text(), 'new\n'); builds.recover(self.s, self.r, 'claude'); self.assertEqual((self.app / 'b.txt').read_text(), 'old\n'); self.assertEqual(builds.meta(self.s, project, m['id'])['state'], 'undone')

    def test_inspection_is_independent_and_bound_to_the_result(self):
        m = self.build(self.fix()); self.assertEqual(builds.inspector(m, PROVIDERS, 'claude'), ['antigravity', 'claude']); self.inspect(m); self.assertEqual(self.stand(m)['decision'], 'verified'); work = builds.home(self.s, Journal(self.s, self.r).project, m['id']) / 'work/app/expiry.txt'
        work.chmod(0o600); work.write_text('now < expiry  # touched\n'); m = builds.meta(self.s, Journal(self.s, self.r).project, m['id']); self.assertEqual(self.stand(m)['decision'], 'stale'); self.assertIn('claude', m['authors'])          # a later edit is uninspected, and its author is recorded

    def test_a_defect_found_in_inspection_blocks(self):
        m = self.build(self.fix()); self.inspect(m, says='changes', findings=[dict(path='app/expiry.txt', line=1, severity='high', kind='source', issue='wrong unit', evidence='x', impact='x', fix='x', test='x')]); self.assertEqual(self.stand(m)['decision'], 'changes_requested')
        with self.assertRaisesRegex(Refused, 'not ready'): builds.integrate(self.s, self.r, 'claude', m)

    def test_two_builders_never_share_a_folder(self):
        seen = []
        a, b = self.build(lambda p, x: seen.append(json.dumps(x['material'])) or [dict(path='app/expiry.txt', action='write', old='', new=f'{p}\n')], who=('codex', 'antigravity')); self.assertEqual((a['baseline'], a['twins']), (b['baseline'], b['twins'])); self.assertNotEqual(a['identity'], b['identity']); self.assertEqual(*seen)          # the second never sees the first
        builds.integrate(self.s, self.r, 'claude', a, True)
        with self.assertRaisesRegex(Refused, 'edited since'): builds.integrate(self.s, self.r, 'claude', b, True)

    def test_deleting_the_folder_history_deletes_the_copies(self):
        m = self.build(self.fix()); project = Journal(self.s, self.r).project; self.assertTrue(builds.home(self.s, project, m['id']).exists())
        from peerless import lifecycle
        lifecycle.operate(self.s, self.r, 'claude', 'forget'); self.assertFalse(builds.home(self.s, project, m['id']).exists())


class Handover(Work):
    def test_all_six_directions_keep_the_same_issues(self):
        self.stage_bug(); bad = dict(path='app/expiry.txt', line=1, severity='high', kind='source', issue='accepts the exact deadline', evidence='x', impact='x', fix='x', test='x')
        self.job(lambda p, x, n, c: self.reply(x, n, findings=[bad], disposition='changes'), task='Review only what I staged', participation='both'); want = track.standing(self.s, self.r)
        for a in PROVIDERS:
            for b in [p for p in PROVIDERS if p != a]:
                with self.subTest(f'{a} to {b}'):
                    h = handover.offer(self.s, self.r, a, b); got = handover.resume(Store(self.t / 'state'), self.r, b, h['handle'], 'x' + b[:5]); self.assertEqual([f['id'] for f in got['findings']], [f['id'] for f in want['findings']]); self.assertEqual((got['identity'], got['owner']), (want['identity'], b))
                    with Store(self.t / 'state').db() as db: db.execute('UPDATE runs SET lease=0')

    def test_private_things_stay_private(self):
        self.stage_bug(); self.job(lambda p, x, n, c: self.reply(x, n, verdict='VERDICT-WORDS'), task='Review only what I staged', participation='both'); log = Journal(self.s, self.r); run_ = log.current(); log.append(run_, 'note.queued', dict(text='PRIVATE-NOTE'))
        self.assertNotIn('PRIVATE-NOTE', json.dumps(handover.brief(self.s, self.r, 'claude'))); blind = json.dumps(handover.brief(self.s, self.r, 'claude', 'blind reviewer')); self.assertNotIn('VERDICT', blind); self.assertNotIn('codex', blind); self.assertNotIn('verified', blind); self.assertIn('app/expiry.txt', blind)

    def test_one_coordinator_and_a_fence_for_the_old_one(self):
        log = Journal(self.s, self.r); r = log.current(); a = log.take(r, 'claude:aaaa1')
        with self.assertRaisesRegex(Refused, 'coordinating'): Journal(self.s, self.r, 'codex').take(r, 'codex:bbbb1')
        self.assertEqual(log.take(r, 'claude:aaaa1'), a)                                                                   # renewing is not a takeover
        with self.s.db() as db: db.execute('UPDATE runs SET lease=1')
        b = Journal(self.s, self.r, 'codex').take(r, 'codex:bbbb1'); self.assertEqual(b, a + 1)
        with self.assertRaises(Lost): log.append(r, 'message', dict(text='late'), epoch=a)
        with self.assertRaises(Lost): log.renew(r, 'claude:aaaa1', a)
        c = log.take(r, 'codex:other2'); self.assertEqual(c, b + 1)                                                         # a restart of the same assistant may continue at once, its old window is fenced off
        with self.assertRaises(Lost): log.append(r, 'message', dict(text='old window'), epoch=b)
        b = c
        log.append(r, 'message', dict(text='fine'), epoch=b); self.assertEqual([e['data']['text'] for e in log.events(r) if e['kind'] == 'message'], ['fine'])

    def test_only_the_coordinator_can_send(self):
        self.stage_bug(); log = Journal(self.s, self.r); r = log.current(); log.take(r, 'codex:host1')
        with self.assertRaisesRegex(Refused, 'codex is coordinating'): self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both')
        with self.s.db() as db: self.assertEqual(db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0], 0); db.execute('UPDATE runs SET lease=1')
        self.job(lambda p, x, n, c: self.reply(x, n), task='Review only what I staged', participation='both'); self.assertTrue(log.row(r)['owner'].startswith('claude:')); self.f.write_bytes(b'now <= expiry\n'); m = self.build(self.fix()); self.assertEqual(m['state'], 'produced'); self.assertEqual(sum(e['kind'] == 'call.started' for e in log.events(r)), 3)          # two reviewers and one builder

    def test_two_processes_race_and_one_wins(self):
        r = Journal(self.s, self.r).current(); code = "import sys,time\nfrom pathlib import Path\nfrom peerless.engine import Store\nfrom peerless.journal import Journal\nfrom peerless.evidence import Refused\ns=Store(Path(sys.argv[1])); j=Journal(s,sys.argv[2],sys.argv[4])\nwhile not Path(sys.argv[5]).exists(): time.sleep(.005)\ntry: print('won', j.take(sys.argv[3], sys.argv[4]+':proc1'))\nexcept Refused: print('lost')"
        go = self.t / 'go'; env = os.environ | dict(PYTHONPATH=str(P(builds.__file__).parents[1])); ps = [subprocess.Popen([sys.executable, '-B', '-c', code, str(self.t / 'state'), str(self.r), r, p, str(go)], stdout=subprocess.PIPE, text=True, env=env) for p in ('claude', 'codex', 'antigravity')]; time.sleep(1.2); go.touch()
        out = [p.communicate(timeout=30)[0].split()[0] for p in ps]; self.assertEqual(sorted(out), ['lost', 'lost', 'won'])

    def test_a_handle_from_another_folder_or_a_deleted_task(self):
        log = Journal(self.s, self.r); r = log.current(); log.append(r, 'message', dict(text='x'))
        with self.assertRaisesRegex(Refused, 'another folder'): handover.resume(self.s, self.app, 'codex', r)
        log.forget(r)
        with self.assertRaisesRegex(Refused, 'deleted'): handover.resume(self.s, self.r, 'codex', r)
        with self.assertRaisesRegex(Refused, 'deleted'): log.append(r, 'message', dict(text='late'))

    def test_an_uncertain_call_is_reported_and_not_repeated(self):
        self.stage_bug(); q = self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both'); calls = []
        def cut(p, payload, n, *a): calls.append(p); return dict(provider=p, round=n, status='timeout, uncertain completion'), None
        run(self.s, self.r, 'claude', q['job'], q['owner'], cut); h = handover.offer(self.s, self.r, 'claude', 'codex'); got = handover.resume(self.s, self.r, 'codex', h['handle']); self.assertIn('may have been accepted', got['warning']); self.assertEqual(len(calls), 2)

    def test_a_worker_that_died_is_settled_after_a_restart(self):
        self.stage_bug(); q = self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both'); self.assertEqual({r['state'] for r in track.standing(self.s, self.r)['reviewers']}, {'waiting'})
        with self.s.db() as db: db.execute('UPDATE jobs SET lease=1')
        d = track.standing(Store(self.t / 'state'), self.r); self.assertEqual({r['state'] for r in d['reviewers']}, {'failed'}); self.assertNotIn('waiting', json.dumps(d['reasons']))


class CommandsForWork(unittest.TestCase):
    def setUp(self): self.e = demo.Example(); self.addCleanup(self.e.close); self.e.start(); self.e.write(demo.BAD, True); self.py = f'"{sys.executable}" check_deadline.py'
    def run_(self, *a, ok=(0,)): r = self.e.peerless(*a); self.assertIn(r.returncode, ok, r.stdout + r.stderr); return r.stdout
    def js(self, *a, **k): return json.loads(self.run_(*a, '--json', **k))

    def test_two_alternatives_where_only_one_handles_the_exact_deadline(self):
        made = self.js('build', 'start', '--task', 'Refuse at the deadline', '--files', 'invites', '--builder', 'codex,gemini', '--check', self.py, '--yes'); ids = [m['id'] for m in made]; self.assertEqual({m['builder'] for m in made}, {'codex', 'antigravity'})
        d = self.js('build', 'compare', *ids); out = {r['builder']: r['checks'][0]['outcome'] for r in d['alternatives']}; self.assertEqual(out, dict(codex='passed', antigravity='failed')); self.assertEqual(d['checks_that_tell_them_apart'], [self.py])
        good = next(m['id'] for m in made if m['builder'] == 'codex'); self.assertIn('cannot inspect', self.e.peerless('build', 'inspect', good, '--yes', '--with', 'codex').stderr); self.run_('build', 'inspect', good, '--yes', '--with', 'gemini'); self.assertIn('Wrote 1 files', self.run_('build', 'apply', good, '--yes')); self.assertIn(demo.GOOD, (self.e.repo / 'invites/expiry.py').read_text())
        bad = next(m['id'] for m in made if m['builder'] == 'antigravity'); self.assertIn('not ready', self.e.peerless('build', 'apply', bad, '--yes').stderr)

    def test_a_person_in_a_terminal_may_name_any_reviewer_next(self):
        self.e.git('add', '.'); self.run_('review', '--with', 'codex,gemini', '--yes'); f = self.js('status')['findings'][0]['id']; self.run_('recheck', f, '--with', 'claude', '--yes'); self.run_('review', '--with', 'codex', '--yes', '--anyway')
        self.assertNotIn('Claude coordinates', self.run_('live', '--text', '--once'))
        self.e.env['CODEX_TEST'] = '1'; self.run_('resume'); del self.e.env['CODEX_TEST']          # now an assistant is at work
        r = self.e.peerless('review', '--with', 'gemini', '--yes', '--anyway'); self.assertEqual(r.returncode, 1); self.assertIn('codex is coordinating', r.stderr); self.assertIn('peerless resume --force', r.stderr)
        self.run_('resume', '--force'); self.run_('review', '--with', 'gemini', '--yes', '--anyway')

    def test_one_command_is_one_check_however_it_was_started(self):
        self.e.git('add', '.'); self.run_('review', '--with', 'codex,gemini', '--yes'); f = self.js('status')['findings'][0]['id']; self.run_('test', self.py, '--save', 'deadline', ok=(5,)); i = self.js('build', 'start', '--task', 'Refuse at the deadline', '--files', 'invites', '--builder', 'codex', '--check', self.py, '--yes')['id']
        self.run_('build', 'check', i); self.assertIn('CLAIM CONFIRMED', self.run_('settle', f, self.py, '--against', i)); d = self.js('status'); self.assertEqual([(c['name'], c['covers']) for c in d['checks']], [('deadline', [f])]); self.assertEqual(d['findings'][0]['reproduces'], 'yes, its check fails')
        self.run_('build', 'inspect', i, '--with', 'gemini', '--yes'); self.run_('build', 'apply', i, '--yes'); self.e.git('add', '.'); self.run_('test', 'deadline'); d = self.js('status'); self.assertEqual([c['state'] for c in d['checks']], ['passed']); self.assertEqual(d['findings'][0]['reproduces'], 'no, its check passes')

    def test_names_of_checks_never_contain_a_path_of_this_computer(self):
        for command, name in {'"/Users/a b/venv/bin/python" -m pytest -q': 'python -m pytest -q', '/usr/bin/env python x/y.py --out=/tmp/a/b.txt': 'env python x/y.py --out=b.txt', "sh -c 'cat /etc/hosts'": 'sh -c cat hosts', 'make test': 'make test', 'echo "open': 'echo "open'}.items(): self.assertEqual(checks.label(command), name)
        self.e.git('add', '.'); self.run_('test', self.py, ok=(5,)); text = self.run_('status') + self.run_('replay'); self.assertNotIn('[redacted]', text); self.assertIn('check_deadline.py', text)

    def test_repair_sends_the_failure_back_once(self):
        i = self.js('build', 'start', '--task', 'Refuse at the deadline', '--files', 'invites', '--builder', 'gemini', '--check', self.py, '--yes')['id']; self.run_('build', 'check', i, ok=(5,)); self.run_('build', 'repair', i, '--yes'); self.assertIn('PASSED', self.run_('build', 'check', i))

    def test_damaged_preferences_are_named_and_not_overwritten(self):
        f = self.e.home / 'preferences.json'; f.write_text('{broken'); r = self.e.peerless('setup', '--reviewers', 'codex'); self.assertNotEqual(r.returncode, 0); self.assertIn('preferences.json is damaged', r.stderr); self.assertEqual(f.read_text(), '{broken')

    def test_repairs_are_limited_and_then_a_person_decides(self):
        i = self.js('build', 'start', '--task', 'Refuse at the deadline', '--files', 'invites', '--builder', 'codex', '--check', 'false', '--yes')['id']; n = 0
        while n < 6:
            self.run_('build', 'check', i, ok=(5,)); r = self.e.peerless('build', 'repair', i, '--yes')
            if r.returncode: break
            n += 1
        self.assertIn(n, (1, 2)); self.assertTrue(r.stderr.strip()); self.assertNotIn('Traceback', r.stderr)

    def test_an_uninspected_build_is_written_only_on_request_and_stays_marked(self):
        i = self.js('build', 'start', '--task', 'Refuse at the deadline', '--files', 'invites', '--builder', 'codex', '--check', self.py, '--yes')['id']; self.run_('build', 'check', i); self.assertNotEqual(self.e.peerless('build', 'apply', i, '--yes').returncode, 0); self.assertIn(demo.BAD, (self.e.repo / 'invites/expiry.py').read_text())
        out = self.run_('build', 'apply', i, '--uninspected', '--yes'); self.assertRegex(out.lower(), 'not inspected|without (an )?inspection|uninspected'); self.assertRegex(self.run_('live', '--text', '--once').lower(), 'not inspected|without (an )?inspection|uninspected')

    def test_model_and_effort_can_be_chosen_for_one_build(self):
        r = self.e.peerless('build', 'start', '--task', 'Refuse at the deadline', '--files', 'invites', '--builder', 'codex', '--model', 'codex=no-such-model', '--yes'); self.assertNotEqual(r.returncode, 0); self.assertIn('no-such-model', r.stderr + r.stdout)
        self.assertNotEqual(self.e.peerless('build', 'start', '--task', 'x', '--files', 'invites', '--builder', 'codex', '--effort', 'codex=max', '--yes').returncode, 0)

    def test_a_plan_that_is_not_text_is_refused_before_anything_is_sent(self):
        (self.e.repo / 'PLAN.md').write_bytes(b'# Plan\n\xff\xfe\x00'); r = self.e.peerless('plan', 'review', 'PLAN.md', '--yes'); self.assertNotEqual(r.returncode, 0); self.assertNotIn('Traceback', r.stderr); self.assertTrue(r.stderr.strip())

    def test_plan_then_build_with_the_approved_text(self):
        (self.e.repo / 'PLAN.md').write_text(f'# Plan: deadline\n## Goal\nRefuse at the deadline.\n## Acceptance checks\n- R1: is_open(10, 10) is False\n## Files\n- invites/\n## Commands\n- `{self.py}`\n## Undo\nRevert.\n')
        self.assertIn('not approved', self.e.peerless('build', 'start', '--plan', 'PLAN.md', '--builder', 'codex', '--yes').stderr); self.run_('plan', 'approve', 'PLAN.md', '--unreviewed', '--yes'); self.assertIn('without review', self.e.peerless('build', 'start', '--plan', 'PLAN.md', '--builder', 'codex', '--yes').stderr)
        m = self.js('build', 'start', '--plan', 'PLAN.md', '--unreviewed', '--builder', 'codex', '--yes'); self.assertFalse(m['plan']['reviewed']); self.assertEqual(m['boundaries'], ['invites/']); self.assertIn('--files may only narrow', self.e.peerless('build', 'start', '--plan', 'PLAN.md', '--unreviewed', '--builder', 'codex', '--files', 'RULES.md', '--yes').stderr)


if __name__ == '__main__': unittest.main()
