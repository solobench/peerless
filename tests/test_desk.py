"""What the local page may do. Above all what must not happen: no sending, writing or running without a fresh preview."""
import json, time, unittest
from unittest.mock import patch
from peerless import brief, builds, checks, desk, peers, pixels, plans, room, trace, track
from peerless.evidence import PROVIDERS, Refused, digest
from peerless.journal import Journal
from test_adaptive import catalog
from test_staged import GOOD
from peerless.engine import run
from test_work import Work


class Base(Work):
    def setUp(self):
        super().setUp(); self.f.write_bytes(b'now <= expiry\n'); self.g('add', '.'); self.s.person = True; self.log = Journal(self.s, self.r); self.d = desk.Desk(self.s, self.r, 'claude', 'staged', self.log); self.sent = []
        self.patched = (patch.object(peers, 'available', return_value={x: None for x in PROVIDERS}), patch.object(brief, 'cache', return_value=catalog()), patch.object(self.s, 'start', side_effect=lambda *a, **k: self.sent.append((a, k)) or dict(job='j' + str(len(self.sent)), owner='o')), patch.object(self.s, 'spawn'))
        for p in self.patched: p.start()
        self.addCleanup(patch.stopall)
    def wait(self, key):
        end = time.time() + 60
        while time.time() < end:
            j = next(x for x in self.d.read('jobs', {})['jobs'] if x['id'] == key)
            if j['state'] != 'running': return j
            time.sleep(.05)
        self.fail('never finished')


class Gate(Base):
    def test_a_preview_sends_nothing_and_works_once(self):
        p = self.d.ask('review', {'with': ['codex', 'antigravity']}, ''); self.assertEqual(self.sent, []); self.assertTrue(p['sends']); self.assertEqual([r['reviewer'] for r in p['reviewers']], ['codex', 'antigravity']); self.assertEqual([f['path'] for f in p['files']], ['app/expiry.txt'])
        self.d.do(p['key']); self.assertEqual(len(self.sent), 1)
        with self.assertRaisesRegex(Refused, 'already used'): self.d.do(p['key'])
        self.assertEqual(len(self.sent), 1)

    def test_nothing_is_sent_when_anything_changed_since(self):
        def files(): self.f.write_bytes(b'now != expiry\n'); self.g('add', '.')
        def record(): self.log.append(self.log.current(), 'message', dict(text='news'))
        for name, change in (('files', files), ('records', record), ('time', None)):
            with self.subTest(name):
                p = self.d.ask('review', {'with': ['codex']}, '')
                if change: change()
                else: self.d.keys[p['key']]['until'] = time.time() - 1
                with self.assertRaises(Refused): self.d.do(p['key'])
                with self.assertRaises(Refused): self.d.do(p['key'])          # and the key is gone
        self.assertEqual(self.sent, [])

    def test_a_private_note_does_not_invalidate_a_preview_and_never_travels(self):
        self.log.current(); p = self.d.ask('review', {'with': ['codex']}, ''); room.note(self.s, self.r, 'PRIVATE-MARK-7', 'claude'); self.d.do(p['key']); self.assertEqual(len(self.sent), 1); self.assertNotIn('PRIVATE-MARK-7', json.dumps(self.sent, default=str) + json.dumps(p, default=str))

    def test_invented_and_foreign_keys(self):
        for key in ('', 'x' * 32, None):
            with self.assertRaises(Refused): self.d.do(key)
        with self.assertRaisesRegex(Refused, 'unknown action'): self.d.ask('delete_everything', {}, '')
        with self.assertRaisesRegex(Refused, 'unknown part'): self.d.read('__init__', {})


