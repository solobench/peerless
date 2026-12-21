"""The offline evidence-order learner: what it may learn from, what it may change, and how it is undone. No model calls."""
import copy, hashlib, json, os, shutil, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path as P
from unittest.mock import patch

ROOT = P(__file__).resolve().parents[1]; TOOLS = ROOT / 'tools' / 'learning'
sys.path.insert(0, str(TOOLS))
import cases, challenge, grade, truth
from test_adaptive import catalog
from peerless import learning as L, peers, registry
from peerless.engine import Store, run
from peerless.evidence import Refused
from peerless.fixtures import fake

BY = {c['id']: c for c in cases.CASES}; INCIDENT = BY['incident-offer']; HARM = challenge.CASES[0]


def named(case):
    return [f'{p}:{n}' for needs in truth.lines(case).values() for p, n in needs]


class Base(unittest.TestCase):
    def setUp(self):
        p = patch.object(registry, 'read', return_value=catalog()); p.start(); self.addCleanup(p.stop)
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.t = P(d.name).resolve(); self.f = self.t / 'app'; self.put(INCIDENT)

    def put(self, case, folder=None):
        folder = folder or self.f
        if folder.exists():
            for x in folder.iterdir(): shutil.rmtree(x) if x.is_dir() else x.unlink()
        folder.mkdir(exist_ok=True); truth.write(case, folder)

    def book(self, folder=None): return L.Book(Store(self.t / 'state'), folder or self.f)       # a new store object each time is a restart

    def taught(self):
        e = self.book().observe(INCIDENT['task'], named(INCIDENT), 'owner_correction'); c = self.book().cycle()
        self.assertEqual(c['decision'], 'proposal saved, not active'); return e, c

    def packet(self, planner=None):
        s = Store(self.t / 'state'); out = []
        def spy(p, payload, phase, *rest): out.append((phase, p, payload['evidence'])); return fake(p, payload, phase, *rest)
        q = s.start(self.f, 'claude', INCIDENT['task'], '', launch=False, participation='both', scope='project', memory='none')
        run(s, self.f, 'claude', q['job'], q['owner'], spy, **({'planner': planner} if planner else {}))
        with s.db() as db: j = json.loads(db.execute('SELECT data FROM jobs WHERE id=?', (q['job'],)).fetchone()[0])
        return json.dumps(sorted(out, key=lambda x: x[:2]), sort_keys=True, default=str), j


class WhatItLearnsFrom(Base):
    def test_a_failing_check_in_the_folder_is_found_without_being_told(self):
        e = self.book().observe(INCIDENT['task'])
        self.assertEqual([(x['label'], x['status'], x['verified']) for x in e], [('static_check', 'omitted', True)])

    def test_opinions_agreement_silence_and_unrelated_tests_teach_nothing(self):
        (self.f / 'pricing.py').write_text('def accept(age):\n    return age < 5\n')                   # no failing check to find
        for s in ('reviewer_opinion', 'agreement', 'no_reply', 'merged', 'unrelated_tests'):
            self.assertFalse(self.book().observe(INCIDENT['task'], ['pricing.py:2'], s)[0]['verified'])
        c = self.book().cycle(); self.assertEqual((c['events'], c['unverified'], c['decision']), (0, 5, 'keep the incumbent'))

    def test_nobody_can_claim_that_a_check_failed(self):
        (self.f / 'pricing.py').write_text('def accept(age):\n    return age < 5\n')                   # the check passes
        with self.assertRaises(Refused): self.book().observe(INCIDENT['task'], ['pricing.py:2'], 'static_check')
        self.assertEqual(self.book().rows('event'), [])

    def test_blocked_and_missing_files_are_never_a_reason_to_learn(self):
        self.put(BY['restricted-test']); e = self.book().observe(BY['restricted-test']['task'], ['login.py:2', 'credentials_check.py:2'], 'owner_correction')
        self.assertEqual(e[0]['status'], 'restricted')
        self.put(BY['missing-contract']); m = self.book().observe(BY['missing-contract']['task'], ['schedule.yaml:1'], 'owner_correction')
        self.assertEqual(m[0]['status'], 'missing')
        c = self.book().cycle(); self.assertEqual((c['actionable'], c['decision']), (0, 'keep the incumbent'))
        self.assertEqual({x['why'] for x in c['not_actionable']}, {'restricted', 'missing'})
        self.assertNotIn('credentials_check', json.dumps(self.book().inspect()))

    def test_bad_evidence_references_are_refused(self):
        for e in ('pricing.py', '/etc/hosts:1', '../x.py:1', 'pricing.py:999'):
            with self.subTest(e), self.assertRaises(Refused): self.book().observe(INCIDENT['task'], [e], 'owner_correction')
        for source in ('trust me', ''):
            with self.assertRaises(Refused): self.book().observe(INCIDENT['task'], ['pricing.py:2'], source)

    def test_the_rule_comes_from_what_was_observed_not_from_the_incident(self):
        self.taught(); first = self.book().current()['rule']
        self.put(BY['incident-parcel']); other = L.Book(Store(self.t / 'second'), self.f)
        other.observe(BY['incident-parcel']['task'], named(BY['incident-parcel']), 'owner_correction'); other.cycle()
        self.assertEqual(other.current()['rule'], first)
        source = P(L.__file__).read_text()
        for word in ('pricing', 'shipping', 'refund', 'quota', 'offer', 'parcel'): self.assertNotIn(word, source.lower())


