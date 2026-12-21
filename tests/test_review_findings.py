"""Claims from the independent review of this release, each as a test. Races are forced at the exact moment, not hoped for."""
import os, shutil, unittest, uuid
from unittest.mock import patch
from peerless import builds, staged
from peerless.evidence import Refused, config
from peerless.journal import Journal
from test_decision import A, B, C, D, Log, PAIR, issue, now
from test_staged import Repo
from test_work import Work

NEED = [dict(check='t', name='tests')]


class Rules(unittest.TestCase):
    def out(self, e, s, need=None): return D.decide(e, s, need)['decision']

    def test_an_optional_earlier_run_does_not_hide_a_required_check(self): self.assertEqual(self.out(Log().test(A, required=False).both('r', B), now(B), NEED), 'incomplete')

    def test_an_additional_program_never_shortens_the_list_of_reviewers(self):
        e = Log().ask('r', A, ['codex', 'claude']).ask('s', B, ['gemma'], extra=True).answer('s', 'gemma', B).end('s').ask('u', A, ['codex']).answer('u', 'codex', A).end('u'); self.assertEqual(self.out(e, now(A)), 'incomplete')

    def test_deleting_a_file_again_undoes_its_fix(self):
        def seen(e, i, **files): return e.add('scope.seen', identity=i, scope='staged', files=files, omitted=[])
        q = ['0', 'same']; e = seen(Log(), A, **{'q.py': q, 'p.py': ['1', None]}).add('review.requested', review='r', reviewers=PAIR, identity=A, scope='staged').answer('r', 'codex', A, 'changes', [issue(path='q.py', content='same')]).answer('r', 'antigravity', A).end('r')
        seen(e, B, **{'q.py': q}).add('review.requested', review='s', reviewers=PAIR, identity=B, scope='staged').answer('s', 'codex', B).answer('s', 'antigravity', B, closures=[dict(id='F-1', status='resolved', content='same')]).end('s')
        last = {'q.py': q, 'p.py': ['1', None], 'x.md': ['0', 'new']}; seen(e, C, **last).add('review.requested', review='t', reviewers=PAIR, identity=C, scope='staged').answer('t', 'codex', C).answer('t', 'antigravity', C).end('t')
        self.assertEqual(self.out(e, dict(state='ok', scope='staged', identity=C, observed=1.0, files=last, omitted=[])), 'incomplete')

    def test_joining_a_serious_issue_to_a_small_one_keeps_it_serious(self):
        e = Log().ask('r', A).answer('r', 'codex', A, 'changes', [issue('F-1', 'low'), issue('F-2', 'critical')]).answer('r', 'antigravity', A).end('r').add('finding.linked', id='F-2', same_as='F-1').both('s', B); self.assertEqual(self.out(e, now(B)), 'incomplete')

    def test_a_new_question_about_the_same_version_is_waited_for(self):
        e = Log().both('r', A).ask('s', A, ['codex']); self.assertEqual(self.out(e, now(A)), 'incomplete'); self.assertEqual(self.out(Log(e).fail('s', 'codex', A).end('s'), now(A)), 'verified')          # the earlier full answer still stands

    def test_a_dispute_outweighs_an_older_closure(self):
        gone = lambda s: dict(id='F-1', status=s, content='same'); f = {'app.py': ['0', 'same'], 'lib.py': ['0', 'good']}
        e = Log().add('scope.seen', identity=A, scope='staged', files=f | {'lib.py': ['0', 'bad']}, omitted=[]).add('scope.seen', identity=B, scope='staged', files=f, omitted=[]).add('scope.seen', identity=C, scope='staged', files=f | {'x.md': ['0', 'x']}, omitted=[])
        def ask(r, i, **k): e.add('review.requested', review=r, reviewers=PAIR, identity=i, scope='staged', **k)
        ask('r', A); e.answer('r', 'codex', A, 'changes', [issue(content='same')]).answer('r', 'antigravity', A).end('r'); ask('s', C); e.answer('s', 'codex', C).answer('s', 'antigravity', C).end('s')
        ask('t', C, focus=['F-1']); e.answer('t', 'codex', C, closures=[gone('persists')], focus=['F-1']).end('t'); ask('u', B, focus=['F-1']); e.answer('u', 'antigravity', B, closures=[gone('resolved')], focus=['F-1']).end('u'); ask('v', C, focus=['F-1']); e.answer('v', 'antigravity', C, closures=[gone('resolved')], focus=['F-1']).end('v')
        self.assertNotEqual(self.out(e, dict(state='ok', scope='staged', identity=C, observed=1.0, files=f | {'x.md': ['0', 'x']}, omitted=[])), 'verified')

    def test_local_rules_asked_together_with_an_assistant_are_not_forgotten(self):
        e = Log().ask('r', A, ['codex', 'local']).answer('r', 'codex', A).answer('r', 'local', A).end('r').ask('s', B, ['codex']).answer('s', 'codex', B).end('s'); self.assertEqual(self.out(e, now(B)), 'incomplete')