class Questions(Base):
    def test_a_question_never_counts_as_a_review(self):
        p = self.d.ask('question', {'text': 'What would settle this?', 'with': ['codex']}, ''); self.assertFalse(p['counts_as_review']); self.assertEqual(p['calls'], 1); self.d.do(p['key']); (a, k), = self.sent; self.assertTrue(k['subject']['question']); self.assertEqual(k['subject']['challenge']['claim'], 'What would settle this?')
        run = self.log.current(); room.answered(self.log, run, dict(job='j1', subject=k['subject'], rounds=[{'codex': dict(verdict='The test at the deadline.', closures=[])}], seats=['codex'], calls=[]), 'complete'); d = track.standing(self.s, self.r); self.assertEqual((d['decision'], d['reviewers']), ('incomplete', []))
        items = room.state(self.s, self.r)['items']; self.assertEqual([i['title'] for i in items if i['kind'] == 'challenge.answered'], ['Answers your question'])

    def test_a_debate_asks_two_who_do_not_see_each_other(self):
        p = self.d.ask('question', {'text': 'Is equality allowed?', 'with': ['codex', 'antigravity'], 'debate': True}, ''); self.d.do(p['key']); self.assertEqual(len(self.sent), 1); (a, k), = self.sent; self.assertEqual((a[5], k['participation'], k['mode'], k['blind']), ('', 'both', 'quick', True))          # one job with two blind seats

    def test_private_data_and_absent_reviewers(self):
        with self.assertRaisesRegex(Refused, 'private'): self.d.ask('question', {'text': 'password = hunter2hunter2', 'with': ['codex']}, '')
        with patch.object(peers, 'available', return_value={'codex': 'quota used up', 'claude': None, 'antigravity': None}), self.assertRaisesRegex(Refused, 'quota'): self.d.ask('question', {'text': 'Why?', 'with': ['codex']}, '')


class Local(Base):
    def test_a_typed_command_runs_only_after_its_preview(self):
        with patch.object(checks, 'run', side_effect=AssertionError('ran')): p = self.d.ask('check', {'command': 'grep -q "<=" app/expiry.txt', 'name': 'boundary'}, '')
        self.assertEqual((p['runs'], p['where'], checks.saved(self.s, self.r)), ('grep -q "<=" app/expiry.txt', 'staged', {})); job = self.d.do(p['key'])['job']; self.assertEqual(self.wait(job)['state'], 'done'); self.assertEqual([(c['name'], c['state']) for c in track.standing(self.s, self.r)['checks']], [('boundary', 'passed')])

    def test_a_failure_in_the_background_is_shown(self):
        key = self.d.later('Test', lambda: (_ for _ in ()).throw(Refused('no room left')))['job']; j = self.wait(key); self.assertEqual((j['state'], j['text']), ('failed', 'no room left'))

    def test_then_and_now_are_different_answers(self):
        checks.save(self.s, self.r, 'boundary', '! grep -q "<=" app/expiry.txt'); checks.record(self.s, self.r, '! grep -q "<=" app/expiry.txt', name='boundary'); then = self.log.events(self.log.current())[-1]['seq']; self.f.write_bytes(b'now < expiry\n'); self.g('add', '.'); checks.record(self.s, self.r, '! grep -q "<=" app/expiry.txt', name='boundary')
        old, new = self.d.read('moment', {'seq': then}), self.d.read('moment', {'seq': 10**9}); self.assertEqual([x['checks'][0]['state'] for x in (old, new)], ['failed', 'passed']); self.assertTrue(old['history']); self.assertEqual(old['decision'], 'changes_requested'); self.assertEqual(self.d.read('moment', {'seq': 0})['decision'], None); self.assertEqual(self.sent, [])

    def test_a_deleted_file_keeps_its_place_in_history(self):
        finding = dict(id='F-abc123', path='app/expiry.txt', line=1, severity='high', issue='equality', test='', anchor='', content='x', kind='source'); run = self.log.current(); now = track.observe(self.r, self.s.settings(self.r)); self.log.append(run, 'scope.seen', dict(identity=now['identity'], scope='staged', files=now['files'], omitted=[])); self.log.append(run, 'review.requested', dict(review='r', reviewers=['codex'], identity=now['identity'], scope='staged', focus=[], task='')); self.log.append(run, 'review.answered', dict(review='r', reviewer='codex', identity=now['identity'], scope='staged', coverage='full', disposition='changes', findings=[finding], closures=[]))
        self.assertEqual(self.d.read('claim', {'id': 'F-abc123'})['story'][0]['says'], 'reported'); (self.app / 'copy.txt').write_bytes(GOOD); self.f.unlink(); self.g('add', '-A'); c = self.d.read('claim', {'id': 'F-abc123'}); self.assertEqual(c['anchor'], 'gone'); self.assertEqual(c['moved_to'], 'app/copy.txt'); self.assertEqual(c['finding']['path'], 'app/expiry.txt')