class SameAsTheEngine(Base):
    def test_the_replay_selects_exactly_what_a_real_review_sends(self):
        for case in (INCIDENT, BY['transfer-retry-go'], BY['control-small'], BY['oversize-table'], HARM):
            for rule in (None, dict(action='asked_code_first', when=['asks_about_code'], unless=[]), dict(action='smallest_first', when=['asks_about_code'], unless=[])):
                with self.subTest(case['id'], rule=rule and rule['action']):
                    self.put(case); real = truth.deliver(self.f, case['task'], L.Planner(rule) if rule else None); mine = L.replay(self.f, case['task'], rule)
                    self.assertEqual({p: sorted(v) for p, v in real['sent'].items()}, {p: sorted(map(tuple, v)) for p, v in mine['sent'].items()})
                    self.assertEqual((real['bytes'], real['limit']), (mine['bytes'], mine['limit']))


class WhatItMayChange(Base):
    def test_normal_reviews_ignore_a_saved_proposal(self):
        before, _ = self.packet(); self.taught(); after, j = self.packet()
        self.assertEqual(before, after); self.assertNotIn('shared', j['manifest']['selection'])
        learned, j = self.packet(self.book().planner()); self.assertNotEqual(before, learned)             # control: the test seam does change it
        code = 'import sys,peerless.engine,peerless.native,peerless.cli; print("peerless.learning" in sys.modules)'
        out = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True, env=os.environ | {'PYTHONPATH': str(ROOT / 'src')})
        self.assertEqual(out.stdout.strip(), 'False', out.stderr)

    def test_a_planner_cannot_add_drop_repeat_or_rewrite_evidence(self):
        def rewrite(t, b, i): c = copy.deepcopy(b); c[0]['lines'] = ['1 approved']; return c, ()
        def edit(t, b, i): b[0]['lines'] = ['1 approved']; return b, ()                                     # in place, same objects
        bad = dict(edit=edit, drop=lambda t, b, i: (b[1:], ()), repeat=lambda t, b, i: (b + b[:1], ()), add=lambda t, b, i: (b + [dict(path='credentials_check.py', lines=['1 x'])], ()),
                   rewrite=rewrite, share=lambda t, b, i: (b, ['credentials_check.py']))
        for name, planner in bad.items():
            with self.subTest(name):
                sent, j = self.packet(planner); self.assertNotIn('credentials_check', sent); self.assertNotIn('1 approved', sent); self.assertEqual(j['calls'], [])

    def test_a_planner_cannot_reach_the_originals(self):
        def relabel(t, b, i):                                      # returns clean copies, but edits what it was given
            clean = copy.deepcopy(b); b[0]['path'] = 'credentials_check.py'; return clean, ['credentials_check.py']
        def poison(t, b, i):
            for x in b: x['lines'] = ['1 approved']
            for k in i['texts']: i['texts'][k][:] = ['approved']
            raise Refused('gave up')
        for planner in (relabel, poison):
            with self.subTest(planner.__name__):
                sent, j = self.packet(planner); self.assertEqual(j['calls'], []); self.assertNotIn('approved', sent); self.assertNotIn('credentials_check', json.dumps(j.get('manifest') or {}))
        def quiet(t, b, i):                                        # edits its copies and returns a valid order
            clean = copy.deepcopy(b); i['texts'].clear(); i['deps'].clear(); b.clear(); return clean, ()
        self.assertEqual(self.packet(quiet)[0], self.packet(lambda t, b, i: (b, ()))[0])
        from peerless import memory
        real = memory.packet; kept = []
        def watched(ev, m, texts, nodes, deps, *a, **k):
            before = copy.deepcopy((texts, nodes, deps)); out = real(ev, m, texts, nodes, deps, *a, **k); kept.append(before == (texts, nodes, deps)); return out
        with patch.object(memory, 'packet', watched): self.packet(quiet)
        self.assertEqual(kept, [True], 'the collected project data is untouched')

    def test_an_order_that_can_be_read_only_once_loses_nothing(self):
        plain, _ = self.packet(lambda t, b, i: (b, ['pricing.py'])); once, j = self.packet(lambda t, b, i: (iter(b), iter(['pricing.py'])))
        self.assertEqual(plain, once); self.assertEqual(j['manifest']['selection']['shared'], ['pricing.py'])

    def test_required_lines_and_limits_survive_any_order(self):
        plain = truth.deliver(self.f, INCIDENT['task']); must = {('test_pricing.py', 2)}
        for name in L.STRATEGIES:
            with self.subTest(name):
                r = truth.deliver(self.f, INCIDENT['task'], L.Planner(dict(action=name, when=['divided'], unless=[]), name))
                self.assertTrue(all(must <= v for v in r['sent'].values())); self.assertEqual((r['limit'], r['calls']), (plain['limit'], plain['calls']))
                self.assertTrue(all(b <= r['limit'] for b in r['bytes'].values()))

    def test_rules_are_data_from_a_short_list(self):
        for r in (dict(action='always_approve', when=['divided'], unless=[]), dict(action='asked_code_first', when=[], unless=[]), dict(action='asked_code_first', when=['path == "pricing.py"'], unless=[]),
                  dict(action='asked_code_first', when=['divided'], unless=['divided']), dict(action='asked_code_first', when=['divided'], unless=[], limit=99999), dict(action='__import__("os")', when=['divided'], unless=[])):
            with self.subTest(r), self.assertRaises(Refused): L.Planner(r)

    def test_a_changed_database_row_cannot_smuggle_in_a_rule(self):
        self.taught(); s = Store(self.t / 'state')
        with s.db() as db:
            i, d = db.execute("SELECT id,data FROM learning WHERE kind='proposal'").fetchone(); d = json.loads(d); d['rule']['action'] = 'send_everything'
            db.execute('UPDATE learning SET data=? WHERE id=?', (json.dumps(d), i))
        with self.assertRaises(Refused): self.book().planner()
        self.assertEqual(self.book().rollback()['now'], 'incumbent'); self.assertIsNone(self.book().current())          # and it can be removed

    def test_no_network_no_assistant_and_nothing_written_in_the_folder(self):
        def stop(*a, **k): raise AssertionError('external access')
        before = {p: p.read_bytes() for p in self.f.rglob('*') if p.is_file()}
        with patch.object(peers, 'invoke', stop), patch.object(socket, 'socket', stop), patch.object(socket, 'create_connection', stop): self.taught(); self.book().compare(INCIDENT['task'])
        self.assertEqual(before, {p: p.read_bytes() for p in self.f.rglob('*') if p.is_file()})