class Reading(Repo):
    def during(self, word, act, times=1):
        """Do something in the project right after Git answered one question."""
        real, left = staged.git, [times]
        def git(root, *a, **k):
            r = real(root, *a, **k)
            if word in a and left[0]: left[0] -= 1; act()
            return r
        p = patch.object(staged, 'git', git); p.start(); self.addCleanup(p.stop)

    def test_a_file_added_for_real_meanwhile_is_not_shown_empty(self):
        (self.app / 'new.txt').write_text('real content\n'); self.g('add', '-N', 'app/new.txt'); self.during('ls-files', lambda: self.g('add', 'app/new.txt'))
        s = self.scope(); self.assertEqual(s.blobs([s.now['app/new.txt'][1]]).popitem()[1] if 'app/new.txt' in s.now else b'real content\n', b'real content\n')
        self.assertTrue('app/new.txt' in s.now or any(o.get('path') == 'app/new.txt' for o in s.omitted))

    def test_a_commit_meanwhile_never_mixes_two_states(self):
        self.f.write_bytes(b'x = 1\ny = 0\n'); self.g('add', '.')
        def commit(): self.g('commit', '-qm', 'one'); self.f.write_bytes(b'x = 0\ny = 1\n'); self.g('add', '.')
        self.during('ls-tree', commit); s = self.scope(); data = s.blobs([s.base['app/expiry.txt'][1], s.now['app/expiry.txt'][1]]); self.assertEqual((data[s.base['app/expiry.txt'][1]], data[s.now['app/expiry.txt'][1]]), (b'x = 1\ny = 0\n', b'x = 0\ny = 1\n'))

    def test_an_index_that_never_rests_is_refused(self):
        n = [0]
        def again(): n[0] += 1; self.f.write_text(f'{n[0]}\n'); self.g('add', '.')
        self.during('ls-files', again, 99)
        with self.assertRaisesRegex(Refused, 'changing'): self.scope()

    def test_checks_on_working_files_get_the_pictures_on_disk(self):
        (self.app / 'a.png').write_bytes(b'\x89PNG old'); self.g('add', '.'); self.g('commit', '-qm', 'picture'); (self.app / 'a.png').write_bytes(b'\x89PNG new'); (self.app / 'b.png').write_bytes(b'\x89PNG extra'); staged.export(self.r, config(), self.t / 'out', side='working')
        self.assertEqual([(self.t / 'out/app' / n).read_bytes() for n in ('a.png', 'b.png')], [b'\x89PNG new', b'\x89PNG extra'])

    def test_a_link_on_disk_does_not_hide_what_is_staged(self):
        (self.r / 'sub').mkdir(); (self.r / 'sub/a.py').write_text('x = 1\n'); self.g('add', '.'); shutil.rmtree(self.r / 'sub'); away = self.t / 'away'; (away / '.git').mkdir(parents=True); (self.r / 'sub').symlink_to(away); self.assertIn('sub/a.py', self.scope().now)

    def test_many_large_files_are_shown_or_named(self):
        for n in range(4): (self.app / f'{n}.py').write_text('a = 1\n' * 580_000)
        self.g('add', '.'); self.g('commit', '-qm', 'large')
        for n in range(4): (self.app / f'{n}.py').write_text('a = 2\n' * 580_000)
        self.g('add', '.')
        with staged.View(self.r, config()) as v: shown = {p for p in v.lines}; named = {o.get('path') for o in v.describe()['omitted']}
        self.assertEqual({f'app/{n}.py' for n in range(4)} - shown - named, set()); self.assertTrue(shown)

    def test_a_sha256_repository_works(self):
        r = self.t / 'new'; r.mkdir(); self.g('init', '-q', '--object-format=sha256', '-b', 'main', cwd=r); (r / 'a.py').write_text('x = 1\n'); self.g('add', '.', cwd=r); self.g('commit', '-qm', 'one', cwd=r); (r / 'a.py').write_text('x = 2\n'); self.g('add', '.', cwd=r)
        with staged.View(r, config()) as v: self.assertEqual((v.folder / 'a.py').read_text(), 'x = 2\n'); self.assertEqual(v.lines, {'a.py': [[1, 1]]})

    def test_private_files_in_a_candidate_are_neither_read_nor_named(self):
        a, b = self.t / 'a', self.t / 'b'; a.mkdir(); b.mkdir(); (a / 'x.py').write_text('1\n'); (b / 'x.py').write_text('2\n'); (b / '.env').write_text('KEY=1\n'); p = staged.Pair(a, b, config(), 'build'); self.assertNotIn(b'KEY=1\n', p.own.values()); self.assertNotIn('.env', str(p.omitted) + str(p.other)); self.assertTrue(any(o.get('count') for o in p.omitted))