class Seeing(Base):
    def test_films_at_another_speed_or_moment_are_not_compared(self):
        still = dict(width=4, height=4, frame=None, rate=None, frames=None); film = still | dict(frame=3, rate='24/1', frames=48)
        self.assertEqual(pixels.incomparable(still, still), ''); self.assertEqual(pixels.incomparable(film, film), '')
        for other, why in ((still, 'no common moment'), (film | dict(rate='30/1'), 'frames per second'), (film | dict(frame=4), 'different moments'), (film | dict(width=8), 'same size')):
            with self.subTest(why): self.assertIn(why, pixels.incomparable(film, other))

    def test_the_pixel_answer_names_no_cause_and_stays_in_the_folder(self):
        pixels.save_test_picture(self.r / 'a.png', 40, 30, [(5, 5, 10, 10, (200, 0, 0))]); pixels.save_test_picture(self.r / 'b.png', 40, 30, [(6, 5, 10, 10, (200, 0, 0))]); d = self.d.read('pixels', {'a': 'a.png', 'b': 'b.png'})
        self.assertEqual(d['incomparable'], ''); self.assertTrue(d['regions']); self.assertFalse(set(d) & {'cause', 'file', 'source'}); self.assertTrue(self.d.read('picture', {'path': 'a.png'})['data'].startswith('data:image/png;base64,'))
        for bad in ('../x.png', '/etc/hosts.png', '.env'):
            with self.subTest(bad), self.assertRaises((Refused, OSError)): self.d.read('picture', {'path': bad})

    def test_a_long_task_sends_only_its_newest_entries(self):
        run = self.log.current()
        for i in range(30): self.log.append(run, 'message', dict(text=f'entry {i}'))
        d = room.state(self.s, self.r, limit=10); self.assertEqual((len(d['items']), d['total']), (10, 30)); self.assertEqual(d['items'][-1]['text'], 'entry 29'); self.assertEqual(len(room.state(self.s, self.r)['items']), 30)

    def test_the_newest_answer_counts_in_a_very_long_task(self):
        run = self.log.current(); now = track.observe(self.r, self.s.settings(self.r)); self.log.append(run, 'scope.seen', dict(identity=now['identity'], scope='staged', files=now['files'], omitted=[]))
        with self.s.db() as db: db.executemany('INSERT INTO events VALUES(?,?,?,?,?,?,?,?)', [(run, 10 + i, f'm{i}', self.log.project, 'message', time.time(), 'you', '{"text":"x"}') for i in range(6000)])
        self.log.append(run, 'review.requested', dict(review='r', reviewers=['codex'], identity=now['identity'], scope='staged', focus=[], task='')); self.log.append(run, 'review.answered', dict(review='r', reviewer='codex', identity=now['identity'], scope='staged', coverage='full', disposition='changes', findings=[], closures=[]))
        self.assertEqual(track.standing(self.s, self.r)['decision'], 'changes_requested'); self.assertEqual(room.state(self.s, self.r, limit=3)['items'][-1]['kind'], 'review.answered')

    def test_an_unknown_connection_makes_the_recheck_larger(self):
        checks.save(self.s, self.r, 'boundary', 'true'); sure = self.d.read('impact', {'path': 'app/expiry.txt'}); self.assertEqual(sure['recheck']['checks'], ['boundary']); before = self.g('status', '--porcelain')
        with patch.object(trace, 'trace', return_value=dict(used_by=[], requirements=[], dynamic=['app/loader.py'])): unsure = self.d.read('impact', {'path': 'app/expiry.txt'})
        self.assertFalse(unsure['complete']); self.assertIn('Treat everything as affected', unsure['note']); self.assertEqual(unsure['recheck']['checks'], ['boundary']); self.assertEqual(self.g('status', '--porcelain'), before); self.assertEqual(self.sent, [])


class Deciding(Base):
    def test_a_saved_check_is_known_by_its_name(self):
        checks.save(self.s, self.r, 'boundary', 'grep -q "now < expiry" app/expiry.txt'); self.assertEqual(self.d.ask('settle', {'id': 'F-abc123', 'command': 'boundary'}, '')['runs'], 'grep -q "now < expiry" app/expiry.txt'); self.assertEqual(self.d.ask('settle', {'id': 'F-abc123', 'command': 'true'}, '')['runs'], 'true')