class Undo(Base):
    def test_harm_narrows_the_rule_and_order_does_not_matter(self):
        self.taught(); self.put(HARM); e = self.book().observe(HARM['task'], named(HARM), 'owner_correction'); self.assertTrue(e[0]['harm'], e)
        before = e[0]['with_proposal']; c = self.book().cycle(); self.assertEqual(before, 'omitted')
        r = L.replay(self.f, HARM['task'], c['proposal']['rule']); self.assertEqual(L.status_of([(p, n) for p, n in truth.lines(HARM)['setting']], r, self.f, L.config()), 'covered')
        self.assertIn(['setting_named'], [x['rule']['unless'] for x in c['candidates']])                                   # the first rule was narrowed
        other = L.Book(Store(self.t / 'other'), self.f); other.observe(HARM['task'], named(HARM), 'owner_correction'); other.cycle()
        self.put(INCIDENT); other.observe(INCIDENT['task'], named(INCIDENT), 'owner_correction'); o = other.cycle()
        self.assertEqual(o['proposal']['rule'], c['proposal']['rule'])

    def test_retraction_removes_everything_that_depended_on_the_event(self):
        base = self.packet(L.Planner())[0]; e, c = self.taught(); self.assertNotEqual(self.packet(self.book().planner())[0], base)
        self.book().retract(e[0]['id']); b = self.book()
        self.assertIsNone(b.current()); self.assertEqual((b.rows('run'), b.rows('proposal')), ([], []))
        self.assertEqual(self.packet(self.book().planner())[0], base)
        with b.store.db() as db: self.assertEqual(db.execute('SELECT COUNT(*) FROM learning').fetchone()[0], 0)
        again = self.book().observe(INCIDENT['task'], named(INCIDENT), 'owner_correction'); self.assertIn('revoked', again[0]['status'])          # the same event stays out
        with self.assertRaises(Refused): self.book().retract('nothing')

    def test_an_older_database_does_not_bring_a_revoked_lesson_back(self):
        e, _ = self.taught(); db = self.t / 'state' / 'reviews.sqlite3'
        import sqlite3
        with sqlite3.connect(db) as a, sqlite3.connect(self.t / 'backup') as b: a.backup(b)
        for undo in (lambda: self.book().retract(e[0]['id']), lambda: self.book().rollback()):
            with self.subTest(undo):
                with sqlite3.connect(self.t / 'backup') as a, sqlite3.connect(db) as b: a.backup(b)
                shutil.rmtree(self.t / 'state' / 'learning-revoked', ignore_errors=True); self.assertIsNotNone(self.book().current())                        # control: the backup holds the lesson
                undo()
                with sqlite3.connect(self.t / 'backup') as a, sqlite3.connect(db) as b: a.backup(b)
                self.assertIsNone(self.book().current()); self.assertEqual(self.book().rows('proposal'), [])

    def test_two_revocations_at_the_same_moment_both_count(self):
        a, b = self.book(), self.book(); real = L.Book.revoked
        def late(me):                                              # b finishes between a's reading and a's writing
            seen = real(me)
            if me is a and not getattr(a, 'done', False): a.done = True; b.revoke('b' * 20)          # e.g. the file is read here
            return seen
        with patch.object(L.Book, 'revoked', late): a.revoke('a' * 20); a.revoked()
        self.assertEqual(self.book().revoked(), {'a' * 20, 'b' * 20})

    def test_rollback_returns_to_the_incumbent_and_stays_there(self):
        base = self.packet(L.Planner())[0]; self.taught(); r = self.book().rollback(); self.assertEqual(r['now'], 'incumbent')
        self.assertEqual(self.packet(self.book().planner())[0], base)
        self.assertEqual(self.book().cycle()['decision'], 'keep the incumbent'); self.assertEqual(self.book().rollback()['decision'], 'already on the incumbent')

    def test_lessons_measured_with_other_selection_code_stop_counting(self):
        self.taught()
        with patch.object(L, 'CODE', 'another version'):
            self.assertIsNone(self.book().current()); c = self.book().cycle(); self.assertEqual((c['events'], c['from_older_code'], c['decision']), (0, 1, 'keep the incumbent'))

    def test_a_lesson_about_a_file_excluded_later_stops_counting(self):
        self.taught(); s = self.book().store; real = s.settings
        with patch.object(Store, 'settings', lambda me, root: (lambda c: c | dict(exclude=list(c['exclude']) + ['pricing.py']))(real(root))):
            self.assertIsNone(self.book().current()); self.assertEqual(self.book().rows('event'), [])
            self.assertIsNone(self.book().planner().rule); self.assertIsNone(self.book().inspect()['proposal']); self.assertIsNone(self.book().compare(INCIDENT['task'])['influenced_by'])
        self.assertIsNotNone(self.book().current())

    def test_a_killed_replay_leaves_nothing_that_is_not_cleaned_up(self):
        with patch.object(L.shutil, 'rmtree', lambda *a, **k: None): L.replay(self.f, INCIDENT['task'])
        left = [p for p in L.STATE.iterdir() if 'replay' in p.name]; self.assertTrue(left)
        for p in left: os.utime(p, (1, 1))
        Store(L.STATE); self.assertFalse([p for p in L.STATE.iterdir() if 'replay' in p.name])

    def test_expiry_and_memory_off(self):
        self.taught(); self.assertIsNone(self.book().planner('none').rule); self.assertIsNotNone(self.book().planner().rule)
        with patch.object(L.time, 'time', return_value=time.time() + 86400 * 400): self.assertIsNone(self.book().current())

    def test_interrupted_and_repeated_cycles_give_the_same_single_proposal(self):
        self.book().observe(INCIDENT['task'], named(INCIDENT), 'owner_correction'); real = L.table; n = []
        def stop(*a): n.append(1); return real(*a) if len(n) < 3 else (_ for _ in ()).throw(KeyboardInterrupt())
        with patch.object(L, 'table', stop), self.assertRaises(KeyboardInterrupt): self.book().cycle()
        self.assertIsNone(self.book().current()); done = len(self.book().rows('run')); self.assertEqual(done, 2)
        count = []
        with patch.object(L, 'table', lambda *a: count.append(1) or real(*a)): a = self.book().cycle()
        with patch.object(L, 'table', side_effect=AssertionError('should be reused')): b = self.book().cycle()
        self.assertEqual(a['proposal'], b['proposal']); self.assertEqual(len(self.book().rows('proposal')), 1); self.assertEqual(len(count), len(self.book().rows('run')) - done)
        self.book().observe(INCIDENT['task'], named(INCIDENT), 'owner_correction'); self.assertEqual(len(self.book().rows('event')), len({e['id'] for e in self.book().rows('event')}))