class Writing(Work):
    def setUp(self): super().setUp(); self.f.write_bytes(b'now <= expiry\n')
    def meta(self, m): return builds.meta(self.s, Journal(self.s, self.r).project, m['id'])
    def copy(self, m): return builds.home(self.s, Journal(self.s, self.r).project, m['id']) / 'work'
    def write(self, m, **k): return builds.integrate(self.s, self.r, 'claude', m, True, **k)
    def undo(self, m): return builds.rollback(self.s, self.r, 'claude', self.meta(m))

    def test_undo_goes_on_past_a_folder_in_the_way(self):
        (self.app / 'a.txt').write_text('a\n'); (self.app / 'b.txt').write_text('b\n'); m = self.build([dict(path=f'app/{n}.txt', action='write', old='', new='new\n') for n in 'ab']); self.write(m); (self.app / 'a.txt').unlink(); (self.app / 'a.txt').mkdir(); u = self.undo(m); self.assertEqual((self.app / 'b.txt').read_text(), 'b\n'); self.assertEqual(u['kept_because_edited_later'], ['app/a.txt'])

    def test_someone_who_edited_the_copy_cannot_approve_it(self):
        m = self.build(self.fix()); w = self.copy(m) / 'app/expiry.txt'; w.chmod(0o600); w.write_text('now < expiry  # mine\n'); m = self.meta(m); self.stand(m); m = self.meta(m); self.assertIn('claude', m['authors']); log = Journal(self.s, self.r)
        log.append(m['run'], 'review.requested', dict(review='x', reviewers=['claude'], identity=m['identity'], scope='build ' + m['id'], focus=[], task='')); log.append(m['run'], 'review.answered', dict(review='x', reviewer='claude', identity=m['identity'], scope='build ' + m['id'], coverage='full', disposition='approve', findings=[], closures=[])); self.assertNotEqual(self.stand(m)['decision'], 'verified')

    def test_the_agreed_check_must_have_run(self):
        m = self.build(self.fix(), checks_=['true']); self.inspect(m); self.assertEqual(self.stand(m)['decision'], 'incomplete')
        with self.assertRaisesRegex(Refused, 'not ready'): builds.integrate(self.s, self.r, 'claude', m)
        builds.check(self.s, self.r, 'claude', m); self.assertEqual(self.stand(m)['decision'], 'verified')

    def test_a_whole_file_edit_never_drops_lines_the_builder_could_not_see(self):
        (self.app / 'k.py').write_text('password = "hunter2hunter2"\nx = 1\n')
        for path in ('app/k.py', './app/k.py', 'app//k.py'):
            with self.subTest(path): m = self.build([dict(path=path, action='write', old='', new='x = 2\n')]); self.assertNotEqual(m['state'], 'produced')
        for n in range(8): (self.app / f'app{n}.py').write_text('deadline = 1\n' * 900)
        with patch.object(builds, 'material', side_effect=lambda *a, **k: dict(files=[], not_shown=['app/k.py'], other_files=1)): m = self.build([dict(path='app/k.py', action='write', old='', new='x = 2\n')]); self.assertNotEqual(m['state'], 'produced')

    def test_undo_works_once(self):
        m = self.build(self.fix()); self.write(m); self.undo(m); self.f.write_bytes(b'now < expiry\n')          # typed by the user this time
        with self.assertRaisesRegex(Refused, 'not in the project'): self.undo(m)
        self.assertEqual(self.f.read_bytes(), b'now < expiry\n')

    def test_whoever_built_it_is_an_author(self):
        m = builds.create(self.s, self.r, 'claude', 'Refuse at the deadline', ['codex'], ['app/'], 'working', ())[0]; sub = builds.subject(self.s, Journal(self.s, self.r).project, m)
        self.job(lambda p, x, n, c: dict(nonce=x['nonce'], summary='done', edits=self.fix(), deviations=[], unverified=[], blocked=''), task='Build ' + m['id'], scope='build', peer='antigravity', participation='single', subject=sub); self.assertNotIn('antigravity', builds.inspector(self.meta(m), ['codex', 'antigravity', 'claude']))

    def test_a_folder_swapped_for_a_link_is_not_followed(self):
        m = self.build(self.fix()); away = self.t / 'away'; away.mkdir(); (away / 'expiry.txt').write_text('not yours\n'); real = uuid.uuid4
        def swap():
            if not self.app.is_symlink(): self.app.rename(self.r / 'moved'); self.app.symlink_to(away)
            return real()
        with patch.object(builds.uuid, 'uuid4', swap):
            try: self.write(m)
            except (OSError, Refused): pass
        self.assertEqual([(p.name, p.read_text()) for p in away.iterdir()], [('expiry.txt', 'not yours\n')])

    def test_an_edit_between_the_check_and_the_write_is_kept(self):
        m = self.build(self.fix()); real = builds.save
        def save(store, project, x):
            real(store, project, x)
            if x.get('state') == 'integrating': self.f.write_bytes(b'typed just now\n')
        with patch.object(builds, 'save', save), self.assertRaises((OSError, Refused)): self.write(m)
        self.assertEqual(self.f.read_bytes(), b'typed just now\n')

    def test_only_the_version_that_was_judged_is_written(self):
        m = self.build(self.fix()); real = builds.standing
        def standing(*a):
            d = real(*a); w = self.copy(m) / 'app/expiry.txt'; w.chmod(0o600); w.write_text('swapped\n'); return d
        with patch.object(builds, 'standing', standing):
            try: self.write(m)
            except (OSError, Refused): pass
        self.assertNotEqual(self.f.read_bytes(), b'swapped\n')

    def test_an_edit_during_undo_is_kept(self):
        m = self.build(self.fix()); self.write(m); real = builds.state_of; left = [1]
        def state_of(*a):
            r = real(*a)
            if left[0]: left[0] = 0; self.f.write_bytes(b'typed during undo\n')
            return r
        with patch.object(builds, 'state_of', state_of): self.undo(m)
        self.assertEqual(self.f.read_bytes(), b'typed during undo\n')

    def test_a_rename_that_only_changes_letter_case_keeps_the_file(self):
        m = self.build(self.fix()); w = self.copy(m) / 'app'; w.chmod(0o700); (w / 'expiry.txt').rename(w / 'Expiry.txt'); m = self.meta(m); self.stand(m); m = self.meta(m)
        try: self.write(m)
        except Refused: self.assertEqual(self.f.read_bytes(), b'now <= expiry\n'); return          # refusing is fine, losing the file is not
        self.assertEqual([(p.name, p.read_bytes()) for p in self.app.iterdir() if p.name.lower() == 'expiry.txt'], [('Expiry.txt', b'now < expiry\n')]); self.undo(m); self.assertEqual([(p.name, p.read_bytes()) for p in self.app.iterdir() if p.name.lower() == 'expiry.txt'], [('expiry.txt', b'now <= expiry\n')])

    def test_a_pure_rename_in_letter_case_keeps_the_file(self):
        m = self.build([dict(path='app/n.txt', action='write', old='', new='n\n')]); w = self.copy(m) / 'app'; w.chmod(0o700); (w / 'expiry.txt').rename(w / 'Expiry.txt'); m = self.meta(m); self.stand(m); m = self.meta(m)
        try: self.write(m)
        except (Refused, OSError): pass
        self.assertTrue([p for p in self.app.iterdir() if p.name.lower() == 'expiry.txt' and p.read_bytes() == b'now <= expiry\n'], 'the file is gone')

    # second look, after the rewrite
    def test_an_edit_right_after_the_collision_check_is_kept(self):
        m = self.build(self.fix()); real = builds.collisions
        def collisions(*a): r = real(*a); self.f.write_bytes(b'typed just now\n'); return r
        with patch.object(builds, 'collisions', collisions), self.assertRaises(Refused): self.write(m)
        self.assertEqual(self.f.read_bytes(), b'typed just now\n')

    def test_deleting_first_does_not_get_around_withheld_lines(self):
        (self.app / 'k.py').write_text('password = "hunter2hunter2"\nx = 1\n'); w = dict(path='app/k.py', action='write', old='', new='x = 2\n')
        for first in (dict(path='app/k.py', action='delete', old='', new=''), dict(path='app/k.py', action='replace', old='x = 1', new='x = 3')):
            with self.subTest(first['action']): self.assertNotEqual(self.build([first, w])['state'], 'produced')

    def test_a_new_file_that_is_deleted_again_changes_nothing_else(self):
        m = self.build(self.fix() + [dict(path='app/tmp.txt', action='write', old='', new='x\n'), dict(path='app/tmp.txt', action='delete', old='', new='')]); self.assertEqual((m['state'], [x['path'] for x in m['changes']]), ('produced', ['app/expiry.txt']))

    def test_after_a_crash_the_same_build_can_be_written_again(self):
        (self.app / 'b.txt').write_text('old\n'); m = self.build([dict(path='app/b.txt', action='write', old='', new='new\n')] + self.fix())
        with patch.object(builds, '_rollback', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.write(m, fail=1)
        self.assertEqual(self.write(self.meta(m))['written'], ['app/b.txt', 'app/expiry.txt']); self.assertEqual((self.app / 'b.txt').read_text(), 'new\n')

    def test_a_failed_write_does_not_touch_files_it_never_reached(self):
        (self.app / 'b.txt').write_text('old\n'); m = self.build([dict(path='app/b.txt', action='write', old='', new='new\n')] + self.fix()); real = builds.put
        left = [1]
        def put(*a, **k):
            if left[0]: left[0] = 0; self.f.write_bytes(b'now < expiry\n'); raise OSError('disk')          # the user had the same idea, in the file that comes later
            return real(*a, **k)
        with patch.object(builds, 'put', put), self.assertRaises(OSError): self.write(m)
        self.assertEqual((self.f.read_bytes(), (self.app / 'b.txt').read_text()), (b'now < expiry\n', 'old\n'))

    def test_a_folder_moved_away_is_not_written_to(self):
        m = self.build(self.fix()); real, moved = os.replace, self.t / 'moved'
        with patch.object(builds, 'digest', side_effect=lambda x, d=builds.digest: (self.app.rename(moved) if x == b'now <= expiry\n' and self.app.exists() and builds.meta(self.s, Journal(self.s, self.r).project, m['id'])['state'] == 'integrating' else None, d(x))[1]):
            try: self.write(m)
            except (OSError, Refused): pass
        self.assertEqual((moved / 'expiry.txt').read_bytes(), b'now <= expiry\n'); self.assertIsNotNone(real)

    def test_making_a_file_runnable_can_be_undone(self):
        (self.app / 'run.sh').write_text('echo\n'); (self.app / 'run.sh').chmod(0o644); m = self.build(self.fix()); w = self.copy(m) / 'app/run.sh'; w.chmod(0o755); m = self.meta(m); self.stand(m); m = self.meta(m); mode = lambda: (self.app / 'run.sh').stat().st_mode & 0o777
        self.write(m); self.assertEqual(mode(), 0o755); self.undo(m); self.assertEqual(mode(), 0o644); self.assertEqual(self.f.read_bytes(), b'now <= expiry\n')


if __name__ == '__main__': unittest.main()