class Building(Base):
    def test_nobody_inspects_their_own_work_and_apply_asks_first(self):
        with self.assertRaisesRegex(Refused, 'builder'): self.d.ask('build', {'task': 'x', 'builders': []}, '')
        p = self.d.ask('build', {'task': 'Refuse at the deadline', 'builders': ['codex', 'antigravity'], 'files': ['app/']}, ''); self.assertEqual((p['calls'], p['may_change'], p['writes_project']), (2, ['app/'], False)); self.assertEqual(builds.every(self.s, self.log.project), []); made = self.d.do(p['key'])['builds']; self.assertEqual(len(made), 2); self.assertEqual(len(self.sent), 1)          # one at a time
        with self.assertRaisesRegex(Refused, 'did not write'): self.d.ask('inspect', {'id': made[0], 'by': 'codex'}, '')

    def test_an_uninspected_build_needs_a_second_deliberate_step(self):
        for p in self.patched: p.stop()
        made = self.build(self.fix())['id']; before = self.f.read_bytes()
        p = self.d.ask('apply', {'id': made}, ''); self.assertTrue(p['blocked'])
        with self.assertRaisesRegex(Refused, 'not ready'): self.d.do(p['key'])
        self.assertEqual(self.f.read_bytes(), before); p = self.d.ask('apply', {'id': made, 'anyway': 'yes'}, ''); self.assertTrue(p['blocked'])          # only a real true counts
        p = self.d.ask('apply', {'id': made, 'anyway': True}, ''); self.assertFalse(p['blocked']); self.f.write_bytes(b'mine\n')
        with self.assertRaises(Refused): self.d.do(p['key'])
        self.assertEqual(self.f.read_bytes(), b'mine\n'); self.f.write_bytes(before); self.d.do(self.d.ask('apply', {'id': made, 'anyway': True}, '')['key']); self.assertEqual(self.f.read_bytes(), b'now < expiry\n'); self.d.do(self.d.ask('undo', {'id': made}, '')['key']); self.assertEqual(self.f.read_bytes(), before)

    def test_a_plan_approval_is_for_exactly_this_text(self):
        (self.r / 'PLAN.md').write_text('# Plan: deadline\n## Goal\nRefuse at the deadline.\n## Acceptance checks\n- R1: is_open(10, 10) is False\n## Files\n- app/\n## Commands\n- `true`\n## Undo\nRevert.\n'); self.d.do(self.d.ask('plan_approve', {}, '')['key']); self.assertTrue(plans.status(self.s, self.r, 'PLAN.md')['approved'])
        p = self.d.ask('plan_save', {'text': (self.r / 'PLAN.md').read_text() + '\nOne more line.\n'}, ''); self.assertTrue(p['withdraws_approval']); self.d.do(p['key']); self.assertFalse(plans.status(self.s, self.r, 'PLAN.md')['approved'])
        p = self.d.ask('plan_save', {'text': 'mine\n'}, ''); (self.r / 'PLAN.md').write_text('edited in an editor\n')
        with self.assertRaisesRegex(Refused, 'meanwhile|changed'): self.d.do(p['key'])
        self.assertEqual((self.r / 'PLAN.md').read_text(), 'edited in an editor\n')

    def test_settings_accept_only_what_exists(self):
        for bad in ({'nonsense': 1}, {'reviewers': ['somebody']}, {'wait': 5}, {'look': {'a': 'x' * 50}}):
            with self.subTest(bad), self.assertRaises(Refused): self.d.ask('prefer', bad, '')



class Continuing(Base):
    def test_resume_keeps_the_place_and_asks_nobody(self):
        run = self.log.current(); offer = self.d.ask('handoff', {'to': 'codex', 'anchor': {'tab': 1, 'file': 'app/expiry.txt', 'claim': 'F-abc123', 'html': '<b>', 'extra': 'x' * 5000}}, ''); room.note(self.s, self.r, 'PRIVATE-MARK-8', 'claude'); made = self.d.do(offer['key']); self.assertNotIn('PRIVATE-MARK-8', json.dumps(made, default=str))
        given = next(e['data']['anchor'] for e in self.log.events(run) if e['kind'] == 'handoff.offered'); self.assertEqual(given, {'tab': 1, 'file': 'app/expiry.txt', 'claim': 'F-abc123'})
        got = self.d.do(self.d.ask('resume', {}, '')['key']); self.assertEqual((got['anchor'], got['changed_since_handoff'], got['task']), (given, False, run)); self.assertEqual(self.sent, [])
        self.f.write_bytes(b'now != expiry\n'); self.g('add', '.'); self.assertTrue(self.d.do(self.d.ask('resume', {}, '')['key'])['changed_since_handoff']); self.assertEqual(self.sent, [])

    def test_a_task_led_by_someone_else_is_not_taken_by_accident(self):
        run = self.log.current(); self.log.take(run, 'codex:another-window'); p = self.d.ask('resume', {}, ''); self.assertEqual(p['held_by'], 'codex'); self.assertGreater(p['seconds_left'], 0)
        with self.assertRaisesRegex(Refused, 'coordinating'): self.d.do(p['key'])
        self.assertEqual(self.d.do(self.d.ask('resume', {'force': True}, '')['key'])['owner'], 'claude')

    def test_comparing_policies_without_data_changes_nothing(self):
        before = self.d.read('learning', {}); got = self.d.do(self.d.ask('learn', {}, '')['key']); self.assertEqual(got['decision'], 'keep the incumbent'); self.assertNotIn('proposal', got); self.assertEqual(self.d.read('learning', {}), before); self.assertFalse(before['active_in_reviews'])