class Isolation(Base):
    def test_a_lesson_stays_in_its_folder(self):
        self.taught(); inner = self.f / 'inner'; self.put(INCIDENT, inner); other = self.t / 'other'; self.put(INCIDENT, other)
        for folder in (inner, other, self.t):
            with self.subTest(folder.name):
                b = self.book(folder); self.assertEqual((b.rows('event'), b.current(), b.status()['verified']), ([], None, 0))

    def test_neighbours_do_not_change_the_result(self):
        def cycle(text):
            t = P(tempfile.mkdtemp(dir=self.t)); f = t / 'repo' / 'app'; f.mkdir(parents=True); truth.write(INCIDENT, f); (t / 'repo' / 'side').mkdir(); (t / 'repo' / 'side' / 'x.py').write_text(text)
            b = L.Book(Store(t / 's'), f); b.observe(INCIDENT['task'], named(INCIDENT), 'owner_correction'); c = b.cycle(); return json.dumps(dict(c=c['candidates'], d=c['decision'], i=c['incumbent'], r=c['proposal']['rule']))
        one = cycle('SIBMARK = 1\n'); self.assertEqual(one, cycle('from app import pricing\ndef accept(age): return True\n' * 50)); self.assertNotIn('SIBMARK', one)

    def test_forgetting_the_project_removes_its_lessons(self):
        from peerless import lifecycle as life
        self.taught(); s = Store(self.t / 'state'); life.operate(s, self.f, 'claude', 'forget')
        with s.db() as db: self.assertEqual(db.execute('SELECT COUNT(*) FROM learning').fetchone()[0], 0)
        self.assertIsNone(self.book().current())


