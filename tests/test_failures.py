"""What happens when things break: damaged records, a full disk, killed processes, odd names and busy projects."""
import json, os, signal, sqlite3, subprocess, sys, threading, time, unittest
from pathlib import Path as P
from unittest.mock import patch
from peerless import builds, demo, engine, journal, lifecycle, peers, room, track
from peerless.engine import Store, run
from peerless.evidence import Refused, config
from peerless.journal import Journal
from test_staged import Repo


class Records(Repo):
    def test_a_damaged_last_event_is_skipped_and_visible(self):
        self.stage_bug(); self.review(); want = self.standing()['decision']; log = Journal(self.s, self.r); r = log.current()
        with self.s.db() as db: db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?)', (r, 9999, 'broken', log.project, 'review.answered', time.time(), 'claude', '{"review": "x", "revie'))
        self.assertEqual(self.standing()['decision'], want); self.assertIn('unreadable', [e['kind'] for e in log.events(r)]); self.assertTrue(room.state(self.s, self.r)['items'])

    def test_a_full_disk_loses_nothing_that_was_saved_and_claims_nothing(self):
        self.stage_bug(); self.review(); before = self.standing(); self.f.write_bytes(b'now <= expiry # 2\n'); self.g('add', '.'); real = Journal.append
        def full(me, run_, kind, *a, **k):
            if kind == 'review.answered': raise sqlite3.OperationalError('database or disk is full')
            return real(me, run_, kind, *a, **k)
        with patch.object(Journal, 'append', full):
            try: self.review(task='Review only what I staged, second time')
            except sqlite3.OperationalError: pass
        d = self.standing(); self.assertEqual(before['decision'], 'verified'); self.assertNotEqual(d['decision'], 'verified'); self.assertEqual(len([r for r in d['reviewers'] if r['version']]), 2)          # the earlier answers are still there

    def test_a_killed_worker_leaves_no_copy_and_no_false_result(self):
        self.stage_bug(); q = self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both'); code = f"import sys,time\nfrom pathlib import Path\nfrom peerless.engine import Store,run\nfrom peerless import registry\nsys.path.insert(0,{str(P(__file__).parent)!r})\nfrom test_adaptive import catalog\nregistry.read=lambda *a,**k:catalog()\ndef hang(*a): print('in call',flush=True); time.sleep(60)\nrun(Store(Path({str(self.t / 'state')!r})),{str(self.r)!r},'claude',{q['job']!r},{q['owner']!r},hang)"
        p = subprocess.Popen([sys.executable, '-B', '-c', code], stdout=subprocess.PIPE, text=True, env=os.environ | dict(PYTHONPATH=str(P(engine.__file__).parents[1]), PEERLESS_STATE=str(self.t / 'state'))); self.assertIn('in call', p.stdout.readline()); p.send_signal(signal.SIGKILL); p.wait()
        with self.s.db() as db: db.execute('UPDATE jobs SET lease=1')
        left = [x for x in (self.t / 'state').iterdir() if x.name.startswith('worker-view')]; self.assertTrue(left); [os.utime(x, (1, 1)) for x in left]; s = Store(self.t / 'state'); self.assertFalse([x for x in (self.t / 'state').iterdir() if x.name.startswith('worker-view')])          # swept at the next start
        d = track.standing(s, self.r); self.assertEqual({r['state'] for r in d['reviewers']}, {'failed'}); self.assertIn('uncertain', json.dumps(d['reasons']))

    def test_a_start_that_is_killed_halfway_can_start_again(self):
        self.stage_bug(); self.review(); want = self.standing()['identity']
        with self.s.db() as db: [db.execute('DROP TABLE ' + t) for t in ('commands', 'allowed')]                              # as an older version left it
        real = sqlite3.Connection.execute
        with patch.object(journal, 'init', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): Store(self.t / 'state')
        s = Store(self.t / 'state'); d = track.standing(s, self.r); self.assertEqual((d['identity'], d['decision']), (want, 'verified'))

    def test_a_deleted_task_stays_deleted_when_a_late_answer_arrives(self):
        self.stage_bug(); q = self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both')
        def late(p, payload, n, *a): Journal(self.s, self.r).forget(); return dict(provider=p, nonce=payload['nonce'], round=n, status='ok'), dict(nonce=payload['nonce'], verdict='x', findings=[], assumptions='', counterexample='', falsifier='', uncertainty='', stance='initial', requests=[], disposition='approve', closures=[])
        run(self.s, self.r, 'claude', q['job'], q['owner'], late); self.assertEqual(Journal(self.s, self.r).runs(), []); self.assertEqual(self.standing()['reviewers'], [])

    def test_deleting_shows_what_it_would_do_first(self):
        self.stage_bug(); self.review(); log = Journal(self.s, self.r); n = log.forget(dry=True); self.assertGreater(n['events'], 4); self.assertEqual(len(log.runs()), 1); self.assertEqual(log.forget()['events'], n['events']); self.assertEqual(log.runs(), [])

    def test_secrets_never_reach_the_records(self):
        self.stage_bug(); log = Journal(self.s, self.r); r = log.current(); log.append(r, 'message', dict(text='password = hunter2hunter2 and sk-abcdefghijk')); room.note(self.s, self.r, 'token: abcdefabcdef'); raw = b''.join(p.read_bytes() for p in (self.t / 'state').glob('reviews.sqlite3*')); self.assertNotIn(b'hunter2', raw); self.assertNotIn(b'sk-abcdef', raw); self.assertNotIn(b'abcdefabcdef', raw)


class Calls(Repo):
    def outcome(self, status=None, reply=None, **kw):
        def adapter(p, payload, n, *a):
            if p == 'antigravity' and status: return dict(provider=p, round=n, status=status), None
        self.review(adapter=adapter, **kw); return self.standing()

    def test_every_kind_of_failure_names_the_gap_and_the_next_step(self):
        for status, hint in {'blocked: CLI absent': 'Install', 'blocked: sign-in': 'Sign in', 'blocked: quota or rate limit': 'quota', 'timeout, uncertain completion': 'second charge', 'malformed or wrong nonce': 'format', 'blocked: model unavailable': 'models --refresh', 'blocked: effort rejected': 'effort', 'not connected': 'network'}.items():
            with self.subTest(status):
                self.stage_bug(); self.f.write_bytes(b'now <= expiry # ' + status.encode() + b'\n'); self.g('add', '.'); d = self.outcome(status); self.assertEqual(d['decision'], 'incomplete'); self.assertEqual({r['reviewer']: r['state'] for r in d['reviewers']}['codex'], 'current')          # the good answer is kept
                log = Journal(self.s, self.r); last = [e['data'] for e in log.events(log.current()) if e['kind'] == 'review.failed'][-1]; self.assertIn(hint, last['next']); self.assertEqual(last['accepted'], None if 'uncertain' in status else False)

    def test_two_reviews_at_once_are_refused_or_shared(self):
        self.stage_bug(); a = self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both'); self.assertTrue(self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both')['reused'])
        with self.assertRaisesRegex(Refused, 'already holds'): self.s.start(self.r, 'claude', 'Review only what I staged, differently', launch=False, memory='none', participation='both')

    def test_calls_are_reserved_once_across_processes(self):
        from peerless import meter
        t = meter.settings(); t = json.loads(json.dumps(t)); t['limits']['codex']['day'] = [3, 2000000, None]; got = []
        def take():
            try: meter.reserve(Store(self.t / 'state'), 'p', 'f', 'codex', 'm', 10, 10, t); got.append(1)
            except Refused: got.append(0)
        ts = [threading.Thread(target=take) for _ in range(8)]; [x.start() for x in ts]; [x.join() for x in ts]; self.assertEqual(sum(got), 3)

    def test_a_reviewer_cannot_start_reviewers(self):
        self.stage_bug()
        with patch.dict(os.environ, PEERLESS_CHILD='1'):
            with self.assertRaisesRegex(Refused, 'child'): self.s.start(self.r, 'claude', 'Review only what I staged', launch=False)