class Promise(Base):
    """What the person saw is what happens, or nothing happens."""
    def real(self): [p.stop() for p in self.patched[2:]]          # the real start, still without a worker process
    def last(self, *a): self.d.ask(*a); return list(self.d.keys.values())[-1]['go']
    def work(self, q, answer): run(self.s, self.r, q['caller'], q['job'], q['owner'], lambda p, x, n, c, *a: (dict(provider=p, nonce=x['nonce'], round=n, status='ok'), answer(p, x, n)))
    def plan(self, text='Refuse at the deadline.'): (self.r / 'PLAN.md').write_text(f'# Plan: deadline\n## Goal\n{text}\n## Acceptance checks\n- R1: is_open(10, 10) is False\n## Files\n- app/\n## Commands\n- `true`\n## Undo\nRevert.\n')

    def test_deleting_one_task_never_touches_another(self):
        a = self.d.do(self.d.ask('new', {'name': 'A'}, '')['key'])['run']; b = self.d.do(self.d.ask('new', {'name': 'B'}, '')['key'])['run']; p = self.d.ask('forget', {}, b); self.assertEqual((p['deletes']['tasks'], p['deletes']['name']), (1, 'B')); self.log.forget(b)
        with self.assertRaises(Refused): self.d.do(p['key'])
        with self.assertRaisesRegex(Refused, 'no longer exists'): self.d.ask('forget', {}, b)
        self.log.close(a)
        with self.assertRaisesRegex(Refused, 'no open task'): self.d.ask('forget', {}, '')
        self.assertEqual([r['id'] for r in self.log.runs()], [a])

    def test_an_action_stays_with_the_task_it_was_opened_for(self):
        a = self.d.do(self.d.ask('new', {'name': 'A'}, '')['key'])['run']; p = self.d.ask('forget', {}, ''); b = self.log.current(label='B'); self.log.append(b, 'message', dict(text='newest')); self.d.do(p['key']); self.assertEqual([r['id'] for r in self.log.runs()], [b]); self.assertNotEqual(a, b)
        with self.assertRaisesRegex(Refused, 'exists already'): self.d.do(self.d.ask('new', {'name': 'B'}, '')['key'])

    def test_a_plan_that_changed_is_neither_approved_nor_sent(self):
        for what, args in (('plan_approve', {}), ('plan_review', {'with': ['codex']})):
            with self.subTest(what):
                self.plan(); p = self.d.ask(what, args, ''); what == 'plan_approve' and self.assertIn('Refuse at the deadline.', p['plan']); self.plan('Accept everybody.')
                with self.assertRaisesRegex(Refused, 'something changed since'): self.d.do(p['key'])
                self.assertFalse(plans.status(self.s, self.r, 'PLAN.md')['approved']); self.plan(); go = self.last(what, args, ''); self.plan('Accept everybody.')          # also when it changes after the last look
                with self.assertRaisesRegex(Refused, 'plan changed'): go()
        self.assertEqual(self.sent, [])

    def test_a_build_starts_only_from_the_files_that_were_shown(self):
        how = 'build', {'task': 'Refuse at the deadline', 'builders': ['codex'], 'files': ['app/']}, ''; p = self.d.ask(*how); (self.app / 'unstaged.txt').write_text('typed meanwhile'); (self.r / 'app/expiry.txt').write_bytes(b'now < expiry and paid\n')
        with self.assertRaisesRegex(Refused, 'something changed since'): self.d.do(p['key'])
        go = self.last(*how); self.f.write_bytes(b'changed after the last look\n')
        with self.assertRaisesRegex(Refused, 'Nothing was sent'): go()
        self.assertEqual(self.sent, [])

    def test_the_worker_sends_nothing_when_the_files_moved_on(self):
        self.d.do(self.d.ask('review', {'with': ['codex']}, '')['key']); now = track.observe(self.r, self.s.settings(self.r))['identity']; self.assertEqual(self.sent[0][1]['expect'], dict(identity=now)); self.real()
        for label, expect, calls in (('same', dict(identity=now), 1), ('other version', dict(identity='0' * 64), 0), ('other file', dict(files={'app/expiry.txt': '0' * 64}), 0)):
            with self.subTest(label):
                asked = []; q = self.s.start(self.r, 'claude', 'Review only what I staged', '', 'project' if 'files' in expect else 'staged', 'codex', mode='quick', participation='single', memory='none', launch=False, label=label, expect=expect, **(dict(paths=['app/expiry.txt']) if 'files' in expect else {})); self.work(q, lambda p, x, n: asked.append(p) or self.reply(x, n)); self.assertEqual(len(asked), calls)
                if not calls: self.assertIn('Nothing was sent', json.dumps(self.s.view(self.r, 'claude', q['job'], 'detail')))

    def test_both_answers_of_a_debate_are_kept_and_neither_is_a_review(self):
        self.real(); p = room.ask_preview(self.s, self.r, 'claude', 'Is equality allowed?', ['codex', 'antigravity']); q = room.ask(self.s, self.r, 'claude', p, launch=False); key = self.log.current(); job = self.s.view(self.r, 'claude', q['job'], 'detail')
        with self.s.db() as db: owner = db.execute('SELECT owner FROM jobs WHERE id=?', (q['job'],)).fetchone()[0]
        self.work(dict(q, caller='claude', owner=owner), lambda p, x, n: self.reply(x, n, verdict=f'{p} thinks so')); got = [(e['data']['reviewer'], e['data']['verdict']) for e in self.log.events(key) if e['kind'] == 'challenge.answered']; self.assertEqual(sorted(got), [('antigravity', 'antigravity thinks so'), ('codex', 'codex thinks so')]); self.assertEqual(track.standing(self.s, self.r)['reviewers'], []); self.assertTrue(job)

    def test_a_refused_question_was_never_asked(self):
        self.log.current(); p = self.d.ask('question', {'text': 'Is equality allowed?', 'with': ['codex']}, ''); n = len(self.log.events(self.log.current()))
        with patch.object(self.s, 'start', side_effect=Refused('an active review already holds this project lease')), self.assertRaises(Refused): self.d.do(p['key'])
        self.assertEqual(len(self.log.events(self.log.current())), n)

    def test_a_question_says_what_goes_along_and_takes_no_coordinator_words(self):
        key = self.log.current(); room.say(self.s, self.r, 'COORDINATOR-SUMMARY', 'claude'); self.log.append(key, 'review.answered', dict(review='r', reviewer='antigravity', identity='x', scope='staged', coverage='full', disposition='approve', findings=[], closures=[], verdict='Gemini found nothing')); p = self.d.ask('question', {'text': 'Why?', 'with': ['codex']}, '')
        self.assertEqual([f['path'] for f in p['files']], ['app/expiry.txt']); self.assertEqual([x['said'] for x in p['earlier']], ['[name] found nothing']); self.assertNotIn('COORDINATOR', json.dumps(p)); self.d.do(p['key']); self.assertNotIn('COORDINATOR', json.dumps(self.sent, default=str))

    def test_a_change_that_is_too_large_says_so(self):
        self.real(); q = self.s.start(self.r, 'claude', 'Review only what I staged', '', 'staged', 'codex', mode='quick', participation='single', memory='none', launch=False); asked = []
        with patch.object(peers, 'prompt', return_value='x' * 60_000): self.work(q, lambda p, x, n: asked.append(p) or self.reply(x, n))
        r = track.standing(self.s, self.r)['reviewers'][0]; self.assertEqual(asked, []); self.assertIn('too large for one request', r['failed']); self.assertIn('Stage a smaller part', track.recovery(r['failed']))

    def test_a_file_that_everybody_imports_can_still_be_reviewed(self):
        """The changed lines always go along, the caller of the changed function too, and what does not fit is named."""
        self.real(); long = '# ' + 'a longer explanation ' * 12 + '\n'; core = ''.join(f'def part_{i}(x):\n    {long}    return x + {i}\n\n' for i in range(120)); (self.app / 'core.py').write_text(core)
        for n in range(40): (self.app / f'user_{n}.py').write_text('from app import core\n\n' + ''.join(f'def job_{n}_{i}(x):\n    {long}    return x\n\n' for i in range(60)) + ('def special(x): return core.part_99(x)\n' if n == 7 else ''))
        self.g('add', '.'); self.g('commit', '-qm', 'many users'); (self.app / 'core.py').write_text(core.replace('return x + 99\n', 'return x - 99\n')); self.g('add', '.'); got = []; q = self.s.start(self.r, 'claude', 'Review only what I staged', '', 'staged', 'codex', mode='quick', participation='single', memory='none', launch=False); self.work(q, lambda p, x, n: got.append(x) or self.reply(x, n)); self.assertEqual(len(got), 1)
        text = json.dumps(got[0]['evidence']['excerpts']); self.assertIn('return x - 99', text); self.assertIn('core.part_99(x)', text); self.assertLess(len(text), 16_000 * 3); notes = ' '.join(self.s.view(self.r, 'claude', q['job'], 'detail')['notices']); self.assertIn('39 files are linked to the change but do not seem to use what changed', notes)
        r = track.standing(self.s, self.r)['reviewers'][0]; self.assertEqual((r['state'], r['missing']), ('current', [])); self.assertTrue(r['left_out'])

    def test_more_reviewers_than_will_be_asked_are_refused(self):
        with self.assertRaisesRegex(Refused, 'one or two'): self.d.ask('review', {'with': list(PROVIDERS)}, '')

    def test_a_saved_check_shows_its_command(self):
        checks.save(self.s, self.r, 'unit', 'echo everything && true'); self.assertIn('unit: echo everything && true', self.d.ask('check', {}, '')['runs'])

    def test_reading_the_builds_never_writes(self):
        self.real(); m = self.build(self.fix()); project = self.log.project; before = self.f.read_bytes(); m.update(state='integrating', steps=[], at=0); builds.save(self.s, project, m)
        with builds.writing(self.s, project): self.assertEqual(self.d.read('builds', {})['builds'][0]['state'], 'writing'); builds.recover(self.s, self.r, 'claude'); self.assertEqual(builds.meta(self.s, project, m['id'])['state'], 'integrating')          # someone is writing: hands off
        self.assertEqual(self.d.read('builds', {})['builds'][0]['state'], 'integrating'); self.assertEqual(self.f.read_bytes(), before); self.assertFalse([e for e in self.log.events(m['run']) if e['kind'] == 'build.rolled_back'])
        with builds.writing(self.s, project), patch.object(builds.time, 'time', side_effect=[0, 0, 99, 99, 99]), self.assertRaisesRegex(Refused, 'another window'), builds.writing(self.s, project): pass

    def test_the_inspection_limit_is_checked_again_at_the_end(self):
        self.real(); m = self.build(self.fix()); [p.start() for p in self.patched[2:]]; go = [self.last('inspect', {'id': m['id']}, '') for _ in range(builds.INSPECTIONS + 1)]
        for f in go[:-1]: f()
        with self.assertRaisesRegex(Refused, 'Nothing was sent'): go[-1]()
        self.assertEqual(len(self.sent), builds.INSPECTIONS)

    def test_without_a_change_no_files_are_picked_behind_your_back(self):
        self.d.do(self.d.ask('review', {'with': ['codex']}, '')['key']); self.sent.clear(); key = self.log.current(); self.log.append(key, 'review.answered', dict(review='r', reviewer='antigravity', identity='x', scope='staged', coverage='full', disposition='approve', findings=[], closures=[], verdict='fine'), id='said'); self.g('commit', '-qm', 'all of it')
        for what, args in (('question', {'text': 'What does app/expiry.txt do?', 'with': ['codex']}), ('challenge', {'target': 'said'})):
            with self.subTest(what), self.assertRaisesRegex(Refused, 'no change to show'): self.d.ask(what, args, '')
        self.assertEqual(self.sent, [])

    def test_every_file_of_a_plan_review_is_the_one_that_was_shown(self):
        self.plan(); (self.r / 'PLAN.md').write_text((self.r / 'PLAN.md').read_text().replace('- app/', '- app/expiry.txt')); before = digest(self.f.read_bytes()); go = self.last('plan_review', {'with': ['codex']}, ''); p = self.d.ask('plan_review', {'with': ['codex']}, ''); self.assertIn('app/expiry.txt', [f['path'] for f in p['files']]); self.f.write_bytes(b'NOT SHOWN\n')
        with self.assertRaisesRegex(Refused, 'something changed'): self.d.do(p['key'])
        go(); self.assertEqual(self.sent[0][1]['expect']['files']['app/expiry.txt'], before)          # the worker then refuses

    def test_a_question_that_could_not_start_says_so(self):
        self.log.current(); p = self.d.ask('question', {'text': 'Why?', 'with': ['codex', 'antigravity'], 'debate': True}, '')
        with patch.object(self.s, 'spawn', side_effect=Refused('background launch failed')), self.assertRaises(Refused): self.d.do(p['key'])
        got = [e['data'] for e in self.log.events(self.log.current()) if e['kind'] == 'challenge.answered']; self.assertEqual(sorted(g['reviewer'] for g in got), ['antigravity', 'codex']); self.assertTrue(all('not sent' in g['verdict'] and g['result'] == 'undecided' for g in got))

    def test_a_question_whose_worker_died_is_closed(self):
        self.real(); p = room.ask_preview(self.s, self.r, 'claude', 'Why?', ['codex', 'antigravity']); q = room.ask(self.s, self.r, 'claude', p, launch=False); key = self.log.current(); track.settle(self.s, self.log, key); self.assertFalse([e for e in self.log.events(key) if e['kind'] == 'challenge.answered'])          # still alive
        with self.s.db() as db: db.execute("UPDATE jobs SET phase='interrupted',lease=0 WHERE id=?", (q['job'],))
        for _ in range(2): track.settle(self.s, self.log, key)
        self.assertEqual(sorted(e['data']['reviewer'] for e in self.log.events(key) if e['kind'] == 'challenge.answered'), ['antigravity', 'codex'])

    def test_two_confirmations_of_one_challenge_send_it_once(self):
        key = self.log.current(); self.log.append(key, 'review.answered', dict(review='r', reviewer='codex', identity='x', scope='staged', coverage='full', disposition='approve', findings=[], closures=[], verdict='fine'), id='said'); p = room.preview(self.s, self.r, 'claude', 'said')
        with patch.object(self.s, 'start', return_value=dict(job='same', state='queued', reused=True)), self.assertRaisesRegex(Refused, 'already used'): room.confirm(self.s, self.r, 'claude', p['preview'])
        self.assertFalse([e for e in self.log.events(key) if e['kind'] == 'challenge.sent'])          # the other one records it

    def test_nothing_goes_out_and_nothing_stays_when_the_record_fails(self):
        """Found by Codex: a full disk, or an entry that is not accepted, between making a job and starting it."""
        self.patched[2].stop(); key = self.log.current(); self.log.append(key, 'review.answered', dict(review='r', reviewer='codex', identity='x', scope='staged', coverage='full', disposition='approve', findings=[], closures=[], verdict='fine'), id='said'); real = Journal.append
        for what, args in (('question', {'text': 'Why?', 'with': ['codex']}), ('challenge', {'target': 'said'})):
            for how in (OSError('disk full'), 0):
                with self.subTest(what, how=str(how)):
                    def append(log, run, kind, *a, **k):
                        if kind not in ('message', 'challenge.sent'): return real(log, run, kind, *a, **k)
                        if how: raise how
                        return 0
                    p = self.d.ask(what, args, '')
                    with patch.object(Journal, 'append', append), self.assertRaises((OSError, Refused)): self.d.do(p['key'])
                    self.s.spawn.assert_not_called()
                    with self.s.db() as db: self.assertEqual([r[0] for r in db.execute('SELECT phase FROM jobs WHERE lease>0')], [])          # the folder is free again

    def test_an_inspection_that_never_left_does_not_use_up_a_round(self):
        self.real(); m = self.build(self.fix()); m['inspections'] = 1; builds.save(self.s, self.log.project, m); q = self.s.start(self.r, 'claude', 'Inspect this change', '', 'candidate', 'antigravity', mode='auto', participation='single', memory='none', launch=False, label=m['run'], authors=m['authors'], subject=builds.subject(self.s, self.log.project, m), expect=dict(identity='0' * 64)); self.work(q, lambda p, x, n: self.fail('sent')); self.assertEqual(builds.meta(self.s, self.log.project, m['id'])['inspections'], 0)


if __name__ == '__main__': unittest.main()