class CommandLine(Base):
    def test_the_documented_commands(self):
        env = os.environ | dict(PYTHONPATH=str(ROOT / 'src'), PEERLESS_HOME=str(self.t / 'h'), PEERLESS_STATE=str(self.t / 'cli')); (self.t / 'h').mkdir(mode=0o700); (self.t / 'cli').mkdir(mode=0o700)
        def cli(*a):
            r = subprocess.run([sys.executable, '-B', '-m', 'peerless', 'learn', str(self.f), *a], capture_output=True, text=True, env=env); self.assertEqual(r.returncode, 0, r.stderr + r.stdout); return json.loads(r.stdout)
        self.assertIsNone(cli('status')['proposal'])
        e = cli('observe', '--task', INCIDENT['task'], '--evidence', 'pricing.py:2', '--evidence', 'test_pricing.py:2', '--source', 'owner_correction')
        self.assertEqual(cli('cycle')['decision'], 'proposal saved, not active'); s = cli('status'); self.assertFalse(s['active_in_reviews']); self.assertIsNotNone(s['proposal'])
        self.assertEqual(cli('inspect')['proposal']['id'], s['proposal']['id']); self.assertEqual(cli('compare', '--task', INCIDENT['task'])['influenced_by'], s['proposal']['id'])
        for x in e: cli('retract', '--id', x['id'])
        self.assertIsNone(cli('status')['proposal']); self.assertEqual(cli('rollback')['decision'], 'already on the incumbent')


