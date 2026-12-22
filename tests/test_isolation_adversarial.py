"""Attacks on folder isolation found while re-reviewing 5.3.0. Offline, disposable synthetic data.

SIBMARK marks anything that belongs to a neighbouring folder. Tests compare what is sent, and what is
read, for the same request while only the neighbour changes.
"""
import json, os, re, shutil, subprocess, tempfile, time, unicodedata, unittest
from pathlib import Path as P
from unittest.mock import patch
from test_adaptive import catalog
from peerless import evidence, lifecycle as life, live_evidence as live, meter, registry
from peerless.engine import Store, run
from peerless.evidence import Refused, pack, snapshot
from peerless.fixtures import fake


def git(root, *a):
    env = {'PATH': '/usr/bin:/bin', 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1',
           'GIT_AUTHOR_DATE': '2026-01-01T00:00:00Z', 'GIT_COMMITTER_DATE': '2026-01-01T00:00:00Z'}
    r = subprocess.run(['/usr/bin/git', '-c', 'user.name=T', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', *a],
                       cwd=root, capture_output=True, text=True, env=env)          # no clean-up by Git in the background while a test commits or deletes the folder
    if r.returncode: raise AssertionError(f'git {" ".join(a)[:80]} ended with {r.returncode}: {r.stderr.strip()[:400]}')


class Base(unittest.TestCase):
    def setUp(self):
        p = patch.object(registry, 'read', return_value=catalog()); p.start(); self.addCleanup(p.stop)
        self.build()

    def build(self, content='one', message='SIBMARK work', branch='main', note=None):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.t = P(d.name).resolve(); self.repo = self.t / 'repo'; self.a = self.repo / 'app_a'; self.b = self.repo / 'app_b'
        self.a.mkdir(parents=True); self.b.mkdir()
        (self.a / 'quote.py').write_text('def accept(age):\n    return age <= 5\n')
        (self.a / 'test_quote.py').write_text('from quote import accept\nassert not accept(5)\n')
        (self.b / 'sibmark.py').write_text(f'SIBMARK = "{content}"\n')
        git(self.repo, 'init', '-q', '-b', branch); git(self.repo, 'add', '-A'); git(self.repo, 'commit', '-qm', 'Start')
        (self.b / 'sibmark.py').write_text(f'SIBMARK = "{content} two"\n'); git(self.repo, 'commit', '-qam', message)
        (self.b / f'sibmark_{content}.py').write_text('x = 1\n')
        (self.a / 'quote.py').write_text('def accept(age):\n    return age <= 5  # edited\n')
        self.s = Store(self.t / 'state')
        if note: self.op(self.b, 'checkpoint', kind='decision', task=note, paths=['sibmark.py'])

    def op(self, root, action='open', p='claude', **kw):
        return life.operate(self.s, root, p, action, **kw)

    def facts(self, root, level='full'):
        project = self.op(root)['binding']['project']
        with self.s.db() as db: return life.review_facts(db, project, root, level)

    def sent(self, root, task='Ask both to review my changes', **kw):
        out = []
        def spy(p, payload, phase, *rest):
            out.append((phase, p, json.loads(json.dumps(payload)))); return fake(p, payload, phase, *rest)
        q = self.s.start(root, 'claude', task, '', launch=False, **({'participation': 'both'} | kw))
        run(self.s, root, 'claude', q['job'], q['owner'], spy)
        return out, q['job']


class Neighbours(Base):
    def test_a_rename_across_the_boundary_reveals_nothing(self):
        git(self.repo, 'stash', '-q')
        git(self.repo, 'mv', 'app_b/sibmark.py', 'app_a/moved.py'); git(self.repo, 'commit', '-qm', 'SIBMARK moved here')
        f = self.facts(self.a)
        self.assertNotIn('SIBMARK', json.dumps(f).upper())
        self.assertIn('moved.py', json.dumps(f['recent_commits']))                     # control: own file still listed

    def test_the_privacy_filter_and_the_folder_boundary_are_separate_protections(self):
        """The filter blocks one harmless message. The other passes it, so only the boundary can keep it out of app_a."""
        from peerless.evidence import scrub
        self.assertEqual([scrub(m)[1] > 0 for m in ('SIBMARK secret plan', 'SIBMARK launch plan')], [True, False])
        for m in ('SIBMARK secret plan', 'SIBMARK launch plan'):
            (self.a / 'quote.py').write_text(f'x = "{m[8]}"\n'); (self.b / 'sibmark.py').write_text(f'y = "{m[8]}"\n'); git(self.repo, 'commit', '-qam', m)
        whole = [c['subject'] for c in self.facts(self.repo)['recent_commits']]
        self.assertIn('SIBMARK launch plan', whole); self.assertNotIn('secret plan', json.dumps(whole))          # the branch ran and the filter worked
        own = self.facts(self.a)['recent_commits']; self.assertGreaterEqual(len(own), 2); self.assertEqual({c['subject'] for c in own}, {None})

    def test_changing_only_the_neighbour_changes_nothing_that_is_sent(self):
        def packets(**kw):
            self.build(**kw); out, job = self.sent(self.a, memory='full')
            with self.s.db() as db: j = json.loads(db.execute('SELECT data FROM jobs WHERE id=?', (job,)).fetchone()[0])
            rows = [{k: v for k, v in d.items() if k != 'nonce'} | {'p': p, 'n': n} for n, p, d in sorted(out, key=lambda x: x[:2])]
            return re.sub(r'\b\d\d:\d\d\b', 'HH:MM', json.dumps(rows, sort_keys=True)), (j['manifest']['snapshot'], j['stop_reason'], j['findings'], j['evidence_ids'])
        first = packets(content='one', message='SIBMARK one', branch='main', note='SIBMARK decision')
        second = packets(content='changed', message='something else entirely', branch='sibmark-branch')
        self.assertEqual(first, second)
        self.assertIn('quote.py', first[0])                                            # control: evidence arrived

    def test_neighbour_names_and_bytes_are_never_read(self):
        seen = []; real_git, real_open = evidence.git, os.open
        def spy_git(*a, **kw):
            out = real_git(*a, **kw); seen.append(out); return out
        def spy_open(path, *a, **kw):
            seen.append(os.fsdecode(path) if isinstance(path, (str, bytes, os.PathLike)) else ''); return real_open(path, *a, **kw)
        with patch.object(evidence, 'git', spy_git), patch.object(life, 'git', spy_git), patch.object(live, 'git', spy_git), patch.object(os, 'open', spy_open):
            self.sent(self.a, memory='full')
        self.assertTrue(any('quote.py' in x for x in seen))                            # control: the spy sees reads
        self.assertEqual([x[:80] for x in seen if 'SIBMARK' in x.upper()], [])

    def test_a_neighbours_commit_does_not_make_a_review_stale(self):
        c = self.s.settings(self.a); before = snapshot(self.a, 'x', 'project', c)[0]['snapshot']
        (self.b / 'sibmark.py').write_text('SIBMARK = 9\n'); git(self.repo, 'commit', '-qm', 'SIBMARK', '--', 'app_b/sibmark.py')
        self.assertEqual(before, snapshot(self.a, 'x', 'project', c)[0]['snapshot'])
        (self.a / 'quote.py').write_text('def accept(age):\n    return age < 5\n')
        self.assertNotEqual(before, snapshot(self.a, 'x', 'project', c)[0]['snapshot'])  # control: own change counts


class Links(Base):
    def test_a_folder_swapped_for_a_link_before_the_read_is_refused(self):
        d = self.a / 'dir'; d.mkdir(); (d / 'x.py').write_text('y = 1\n'); swapped = []
        real = evidence.readfile
        def swap(root, rel):
            if rel == 'dir/x.py' and not d.is_symlink(): shutil.rmtree(d); d.symlink_to(self.b); (self.b / 'x.py').write_text('SIBMARK = 1\n'); swapped.append(1)
            return real(root, rel)
        with patch.object(evidence, 'readfile', swap):
            try: got = json.dumps(snapshot(self.a, 'review everything', 'project', self.s.settings(self.a))[1:])
            except Refused: got = ''                                                   # refusing the whole capture is safe too
        self.assertTrue(swapped); self.assertNotIn('SIBMARK', got)
        with self.assertRaises((Refused, OSError)): real(self.a, 'dir/x.py')           # the reader itself will not follow it
        self.assertIn('accept', real(self.a, 'quote.py'))                              # control

    def test_live_evidence_checks_again_on_every_read(self):
        d = self.a / 'dir'; d.mkdir(); (d / 'x.py').write_text('y = 1\n'); (self.b / 'x.py').write_text('SIBMARK = 1\n')
        with live.Resolver(self.a, self.s.settings(self.a)) as r:
            self.assertIn('y = 1', str(r.read('dir/x.py')[0]))                  # control
            shutil.rmtree(d); d.symlink_to(self.b)
            with self.assertRaises(Refused): r.read('dir/x.py')

    def test_relative_and_malformed_git_links_are_refused_before_any_memory_is_opened(self):
        for text in ('gitdir: ../.git/modules/x', 'gitdir: ../../elsewhere', 'nonsense', 'gitdir: '):
            self.build(); (self.a / '.git').write_text(text + '\n')
            with self.assertRaisesRegex(Refused, 'unrecognized gitdir'): self.op(self.a)
            with self.s.db() as db: self.assertEqual(db.execute('SELECT count(*) FROM projects').fetchone()[0], 0)


class BlindAndSettings(Base):
    def test_every_unknown_memory_setting_is_refused_and_valid_ones_work(self):
        for bad in ('off', 'FACTS', '', None, [], {}, 0, True, 'archive', 'facts '):
            with self.assertRaises(Refused, msg=repr(bad)): self.s.start(self.a, 'claude', 'Ask both to review my changes', '', launch=False, memory=bad)
        for good, expected in (('none', False), ('facts', True), ('full', True)):
            self.build(); out, _ = self.sent(self.a, memory=good)
            self.assertEqual('project_facts' in out[0][2], expected, good)

    def test_blind_reviews_get_no_earlier_results_and_follow_ups_stay_blind(self):
        self.op(self.a, 'handoff', provider='codex', task='HANDMARK look at quote', paths=['quote.py'])
        self.sent(self.a)                                                              # an ordinary review leaves check results
        out, _ = self.sent(self.a, 'Ask both to review the boundary once more', memory='facts')
        self.assertIn('Previous static checks', json.dumps(out[0][2]))                 # control: with project memory they are reused
        self.assertIn('HANDMARK', json.dumps(out[0][2]))
        out, _ = self.sent(self.a, 'Ask both to review the boundary again')                 # nobody asked for project memory
        self.assertNotIn('Previous static checks', json.dumps(out)); self.assertNotIn('HANDMARK', json.dumps(out))
        for memory in ('auto', 'facts', 'full'):                                             # and blind wins over a setting
            out, job = self.sent(self.a, 'Ask Codex for a blind review of the boundary', participation='auto', memory=memory)
            self.assertNotIn('Previous static checks', json.dumps(out)); self.assertNotIn('HANDMARK', json.dumps(out))
        out, _ = self.sent(self.a, 'Ask Codex one more question about the boundary', parent=job, participation='auto')
        self.assertTrue(out); self.assertNotIn('HANDMARK', json.dumps(out))


class PeerFindings(Base):
    """Found by Codex and Gemini in the independent review of exactly 5.3.0."""
    def test_notes_about_files_now_in_a_nested_repository_or_ignored_are_withheld(self):
        for change in ('nested', 'ignored'):
            self.build(); (self.a / 'sub').mkdir(); (self.a / 'sub/x.py').write_text('x = 1\n')
            git(self.repo, 'add', 'app_a/sub'); git(self.repo, 'commit', '-qm', 'sub', '--', 'app_a/sub')
            self.op(self.a, 'checkpoint', kind='decision', task='MIXED remark', paths=['quote.py', 'sub/x.py'])
            self.assertIn('MIXED', json.dumps(self.facts(self.a)))                     # control
            project = self.op(self.a)['binding']['project']
            if change == 'nested': git(self.a / 'sub', 'init', '-q')
            else: (self.a / '.gitignore').write_text('sub/\n')
            with self.s.db() as db: f = life.review_facts(db, project, self.a, 'full')  # as a review does: nothing reopened in between
            self.assertNotIn('MIXED', json.dumps(f), change)
            if change == 'nested': self.assertNotIn('sub/x.py', json.dumps(f))

    def test_the_facts_builder_itself_refuses_unknown_levels(self):
        project = self.op(self.a)['binding']['project']
        for level in ('off', None, '', 'FACTS', [], True):
            with self.s.db() as db, self.assertRaises(Refused, msg=repr(level)): life.review_facts(db, project, self.a, level)

    def test_a_note_is_bound_to_the_bytes_that_were_checked(self):
        real = evidence.readfile; reads = []
        def count(root, rel): reads.append(rel); return real(root, rel)
        with patch.object(life, 'readfile', count, create=True):
            self.op(self.a, 'checkpoint', kind='decision', task='Once', paths=['quote.py'])
        self.assertEqual(reads, [])                                                    # no second, separate read
        note = self.op(self.a, 'recover')['memory'][0]
        self.assertEqual(note['dependencies']['quote.py'], evidence.digest((self.a / 'quote.py').read_bytes()))


class Crowding(Base):
    def test_inaccessible_notes_never_hide_an_allowed_one(self):
        self.op(self.a, 'checkpoint', kind='decision', task='USEFUL remark', paths=['quote.py']); before = self.facts(self.a)['notes']
        project = self.op(self.a)['binding']['project']
        with self.s.db() as db:
            row = dict(db.execute('SELECT * FROM memory_records WHERE project=?', (project,)).fetchone())
            for i in range(400):
                new = row | dict(id=f'x{i}', body=f'general remark {i}', dependencies='{}', created=time.time() + i / 1000)
                db.execute(f"INSERT INTO memory_records({','.join(new)}) VALUES({','.join('?' * len(new))})", tuple(new.values()))
        self.assertEqual(self.facts(self.a)['notes'], before); self.assertEqual(len(before), 1)

    def test_commits_of_an_independent_subfolder_never_hide_the_folders_own(self):
        git(self.repo, 'stash', '-q'); kid = self.a / 'kid'; kid.mkdir(); (kid / 'k.py').write_text('k = 0\n')
        git(self.repo, 'add', '-A'); git(self.repo, 'commit', '-qm', 'kid'); self.op(kid, 'nested')
        before = [c['files'] for c in self.facts(self.a)['recent_commits']]
        for i in range(60): git(self.repo, 'commit', '-q', '--allow-empty', '-m', 'e'); (kid / 'k.py').write_text(f'k = {i + 1}\n'); git(self.repo, 'commit', '-qam', f'kid {i}')
        self.assertEqual([c['files'] for c in self.facts(self.a)['recent_commits']], before); self.assertTrue(before)

    def test_thousands_of_withheld_commits_do_not_hide_an_allowed_one(self):
        (self.t / 'solo').mkdir(); solo = self.t / 'solo'; git(solo, 'init', '-q', '-b', 'main')
        lines = []
        for i in range(2600):                                      # fast-import: one shareable commit, then withheld ones
            name, text = ('own.py', 'x = 1\n') if not i else ('credentials.txt', f'{i}\n')
            lines.append(f'commit refs/heads/main\ncommitter T <t@example.invalid> {1700000000 + i} +0000\ndata 4\nwork\nM 100644 inline {name}\ndata {len(text)}\n{text}')
        subprocess.run(['/usr/bin/git', 'fast-import', '--quiet'], cwd=solo, input=''.join(lines).encode(), check=True, capture_output=True, env={'PATH': '/usr/bin:/bin'}); git(solo, 'reset', '-q', '--hard')
        f = self.facts(solo); self.assertEqual([c['files'] for c in f['recent_commits']], [['own.py']]); self.assertNotIn('credentials', json.dumps(f))

    def test_a_git_that_is_too_slow_leaves_a_visible_gap_not_a_failure(self):
        self.op(self.a, 'checkpoint', kind='decision', task='KEPT remark', paths=['quote.py']); real = life.git
        def slow(root, *a, **k):
            if 'log' in a: raise subprocess.TimeoutExpired('git', 14)
            return real(root, *a, **k)
        with patch.object(life, 'git', slow): f = self.facts(self.a)
        self.assertEqual((f['git_history'], f['recent_commits'], [n['note'] for n in f['notes']]), ('incomplete', [], ['KEPT remark'])); self.assertNotIn('git_history', self.facts(self.a))

    def test_better_matching_blocked_notes_do_not_change_search_order(self):
        self.op(self.a, 'checkpoint', kind='decision', task='zebra plan', paths=['quote.py'])
        for i in range(3): self.op(self.a, 'checkpoint', kind='decision', task=f'recent remark {i}', paths=['quote.py'])
        order = lambda: [n['note'] for n in self.op(self.a, 'recover', task='zebra')['memory']]
        before = order(); (self.a / 'tmp.py').write_text('t = 1\n')
        for i in range(40): self.op(self.a, 'checkpoint', kind='decision', task=f'zebra zebra zebra {i}', paths=['tmp.py'])
        (self.a / 'tmp.py').unlink()
        self.assertEqual(order(), before); self.assertEqual(before[0], 'zebra plan')


class Size(Base):
    def test_limit_is_in_bytes_and_exact_at_the_boundary(self):
        base = dict(memory='full', notes=[dict(note='界' * 50)], activity=[], recent_commits=[], uncommitted_files=[])
        size = len(pack(base).encode())
        self.assertNotEqual(size, len(pack(base)))                                     # the case that used to slip through
        for limit, kept in ((size + 1, 1), (size, 1), (size - 1, 0)):
            f = life.fit_facts(base, limit); self.assertEqual(len(f['notes']), kept, limit)
            self.assertEqual('omitted_for_size' in f, not kept)
        self.assertEqual(len(base['notes']), 1)                                        # input is not modified

    def test_multibyte_notes_fit_and_the_omission_is_visible_without_content(self):
        for i in range(12): self.op(self.a, 'checkpoint', kind='decision', task='界' * 280 + str(i), paths=['quote.py'])
        f = self.facts(self.a); self.assertLessEqual(len(pack(f).encode()), 2400); self.assertTrue(f['notes'])
        self.assertEqual(f['omitted_for_size']['notes'], 12 - len(f['notes']))
        self.assertEqual({type(v) for v in f['omitted_for_size'].values()}, {int})

    def test_facts_never_cost_a_review_its_evidence(self):
        for i in range(12): self.op(self.a, 'checkpoint', kind='handoff', provider='codex', task='界' * 250 + str(i), paths=['quote.py'])
        (self.a / 'quote.py').write_text('\n'.join(f'value_{i} = compute({i})  # changed line with some padding text' for i in range(560)) + '\n')
        for i in range(8): self.op(self.a, 'checkpoint', kind='decision', task='界' * 280 + str(i), paths=['quote.py'])
        for memory in ('none', 'full'):
            out, job = self.sent(self.a, 'Ask both to review my changes. ' + 'Check each value carefully. ' * 50, memory=memory)
            with self.s.db() as db: j = json.loads(db.execute('SELECT data FROM jobs WHERE id=?', (job,)).fetchone()[0])
            self.assertFalse([x for x in j['missing'] if 'exceeds context' in x], memory); self.assertTrue(out, memory)


class Identity(Base):
    def test_letter_case_and_unicode_spelling_are_one_folder(self):
        name = unicodedata.normalize('NFC', 'Käfig'); folder = self.repo / name; folder.mkdir(); (folder / 'q.py').write_text('q = 1\n'); (folder / 'Kid').mkdir(); (folder / 'Kid/k.py').write_text('k = 1\n')
        self.op(folder, 'checkpoint', kind='decision', task='SAME remark', paths=['q.py', 'Kid/k.py']); self.op(folder / 'Kid', 'nested')
        for other in (self.repo / unicodedata.normalize('NFD', name), self.repo / name.upper()):
            if not other.exists(): continue
            same = evidence.root_of(other)
            self.assertEqual(self.op(same)['binding']['project'], self.op(folder)['binding']['project'])
            self.assertEqual(self.s.settings(same)['boundaries'], ['Kid'])
            self.assertNotIn('SAME', json.dumps(self.facts(same)))                     # one of its files is now off limits

    def test_a_recreated_folder_and_a_copy_start_empty(self):
        self.op(self.a, 'checkpoint', kind='decision', task='OLDLIFE', paths=['quote.py'])
        shutil.copytree(self.a, self.repo / 'copy'); self.assertNotIn('OLDLIFE', json.dumps(self.op(self.repo / 'copy', 'recover')['memory']))
        self.assertIn('OLDLIFE', json.dumps(self.op(self.a, 'recover')['memory']))     # control
        keep = (self.a / 'quote.py').read_text(); shutil.rmtree(self.a); self.a.mkdir(); (self.a / 'quote.py').write_text(keep)
        self.assertNotIn('OLDLIFE', json.dumps(self.op(self.a, 'recover')['memory']))

    def test_parent_and_child_open_at_once_share_no_notes(self):
        self.op(self.repo, 'checkpoint', kind='decision', task='PARENTNOTE', paths=['app_a/quote.py'], connection='w1')
        self.op(self.a, 'checkpoint', kind='decision', task='CHILDNOTE', paths=['quote.py'], connection='w2')
        self.assertNotIn('PARENTNOTE', json.dumps(self.op(self.a, 'recover', connection='w2')['memory']))
        self.assertNotIn('CHILDNOTE', json.dumps(self.op(self.repo, 'recover', connection='w1')['memory']))


class Routing(Base):
    def test_reviewer_choice_learns_only_from_this_folder(self):
        plans = {p: dict(model='M-' + p) for p in ('codex', 'antigravity')}
        def result(project, found):
            d = dict(routing=dict(domain='code'), decisions=[dict(source='q.py', line=1)], calls=[dict(provider='codex', dispatched_model='M-codex', status='ok')],
                     rounds=[dict(codex=dict(findings=[dict(path='q.py', line=1)] if found else []))])
            with self.s.db() as db: db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?)', (os.urandom(8).hex(), project, 'claude', 'x', 'complete', time.time(), '', 0, 0, json.dumps(d)))
        pick = lambda: meter.choose_single(self.s, ['codex', 'antigravity'], 'code', plans, meter.settings(), 'MINE')[0]
        before = pick(); result('OTHER', False); self.assertEqual(pick(), before)
        result('MINE', False); self.assertNotEqual(pick(), before)                     # control: own results count


if __name__ == '__main__':
    unittest.main()