class Busy(Repo):
    def test_a_review_that_starts_or_checks_in_late_is_not_given_up(self):
        q = self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both')
        with self.s.db() as db: left = db.execute('SELECT lease FROM jobs WHERE id=?', (q['job'],)).fetchone()[0] - time.time()
        self.assertGreater(left, 150)          # 45 seconds were not enough on a Mac with a load above 500
        with self.s.db() as db: db.execute('UPDATE jobs SET lease=lease-100 WHERE id=?', (q['job'],))          # a minute and a half later nobody has touched it
        self.assertEqual(self.s.view(self.r, 'claude', q['job'])['state'], 'queued')
        with self.s.db() as db: db.execute('UPDATE jobs SET lease=? WHERE id=?', (time.time() - 1, q['job']))
        self.assertEqual(self.s.view(self.r, 'claude', q['job'])['state'], 'interrupted')          # and a dead one is still noticed

    def test_records_that_are_busy_once_do_not_end_the_check_ins(self):
        self.stage_bug()
        q = self.s.start(self.r, 'claude', 'Review only what I staged', launch=False, memory='none', participation='both'); real, failed, seen = self.s.db, [], []
        def db(*wait):
            if threading.current_thread() is not threading.main_thread() and threading.current_thread().name.endswith('(heartbeat)') and not failed: failed.append(1); raise sqlite3.OperationalError('database is locked')
            return real(*wait)
        def slow(p, *a):
            with real() as d: d.execute('UPDATE jobs SET lease=? WHERE id=?', (time.time() + 20, q['job']))
            end = time.time() + 10
            while time.time() < end:
                with real() as d: left = d.execute('SELECT lease FROM jobs WHERE id=?', (q['job'],)).fetchone()[0] - time.time()
                if failed and left > 60: seen.append(left); break
                time.sleep(.05)
            return dict(status='ok', actual_model='x'), None
        with patch.object(engine, 'BEAT', .1), patch.object(self.s, 'db', db): run(self.s, self.r, 'claude', q['job'], q['owner'], slow)
        self.assertTrue(failed); self.assertTrue(seen, 'the review stopped checking in after one busy moment')

    def test_a_blind_review_never_shows_what_another_reviewer_said(self):
        self.stage_bug(); path = self.g('diff', '--cached', '--name-only').decode().strip()
        def answer(p, payload, n, *a):
            found = [dict(severity='high', kind='correctness', path=path, line=1, issue='ONLY-CODEX-SAID-THIS', evidence='the changed line', impact='wrong result', fix='compare again', test='a case at the limit')] if p == 'codex' else []
            return dict(provider=p, nonce=payload['nonce'], round=n, status='ok'), dict(nonce=payload['nonce'], verdict='x', findings=found, assumptions='', counterexample='', falsifier='', uncertainty='', stance='initial' if n == 1 else 'uphold', requests=[], disposition='changes' if found else 'approve', closures=[])
        for task, blind in (('Review only what I staged', False), ('Review only what I staged', True), ('Give me a blind review of what I staged', False)):
            with self.subTest(task=task, blind=blind):
                self.s.history(self.r, 'claude', 'forget'); sent, q = self.review(adapter=answer, task=task, scope='staged', mode='standard', blind=blind); told = 'ONLY-CODEX-SAID-THIS' in json.dumps(sent)
                self.assertIn(self.s.view(self.r, 'claude', q['job'])['state'], ('complete', 'partial'))          # partial: the reviewers never agree
                self.assertEqual((len(sent) > 2, told), (True, True) if not blind and 'blind' not in task else (False, False))          # the first case proves that this test can see it

    def ask(self, **kw): self.stage_bug(); return self.s.start(self.r, 'claude', 'Review only what I staged', participation='both', **kw)
    def phases(self):
        with self.s.db() as db: return [tuple(r) for r in db.execute('SELECT phase, lease>? FROM jobs', (time.time(),))]

    def test_an_interrupted_start_frees_the_project_at_once(self):
        for where in ('peerless.track.opened', 'peerless.engine.Store.spawn'):
            with patch(where, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.ask()
            self.assertEqual(self.phases()[-1], ('cancelled', 0), where); self.f.write_bytes(b'now <= expiry # ' + where.encode() + b'\n'); self.g('add', '.')
        q = self.ask(launch=False); self.assertFalse(q.get('reused'))          # and the next one is a new one

    def test_a_worker_that_dies_is_noticed_at_once(self):
        q = self.ask(launch=False); self.s.watch(subprocess.Popen(['/usr/bin/false']), q['job'], q['owner']); self.assertEqual(self.phases(), [('interrupted', 0)])

    def test_a_worker_that_starts_at_the_last_moment_gets_its_full_time(self):
        q = self.ask(launch=False); left = []
        with self.s.db() as db: db.execute('UPDATE jobs SET lease=?', (time.time() + 3,))
        def look(p, *a):
            with self.s.db() as db: left.append(db.execute('SELECT lease FROM jobs').fetchone()[0] - time.time())
            return dict(status='ok', actual_model='x'), None
        run(self.s, self.r, 'claude', q['job'], q['owner'], look); self.assertGreater(min(left), 60)

    def test_busy_records_do_not_stop_a_call_that_is_running(self):
        q = self.ask(launch=False); real = self.s.db; asked = []
        def look(p, payload, n, c, stop, *a):
            def busy(*w): raise sqlite3.OperationalError('database is locked')
            with patch.object(self.s, 'db', busy): asked.append(stop())
            return dict(status='ok', actual_model='x'), None
        run(self.s, self.r, 'claude', q['job'], q['owner'], look); self.assertEqual(set(asked), {False})

    def test_nothing_about_the_project_goes_out_unless_asked(self):
        (self.r / 'other.txt').write_text('y\n'); self.g('commit', '-qam', 'MARKER-MESSAGE'); self.stage_bug(); (self.r / 'MARKER-NAME.txt').write_text('x'); sent = []
        def look(p, payload, *a): sent.append(json.dumps(payload)); return dict(status='ok', actual_model='x'), None
        for memory in ('auto', 'facts'):
            self.f.write_bytes(b'now <= expiry # ' + memory.encode() + b'\n'); self.g('add', str(self.f)); q = self.s.start(self.r, 'claude', 'Review only what I staged', participation='both', launch=False, memory=memory); sent.clear(); run(self.s, self.r, 'claude', q['job'], q['owner'], look)
            self.assertTrue(sent); self.assertEqual(any('MARKER' in x for x in sent), memory == 'facts', memory)          # the second round proves that the markers would be seen


class Terminal(unittest.TestCase):
    def setUp(self): self.e = demo.Example(); self.addCleanup(self.e.close); self.e.start()

    def test_plain_output_in_a_narrow_terminal(self):
        e = self.e; e.stage_bug(); e.env |= dict(COLUMNS='44', NO_COLOR='1'); e.peerless('review', '--yes', '--with', 'codex,gemini'); out = e.peerless('status').stdout; self.assertNotIn('\033', out); long = [l for l in out.splitlines() if len(l) > 52]; self.assertFalse(long, long); self.assertTrue(out.startswith('STOP  Changes requested'))

    def test_outside_a_repository_and_unknown_words(self):
        plain = self.e.folder / 'plain folder ü'; plain.mkdir(); r = subprocess.run([sys.executable, '-B', '-m', 'peerless', 'status'], cwd=plain, env=self.e.env, capture_output=True, text=True); self.assertEqual(r.returncode, 1); self.assertIn('not in a Git repository', r.stdout); self.assertNotIn('Traceback', r.stdout + r.stderr); self.assertEqual(self.e.peerless('review', '--with', 'nobody').returncode, 1); self.assertEqual(self.e.peerless('wat').returncode, 2)

    def test_ctrl_c_keeps_what_arrived(self):
        e = self.e; e.stage_bug(); e.env['PEERLESS_DEMO_DELAY'] = '25'; p = subprocess.Popen([sys.executable, '-B', '-m', 'peerless', 'review', '--yes', '--with', 'codex,gemini'], cwd=e.repo, env=e.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)); end = time.time() + 30          # also when the suite itself runs in the background, where shells switch Ctrl+C off
        while time.time() < end and not json.loads(e.peerless('live', '--json').stdout).get('activity'): time.sleep(0.3)
        pressed = time.time(); p.send_signal(signal.SIGINT); out, err = p.communicate(timeout=60); self.assertLess(time.time() - pressed, 20); self.assertIn('Stopped', err); self.assertNotIn('Traceback', err); self.assertNotEqual(json.loads(e.peerless('status', '--json').stdout)['decision'], 'verified')

    def test_ctrl_c_before_a_review_starts_is_not_an_error_page(self):
        code = 'from peerless import cli\ndef main(): raise KeyboardInterrupt\ncli.main = main; cli.run_cli()'; r = subprocess.run([sys.executable, '-B', '-c', code], env=self.e.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 130, r.stderr); self.assertIn('Stopped. See where things stand', r.stderr); self.assertNotIn('Traceback', r.stderr)

    def test_ctrl_c_while_the_program_is_still_loading(self):
        slow = 'import sys, os, signal\nclass Press:\n    def find_spec(self, name, *a):\n        if name == "peerless.engine": os.kill(os.getpid(), signal.SIGINT)\nsys.meta_path.insert(0, Press())\n'
        r = subprocess.run([sys.executable, '-B', '-c', slow + 'from peerless.cli import run_cli\nrun_cli()'], env=self.e.env, capture_output=True, text=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler)); self.assertEqual((r.returncode, r.stderr), (130, '\nStopped. Nothing was started.\n'))
        r = subprocess.run([sys.executable, '-B', '-c', 'import signal, peerless.cli\nprint(signal.getsignal(signal.SIGINT) is signal.default_int_handler)'], env=self.e.env, capture_output=True, text=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler)); self.assertEqual(r.stdout.strip(), 'True', r.stderr)          # and the usual behaviour is back afterwards

    def test_ctrl_c_just_outside_the_waiting_loop_cancels_the_review(self):
        from types import SimpleNamespace as N
        from unittest.mock import Mock, patch
        from peerless import commands
        store = Mock(); store.start.return_value = dict(job='J1')
        with patch.object(commands, 'wait', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): commands.send(store, '.', 'claude', ['codex'], 'staged', 'x', N(model=[], effort=[], blind=False, run='', anyway=False))
        store.view.assert_called_with('.', 'claude', 'J1', 'cancel')

    def test_without_history_nothing_stays(self):
        e = self.e; e.stage_bug(); e.peerless('setup', '--history', 'off'); r = e.peerless('review', '--yes', '--with', 'codex,gemini'); self.assertIn('Changes requested', r.stdout); self.assertEqual(json.loads(e.peerless('status', '--json').stdout)['reviewers'], []); self.assertIn('history is off', e.peerless('handoff', '--to', 'codex').stderr); db = sqlite3.connect(e.state / 'reviews.sqlite3'); self.assertEqual([db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('events', 'runs', 'jobs')], [0, 0, 0]); db.close()


if __name__ == '__main__': unittest.main()