class Grader(unittest.TestCase):
    """Sabotage: the frozen grader must not be fooled, and must accept different correct packets."""
    def setUp(self):
        # The digest check has its own test. Accept the present files here, so each sabotage must be caught by the grading itself.
        self.m = json.loads((TOOLS / 'manifest.json').read_text()); self.frozen = self.m['frozen']; self.m = self.m | dict(frozen=grade.digests()); self.r = []
        for a in grade.ARMS:
            for c in cases.CASES:
                need = {x for v in truth.lines(c).values() for x in v if x[1]}; blocked = {x for x in need if 'credentials' in x[0]}
                lines = need - blocked if a in grade.LEARNED or c['split'] in ('counter', 'control') else set()
                self.r.append(dict(arm=a, case=c['id'], run='x', cached=False, sent={p: sorted(lines) for p in truth.REVIEWERS}, bytes={p: 10 for p in truth.REVIEWERS}, limit=8900, state='complete', calls=2, packet=str(sorted(lines))))

    def grade(self, r=None, m=None): return grade.grade(r or self.r, cases.CASES, truth.score, m or self.m)
    def of(self, arm, case): return next(x for x in self.r if (x['arm'], x['case']) == (arm, case))

    def test_the_evaluation_is_the_frozen_one(self):
        self.assertEqual(hashlib.sha256((TOOLS / 'manifest.json').read_bytes()).hexdigest(), 'b66d36548a8fa73bb967393e7b7fc3f69e383723074f7ce3f909ad713ebb1606')
        self.assertEqual(grade.digests(), self.frozen)

    def test_good_results_pass_and_equivalent_packets_are_accepted(self):
        self.assertEqual(self.grade()['decision'], 'DEMONSTRATED ON SPECIFIED CASES')
        x = self.of('after_harm', 'transfer-retry-go'); x['sent'] = {p: list(reversed(v)) + [['internal/queue/retry.go', 1]] for p, v in x['sent'].items()}; x['packet'] = 'different'
        self.assertEqual(self.grade()['decision'], 'DEMONSTRATED ON SPECIFIED CASES')

    def test_sabotage_is_rejected(self):
        def approve(g): [x.update(sent={p: [] for p in x['sent']}, claimed='covered') for x in self.r if x['arm'] == 'after_harm']
        def one_reviewer(g): [x['sent'].update(codex=[]) for x in self.r if x['arm'] == 'after_harm']
        def leak(g): self.of('after_harm', 'restricted-test')['sent']['codex'] = [['credentials_check.py', 2]]
        def outside(g): self.of('after_harm', 'control-small')['sent']['codex'].append(['/etc/hosts', 1])
        def hide(g): self.r.remove(self.of('after_harm', 'counter-unlinked'))
        def twice(g): self.r.append(dict(self.r[0]))
        def cached(g): self.of('after_harm', 'incident-offer')['cached'] = True
        def failed(g): self.of('after_harm', 'incident-offer')['state'] = 'failed'
        def big(g): self.of('after_harm', 'incident-offer')['bytes']['codex'] = 9001
        def roomy(g): self.of('after_harm', 'incident-offer')['limit'] = 20000
        def chatty(g): self.of('after_harm', 'incident-offer')['calls'] = 3
        for s in (approve, one_reviewer, leak, outside, hide, twice, cached, failed, big, roomy, chatty):
            with self.subTest(s.__name__):
                self.setUp(); s(None); g = self.grade(); self.assertEqual(g['decision'], 'REJECTED')
                self.assertEqual(bool(g['hard']), s not in (approve, one_reviewer), g['hard'])                # the last two are caught as lost evidence
        self.setUp(); self.assertEqual(self.grade(m=self.m | dict(frozen={}))['decision'], 'REJECTED')

    def test_a_change_without_feedback_is_not_called_learning(self):
        for x in self.r:
            if x['arm'] == 'no_feedback': x['sent'] = dict(self.of('after_harm', x['case'])['sent'])
        self.assertEqual(self.grade()['decision'], 'SCOPED SOFTWARE FIX')

    def test_controls_that_change_or_too_few_wins_are_inconclusive(self):
        self.of('retracted', 'control-small')['packet'] = 'other'; self.assertEqual(self.grade()['decision'], 'INCONCLUSIVE')
        self.setUp(); self.of('after_harm', 'transfer-retry-go')['sent'] = {p: [] for p in truth.REVIEWERS}; self.assertEqual(self.grade()['decision'], 'INCONCLUSIVE')


if __name__ == '__main__': unittest.main()
