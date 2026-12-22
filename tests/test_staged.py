"""Reviews of what is staged. Git itself is the independent oracle. The appendix fixture runs through the real command line."""
import json, os, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path as P
from unittest.mock import patch
from test_adaptive import catalog
from peerless import checks, demo, registry, show, staged, track
from peerless.engine import Store, run
from peerless.evidence import Refused, config, snapshot

GOOD, BAD = b'now < expiry\n', b'now <= expiry\n'


class Repo(unittest.TestCase):
    def setUp(self):
        p = patch.object(registry, 'read', return_value=catalog()); p.start(); self.addCleanup(p.stop)
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.t = P(d.name).resolve(); self.r = self.t / 'fixture'; self.app = self.r / 'app'; self.app.mkdir(parents=True)
        self.f = self.app / 'expiry.txt'; self.f.write_bytes(GOOD); (self.r / 'other.txt').write_bytes(b'outside-scope\n'); self.g('init', '-q', '-b', 'main'); self.g('add', '.'); self.g('commit', '-qm', 'fixture')
        self.s = Store(self.t / 'state')

    def g(self, *a, cwd=None, data=None):
        env = dict(PATH='/usr/bin:/bin', HOME=str(self.t), GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', LC_ALL='C')
        return subprocess.run(['/usr/bin/git', '-c', 'user.name=F', '-c', 'user.email=f@example.invalid', '-c', 'core.autocrlf=false', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', '-c', 'protocol.file.allow=always', *a], cwd=cwd or self.r, env=env, check=True, capture_output=True, input=data).stdout

    def stage_bug(self): self.f.write_bytes(BAD); self.g('add', 'app/expiry.txt'); self.f.write_bytes(GOOD)
    def scope(self, root=None, side='staged', **c): return staged.Scope(root or self.r, config() | c, side=side)
    def changes(self, *a, **k): return {x['path']: x['change'] for x in self.scope(*a, **k).changes}

    def review(self, root=None, adapter=None, task='Review only what I staged', who=None, **kw):
        sent = []
        def quiet(p, payload, n, *a):
            sent.append(json.loads(json.dumps(payload)))
            if adapter:
                r = adapter(p, payload, n, *a)
                if r: return r
            return dict(provider=p, nonce=payload['nonce'], round=n, status='ok'), dict(nonce=payload['nonce'], verdict='fine', findings=[], assumptions='', counterexample='', falsifier='', uncertainty='', stance='initial' if n == 1 else 'uphold', requests=[], disposition='approve', closures=[])
        root = root or self.r; q = self.s.start(root, 'claude', task, launch=False, memory='none', **(dict(participation='both') | kw)); run(self.s, root, 'claude', q['job'], q['owner'], quiet); return sent, q

    def standing(self, root=None, **kw): return track.standing(self.s, root or self.r, **kw)


class StagedContent(Repo):
    def test_the_staged_bytes_are_reviewed_never_the_working_file(self):
        self.stage_bug(); self.assertEqual((self.g('show', ':app/expiry.txt'), self.f.read_bytes(), self.g('status', '--short')), (BAD, GOOD, b'MM app/expiry.txt\n'))
        before = (self.r / '.git/index').read_bytes(); sent, q = self.review(); text = json.dumps([x['evidence'] for x in sent])
        self.assertEqual(len(sent), 2); self.assertIn('1 now <= expiry', text); self.assertNotIn('1 now < expiry', text)
        self.assertEqual(before, (self.r / '.git/index').read_bytes()); self.assertEqual(self.f.read_bytes(), GOOD)          # nothing of the user's was touched
        self.assertFalse([p for p in (self.t / 'state').iterdir() if p.name.startswith('worker-')])                          # the private copy is gone

    def test_naming_the_file_still_reads_the_staged_version(self):
        self.stage_bug(); sent, _ = self.review(task='Review only what I staged in app/expiry.txt'); text = json.dumps([x['evidence'] for x in sent])
        self.assertTrue(sent); self.assertIn('now <= expiry', text); self.assertNotIn('"now < expiry"', text)

    def test_staged_and_working_have_their_own_identity(self):
        self.assertEqual(self.changes(), {}); self.stage_bug(); a, b = self.scope(), self.scope(side='working')
        self.assertEqual((self.changes(), self.changes(side='working')), ({'app/expiry.txt': 'modified'}, {})); self.assertNotEqual(a.identity, b.identity); self.assertEqual(a.divergent(), [dict(path='app/expiry.txt', working='different')])

    def test_a_subfolder_sees_only_itself(self):
        self.f.write_bytes(BAD); self.g('add', 'app/expiry.txt'); (self.app / 'other.txt').write_bytes(b'inside-scope\n')
        self.assertEqual(self.changes(self.app), {'expiry.txt': 'modified'}); self.assertEqual(self.changes(self.app, 'working'), {'expiry.txt': 'modified', 'other.txt': 'added'})          # never app/app, never a false deletion
        oracle = self.g('diff', '--relative', '--name-only', '-z', 'HEAD', '--', '.', cwd=self.app); self.assertEqual(oracle, b'expiry.txt\0')
        before = [self.scope(self.app, s).identity for s in ('staged', 'working')]; sent = self.review(self.app)[0]; (self.r / 'other.txt').write_bytes(b'SIBLING changed\n'); self.g('add', 'other.txt'); self.g('commit', '-qm', 'SIBLING work', '--', 'other.txt')
        self.assertEqual(before, [self.scope(self.app, s).identity for s in ('staged', 'working')]); again = self.review(self.app)[0]; strip = lambda xs: json.dumps(sorted([json.dumps(x['evidence'], sort_keys=True) for x in xs]))
        self.assertEqual(strip(sent), strip(again)); self.assertNotIn('SIBLING', json.dumps(again)); self.assertNotIn('outside', json.dumps(again)); self.assertNotIn('SIBLING', json.dumps(self.standing(self.app)))

    def test_a_late_answer_cannot_clear_a_newer_version(self):
        self.stage_bug(); moved = []
        def slow(p, payload, n, *a):
            if not moved: moved.append(1); self.f.write_bytes(GOOD); (self.app / 'boundary.txt').write_bytes(b'expiry=10 now=10 valid=false\n'); self.g('add', 'app')
        self.review(adapter=slow); d = self.standing(); self.assertEqual(d['decision'], 'stale'); self.assertEqual({r['state'] for r in d['reviewers'] if r['identity']}, {'older version'})
        self.review(); self.assertEqual(self.standing()['decision'], 'verified')

    def test_a_restart_gives_the_same_decision_without_any_call(self):
        self.stage_bug(); self.review(); want = self.standing(); code = f"import json,sys; from peerless import track, peers; from peerless.engine import Store; peers.invoke=None; print(json.dumps(track.standing(Store(__import__('pathlib').Path({str(self.t / 'state')!r})), {str(self.r)!r})))"
        out = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True, env=os.environ | dict(PYTHONPATH=str(P(staged.__file__).parents[1]))); got = json.loads(out.stdout)
        self.assertEqual({k: got[k] for k in ('decision', 'identity', 'reasons')}, {k: want[k] for k in ('decision', 'identity', 'reasons')})

    def test_unstaged_edits_do_not_make_a_staged_review_old(self):
        self.stage_bug(); self.review(); self.f.write_bytes(b'something else entirely\n'); (self.app / 'new.txt').write_text('x'); self.assertEqual(self.standing()['decision'], 'verified')
        self.f.write_bytes(BAD + b'\n'); self.g('add', 'app/expiry.txt'); self.assertEqual(self.standing()['decision'], 'stale')

    def test_nothing_staged_sends_nothing(self):
        self.f.write_bytes(BAD); sent, q = self.review(); self.assertEqual(sent, []); self.assertIn('nothing is staged', self.s.view(self.r, 'claude', q['job'], 'detail')['reason']); d = self.standing(); self.assertEqual((d['decision'], d['unstaged']), ('nothing_staged', 1))

    def test_a_staged_picture_is_not_called_nothing(self):
        (self.app / 'icon.svg').write_text('<svg/>'); self.g('add', 'app/icon.svg'); sent, q = self.review(); self.assertEqual(sent, [])
        self.assertRegex(self.s.view(self.r, 'claude', q['job'], 'detail')['reason'], r'there are staged changes, but none that a reviewer can read: app/icon.svg \(file type'); text = show.standing(self.standing()); self.assertIn('not text a reviewer can read', text); self.assertNotIn('Nothing is staged', text)


class RealRepositories(Repo):
    def test_added_deleted_renamed_mode_and_intent_to_add(self):
        (self.r / 'gone.txt').write_text('a\nb\n'); (self.r / 'old.txt').write_text('keep this text\n'); (self.r / 'run.sh').write_text('echo\n'); self.g('add', '.'); self.g('commit', '-qm', 'more')
        self.g('rm', '-q', 'gone.txt'); self.g('mv', 'old.txt', 'app/new.txt'); self.g('update-index', '--chmod=+x', 'run.sh'); (self.r / 'later.txt').write_text('not staged\n'); self.g('add', '-N', 'later.txt'); (self.r / 'added.txt').write_text('new\n'); self.g('add', 'added.txt')
        self.assertEqual(self.changes(), {'added.txt': 'added', 'app/new.txt': 'renamed', 'gone.txt': 'deleted', 'run.sh': 'mode'}); self.assertIn('later.txt', [o.get('path') for o in self.scope().omitted])
        self.assertEqual(self.changes(self.app), {'new.txt': 'added'})                                    # the old name is outside, so it is not mentioned

    def test_new_repository_without_a_commit(self):
        r = self.t / 'fresh'; r.mkdir(); self.g('init', '-q', cwd=r); (r / 'a.py').write_text('x = 1\n'); self.g('add', '.', cwd=r); self.assertEqual(self.changes(r), {'a.py': 'added'}); self.assertIn('1 x = 1', json.dumps(self.review(r)[0]))

    def test_linked_worktree_and_sparse_checkout(self):
        self.g('worktree', 'add', '-q', str(self.t / 'side'), '-b', 'side'); w = self.t / 'side'; (w / 'app/expiry.txt').write_bytes(BAD); self.g('add', '.', cwd=w); self.assertEqual(self.changes(w), {'app/expiry.txt': 'modified'}); self.assertEqual(self.changes(), {})
        self.assertIn('now <= expiry', json.dumps(self.review(w)[0])); self.g('sparse-checkout', 'set', '--no-cone', '/other.txt'); self.assertFalse(self.f.exists()); self.assertEqual((self.changes(), self.changes(side='working')), ({}, {}))          # absent here is not deleted

    def test_line_endings_and_filters_do_not_change_the_bytes(self):
        (self.r / '.gitattributes').write_text('*.sql text eol=crlf\n*.php filter=evil\n'); self.g('config', 'filter.evil.smudge', 'touch ' + str(self.t / 'RAN')); (self.r / 'a.sql').write_bytes(b'one\r\ntwo\r\n'); (self.r / 'b.php').write_bytes(b'plain\n'); self.g('add', '.')
        with staged.View(self.r, config()) as v: self.assertEqual((v.folder / 'a.sql').read_bytes(), self.g('show', ':a.sql')); self.assertEqual((v.folder / 'b.php').read_bytes(), b'plain\n')
        self.assertFalse((self.t / 'RAN').exists())

    def test_links_submodules_binary_conflicts_and_withheld_files_are_named_not_guessed(self):
        sub = self.t / 'sub'; sub.mkdir(); self.g('init', '-q', cwd=sub); (sub / 'x').write_text('x'); self.g('add', '.', cwd=sub); self.g('commit', '-qm', 's', cwd=sub); self.g('submodule', 'add', '-q', str(sub), 'part')
        (self.r / 'link').symlink_to('/etc/hosts'); (self.r / 'pic.py').write_bytes(b'\0\1\2' * 50); (self.r / 'movie.xyz').write_text('?'); (self.r / 'credentials.txt').write_text('hidden\n'); self.g('add', '.')
        with staged.View(self.r, config()) as v: d = v.describe(); self.assertFalse((v.folder / 'link').exists()); self.assertFalse((v.folder / 'credentials.txt').exists())
        why = {o.get('path', 'withheld'): o['reason'] for o in d['omitted']}; self.assertIn('symbolic link', why['link']); self.assertIn('submodule', why['part']); self.assertIn('binary', why['pic.py']); self.assertIn('file type', why['movie.xyz']); self.assertIn('withheld', why['withheld']); self.assertNotIn('credentials', json.dumps(d))
        self.g('reset', '-q', '--hard'); self.g('checkout', '-qb', 'x'); self.f.write_bytes(b'x\n'); self.g('commit', '-qam', 'x'); self.g('checkout', '-q', 'main'); self.f.write_bytes(b'y\n'); self.g('commit', '-qam', 'y')
        with self.assertRaises(subprocess.CalledProcessError): self.g('merge', 'x')
        self.assertIn('merge conflict', json.dumps(self.scope().omitted)); self.assertNotEqual(self.standing()['decision'], 'verified')

    def test_ordinary_files_with_private_sounding_names_need_one_explicit_step(self):
        (self.r / 'accounts').mkdir(); (self.r / 'accounts/models.py').write_text('LIMIT = 3\napi_key = "abc"\n'); (self.r / 'accounts/secrets.py').write_text('x = 1\n'); (self.r / 'session.py').write_text('y = 2\n'); self.g('add', '.')
        self.assertEqual(self.changes(), {}); self.assertEqual(sorted(self.scope().hidden), ['accounts/models.py', 'accounts/secrets.py', 'session.py']); a = self.scope(allow=['accounts', 'session.py']); self.assertEqual({x['path'] for x in a.changes}, {'accounts/models.py', 'session.py'}); self.assertEqual(a.hidden, ['accounts/secrets.py'])
        with self.s.db() as db: db.execute('INSERT INTO allowed VALUES(?,?)', (self.s.bind(db, self.r, 'claude')['project'], 'accounts'))
        text = json.dumps(self.review()[0]); self.assertIn('LIMIT = 3', text); self.assertNotIn('abc', text); self.assertNotIn('secrets', text); self.assertNotEqual(self.standing()['decision'], 'verified')          # the removed line stays visible as a gap

    def test_unicode_spaces_and_the_same_name_in_two_packages(self):
        for d in ('pkg ü', 'pkg b'): (self.r / d).mkdir(); (self.r / d / 'naïve file.py').write_text(f'x = "{d}"\n')
        self.g('add', '.'); self.assertEqual(self.changes(self.r / 'pkg ü'), {'naïve file.py': 'added'}); sent = json.dumps(self.review(self.r / 'pkg ü')[0], ensure_ascii=False); self.assertIn('pkg ü', sent); self.assertNotIn('pkg b', sent)

    def test_the_last_hunk_of_a_large_change_is_required(self):
        big = [f'value_{i} = {i}  # filler line to make this file long' for i in range(900)]; (self.r / 'big.py').write_text('\n'.join(big) + '\n'); (self.r / 'bundle.min.js').write_text('var a=1;' * 60 + '\n'); self.g('add', '.'); self.g('commit', '-qm', 'big')
        big[1] = 'value_1 = 2'; big[-1] = 'value_899 = "DECISIVE"'; (self.r / 'big.py').write_text('\n'.join(big) + '\n'); (self.r / 'bundle.min.js').write_text('\n'.join('var b=2;' * 40 for _ in range(400)) + '\n'); self.g('add', '.'); sent, _ = self.review(); d = self.standing()
        for r in d['reviewers']:
            got = any('DECISIVE' in json.dumps(x['evidence']) for x in sent)
            self.assertTrue(got or r['state'] == 'partial' and any('big.py' in m for m in r['missing']), r)          # delivered, or visibly missing. Never silently dropped
        self.assertTrue(any('DECISIVE' in json.dumps(x['evidence']) for x in sent) or d['decision'] != 'verified'); self.assertTrue(all(r['state'] == 'partial' for r in d['reviewers'] if any('bundle' in m for m in r['missing'])))

    def test_a_withheld_contract_is_partial_even_when_approved(self):
        (self.r / 'contract.md').write_text('The deadline rule\npassword = hunter2hunter2\nrefuse at the deadline\n'); self.g('add', '.'); self.stage_bug(); sent, _ = self.review(); d = self.standing()
        self.assertNotIn('hunter2', json.dumps(sent)); self.assertEqual(d['decision'], 'incomplete'); self.assertTrue(all(r['state'] == 'partial' for r in d['reviewers'])); self.assertIn('withheld by privacy rules', json.dumps(d['reasons']))


class StagedChecks(Repo):
    CHECK = "import sys; t=open('app/expiry.txt').read(); sys.exit('wrong at the deadline' if '<=' in t else 0)"
    def run_check(self, side, **kw): return checks.record(self.s, self.r, f'"{sys.executable}" -c "{self.CHECK}"', name='deadline', side=side, **kw)

    def test_the_check_runs_on_the_named_bytes(self):
        self.stage_bug(); self.assertEqual([self.run_check(s)['outcome'] for s in ('working', 'staged')], ['passed', 'failed']); d = self.standing(); self.assertEqual((d['decision'], d['checks'][0]['state']), ('changes_requested', 'failed'))
        self.f.write_bytes(GOOD + b'\n'); self.g('add', '.'); self.assertEqual(self.standing()['checks'][0]['state'], 'not run on this version'); self.assertEqual(self.run_check('staged')['outcome'], 'passed')

    def test_isolation(self):
        self.stage_bug(); c = config(); go = lambda cmd, **k: checks.run(self.r, c, cmd, **k)
        self.assertEqual(go(f'cat "{self.f}"')['outcome'], 'failed'); self.assertNotEqual(go(f'"{sys.executable}" -c "import socket; socket.create_connection((\'1.1.1.1\', 80), 2)"')['outcome'], 'passed')
        go(f'echo x > "{self.r}/evil"'); self.assertFalse((self.r / 'evil').exists()); self.assertEqual(go('sleep 30', timeout=1)['outcome'], 'error'); self.assertEqual(go('no-such-command-here')['outcome'], 'error'); self.assertEqual(go('echo $HOME | grep -q worker-check')['outcome'], 'passed')

    def test_a_check_that_never_started_is_not_a_failed_test(self):
        self.stage_bug()
        with patch.object(checks, 'profile', return_value='(this is not a profile'): r = self.run_check('staged')
        self.assertEqual(r['outcome'], 'error'); self.assertIn('never ran', r['why']); self.assertNotEqual(self.standing()['decision'], 'changes_requested')

    def test_extra_files_make_it_a_mixed_run(self):
        self.stage_bug(); (self.r / 'lib').mkdir(); (self.r / 'lib/x').write_text('1'); r = checks.record(self.s, self.r, 'test -f lib/x', name='with lib', extra=['lib']); self.assertEqual((r['outcome'], r['environment']), ('passed', 'mixed')); self.assertIn('mixed in', self.standing()['checks'][0]['state'])
        with self.assertRaises(Refused): checks.run(self.r, config(), 'true', extra=['../state'])


class CommandLine(unittest.TestCase):
    """The public command, real worker processes, and simulated reviewers that are labelled as such."""
    def setUp(self): self.e = demo.Example(); self.addCleanup(self.e.close); self.e.start()
    def run_(self, *a, ok=(0,)): r = self.e.peerless(*a); self.assertIn(r.returncode, ok, r.stdout + r.stderr); return r
    def state(self, *a): return json.loads(self.run_('status', '--json', *a, ok=(0, 1)).stdout)

    def test_the_five_fixture_states(self):
        e = self.e; self.assertEqual((self.state()['decision'], self.run_('check', ok=(8,)).returncode), ('nothing_staged', 8)); e.stage_bug()
        self.run_('review', '--yes', '--with', 'codex,gemini'); d = self.state(); self.assertTrue(d['simulated']); self.assertEqual(d['decision'], 'changes_requested'); self.assertEqual(self.run_('check', ok=(5,)).returncode, 5)
        sub = subprocess.run([sys.executable, '-B', '-m', 'peerless', 'status', '--json'], cwd=e.repo / 'invites', env=e.env, capture_output=True, text=True); s = json.loads(sub.stdout); self.assertEqual([x['path'] for x in s['changes']], ['expiry.py']); self.assertEqual((s['decision'], s['task']), ('incomplete', ''))          # another folder, no receipt
        (e.repo / 'RULES.md').write_text('unrelated and unstaged\n'); self.assertEqual(self.state()['identity'], d['identity'])
        e.write(demo.GOOD + ' ', True); e.git('add', '.'); self.assertEqual((self.state()['decision'], self.run_('check', ok=(3,)).returncode), ('stale', 3))

    def test_the_story_and_its_controls(self):
        said = []; self.assertEqual(demo.story(say=said.append)['decision'], 'verified'); text = '\n'.join(said); self.assertIn('SIMULATED', text); self.assertIn('FAILED  deadline  on the staged files', text); self.assertIn('PASSED  deadline  on the working files', text)
        self.assertEqual(demo.story(fix='now >= expiry', say=lambda *a: None)['decision'], 'changes_requested')                            # a wrong fix changes the result

    def test_a_preview_sends_nothing(self):
        self.e.stage_bug(); r = self.run_('review', '--with', 'codex,gemini'); self.assertIn('Nothing has been sent yet', r.stdout); self.assertIn('invites/expiry.py', r.stdout); self.assertEqual(self.state()['reviewers'], [])
        self.assertIn('cannot also be', self.run_('review', '--with', 'codex', '--author', 'codex', ok=(1,)).stderr)

    def test_recheck_closes_an_issue_and_one_outage_keeps_the_other_answer(self):
        e = self.e; e.stage_bug(); self.run_('review', '--yes', '--with', 'codex,gemini', '--blind'); i = self.state()['findings'][0]['id']; e.write(demo.GOOD, True); (e.repo / 'invites/expiry.py').write_text(demo.CODE.format(demo.GOOD) + '# fixed\n'); e.git('add', '.')
        e.reviewers(antigravity=['quota', 'answer']); self.run_('review', '--yes', '--with', 'codex,gemini', '--blind'); d = self.state(); self.assertEqual(d['decision'], 'incomplete'); self.assertEqual({r['reviewer']: r['state'] for r in d['reviewers']}, {'codex': 'current', 'antigravity': 'older version'})
        self.assertEqual(d['findings'][0]['state'], 'needs a recheck'); self.run_('review', '--yes', '--with', 'gemini', '--blind'); self.run_('recheck', i, '--yes', '--with', 'codex'); self.assertIn('closed by Codex', json.dumps(self.state()['findings']))

    def test_simulation_cannot_be_switched_on_for_real_data(self):
        self.assertFalse(demo.active(P(self.e.folder) / 'elsewhere')); r = subprocess.run([sys.executable, '-B', '-m', 'peerless', 'demo', '--help'], env=self.e.env, capture_output=True, text=True); self.assertNotIn('--state', r.stdout)


if __name__ == '__main__': unittest.main()
