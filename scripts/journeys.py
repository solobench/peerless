"""Eight complete journeys with a finished download. Reviewers are simulated, everything else is real.

    DOWNLOAD/runtime/bin/python -I -B scripts/journeys.py DOWNLOAD/app

Each journey has a case that must NOT work. Every journey has its own folder, so they can run side by side.
"""
import concurrent.futures, json, shutil, sqlite3, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from peerless import __version__, decision, demo          # noqa: E402

PY = f'"{sys.executable}"'; CHECK = f'{PY} check_deadline.py'


class Stop(Exception): pass


class Trip(demo.Example):
    def __init__(self): super().__init__(); self.env['PATH'] = '/usr/bin:/bin'; self.start(); self.seen = []
    def need(self, what, ok, more=''):
        if not ok: raise Stop(f'{what}. {str(more)[:400]}')
        self.seen.append(what)
    def peerless(self, *a, **k):
        try: return subprocess.run([sys.executable, '-m', 'peerless', *a], cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired: raise Stop(f'peerless {" ".join(a)[:90]} did not end within 2 minutes') from None
    def run(self, *a, ok=(0,)):
        r = self.peerless(*a)
        if r.returncode not in ok: raise Stop(f'peerless {" ".join(a)[:90]} ended with {r.returncode}: {(r.stderr or r.stdout)[-400:]}')
        return r.stdout
    def js(self, *a, **k): return json.loads(self.run(*a, '--json', **k))
    def refused(self, what, words, *a): r = self.peerless(*a); self.need('NOT: ' + what, r.returncode != 0 and words in r.stderr + r.stdout, r.stdout + r.stderr)
    def calls(self):
        with sqlite3.connect(self.state / 'reviews.sqlite3') as db: return db.execute("SELECT COUNT(*) FROM events WHERE kind='call.started'").fetchone()[0]
    def put(self, path, text): f = self.repo / path; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text)


def visitor(t):
    t.stage_bug(); t.need('working files pass', 'PASSED' in t.run('test', CHECK, '--save', 'deadline', '--scope', 'working')); t.need('staged files fail', 'FAILED' in t.run('test', 'deadline', ok=(0, 5)))
    d = t.js('status'); t.need('the difference is named', d['working_differs'][0]['path'] == 'invites/expiry.py'); t.need('nothing was sent', t.calls() == 0)
    out = t.folder / 'receipt.json'; t.run('receipt', 'export', '--out', str(out)); t.need('receipt has no code', 'return now' not in out.read_text()); t.git('commit', '-qm', 'other')
    t.refused('a receipt without a review passes', '', 'receipt', 'verify', str(out), '--commit', 'HEAD', '--ci')


def solo(t):
    t.write(demo.BAD, True); t.git('add', '.')
    t.run('review', '--with', 'codex', '--yes'); d = t.js('status'); f = d['findings'][0]; t.need('a second family found the bug', f['by'] == ['codex'] and d['decision'] == 'changes_requested')
    t.run('challenge', f['id'], '--yes'); text = t.run('live', '--text', '--once'); t.need('the claim was checked by someone else', 'The claim holds' in text, text)
    t.need('a new process continues the task', t.js('resume')['task'] == d['task']); t.write(demo.GOOD + '          # refused at the deadline', True); t.git('add', '.'); t.reviewers(antigravity=['invalid'])
    before = t.js('status')['identity']; t.run('review', '--with', 'gemini', '--yes'); d = t.js('status'); t.need('NOT: an answer that does not belong to the request counts', d['identity'] == before and d['decision'] != 'verified' and not any(r['state'] == 'current' for r in d['reviewers']), d['reviewers'])


def team(t):
    t.write(demo.BAD, True); t.git('add', '.'); t.git('commit', '-qm', 'bug')
    plan = f'# Plan: deadline\n## Goal\nRefuse at the deadline.\n## Acceptance checks\n- R1: is_open(10, 10) is False\n## Files\n- invites/\n## Commands\n- `{CHECK}`\n## Undo\nRevert.\n'; t.put('PLAN.md', plan)
    t.refused('a plan nobody approved is built', 'not approved', 'build', 'start', '--plan', 'PLAN.md', '--builder', 'codex', '--yes'); t.run('plan', 'approve', 'PLAN.md', '--unreviewed', '--yes'); t.put('PLAN.md', plan.replace('10, 10', '10, 11'))
    t.refused('one changed character keeps the approval', 'not approved', 'build', 'start', '--plan', 'PLAN.md', '--unreviewed', '--builder', 'codex', '--yes'); t.put('PLAN.md', plan)
    m = t.js('build', 'start', '--plan', 'PLAN.md', '--unreviewed', '--builder', 'codex', '--yes'); i = m['id']; t.need('only the planned files may change', m['boundaries'] == ['invites/']); t.run('build', 'check', i)
    t.refused('the builder inspects its own work', 'cannot inspect', 'build', 'inspect', i, '--with', 'codex', '--yes'); t.run('build', 'inspect', i, '--with', 'gemini', '--yes'); t.run('build', 'apply', i, '--yes'); t.need('the fix is in the project, not staged', demo.GOOD in (t.repo / 'invites/expiry.py').read_text() and not t.git('diff', '--cached', '--name-only').strip())
    t.run('build', 'undo', i, '--yes'); t.need('undo takes it back', demo.BAD in (t.repo / 'invites/expiry.py').read_text())


def designs(t):
    t.write(demo.BAD, True); t.git('add', '.'); secret = 'PRIVATE-REMARK-41'; t.run('note', f'{secret} ask about time zones'); t.run('review', '--with', 'codex', '--yes')
    made = t.js('build', 'start', '--task', 'Refuse at the deadline', '--files', 'invites', '--builder', 'codex,gemini', '--check', CHECK, '--yes'); ids = [m['id'] for m in made]; d = t.js('build', 'compare', *ids)
    t.need('one alternative handles the exact deadline, one does not', sorted(r['checks'][0]['outcome'] for r in d['alternatives']) == ['failed', 'passed']); t.need('the check that tells them apart is named', d['checks_that_tell_them_apart'] == [CHECK])
    n = t.calls(); shown = t.run('replay') + t.run('live', '--text', '--once'); t.need('replay calls nobody', t.calls() == n)
    out = t.folder / 'r.json'; t.run('receipt', 'export', '--out', str(out), ok=(0, 3, 4, 5)); hand = t.run('handoff', '--to', 'codex')
    with sqlite3.connect(t.state / 'reviews.sqlite3') as db: sent = ' '.join(str(x) for x in db.execute("SELECT data FROM events WHERE kind IN ('review.requested','challenge.previewed','handoff.offered','build.produced')"))
    t.need('NOT: the private note reaches a request, an export or the next assistant', not any(secret in x for x in (out.read_text(), hand, sent)), shown[:0])


def week(t):
    t.put('invites/rules.py', 'GRACE = 0\n'); t.git('add', '.'); t.git('commit', '-qm', 'rules'); t.write(demo.BAD, True); t.git('add', '.'); t.run('test', CHECK, '--save', 'deadline', ok=(0, 5)); t.run('review', '--with', 'codex,gemini', '--yes')
    t.write(demo.GOOD + ' ', True); t.git('add', '.'); t.run('test', 'deadline'); t.run('review', '--with', 'codex,gemini', '--yes'); t.need('reviewed and checked', t.js('status')['decision'] == 'verified'); n = t.calls()
    t.put('invites/rules.py', 'GRACE = 5\n'); t.git('add', '.'); d = t.js('status'); t.need('NOT: yesterday\'s review counts for a changed dependency', d['decision'] == 'stale' and d['changed'] == ['invites/rules.py'], (d['decision'], d['changed']))
    t.need('the old test result is not reused', any(c['state'] == 'not run on this version' for c in d['checks'])); t.run('test', 'deadline'); t.run('check', ok=(3,)); t.need('looking again called nobody', t.calls() == n)
    t.run('review', '--with', 'codex,gemini', '--yes'); t.run('check'); out = t.folder / 'r.json'; t.run('receipt', 'export', '--out', str(out)); t.git('commit', '-qm', 'done'); t.need('the commit is the reviewed version', t.peerless('receipt', 'verify', str(out), '--commit', 'HEAD').returncode == 0)


def recovery(t):
    t.write(demo.BAD, True); t.git('add', '.'); t.reviewers(antigravity=['quota', 'answer']); t.run('review', '--with', 'codex,gemini', '--yes'); d = t.js('status'); state = {r['reviewer']: r['state'] for r in d['reviewers']}
    t.need('the answer that arrived is kept', state['codex'] == 'current' and state['antigravity'] == 'failed', state); n = t.calls(); t.run('review', '--with', 'gemini', '--yes'); d = t.js('status'); t.need('only the missing one is asked again', t.calls() == n + 1 and {r['state'] for r in d['reviewers']} == {'current'}, (t.calls() - n, d['reviewers']))
    r = t.peerless('ask', str(t.repo), '--path', 'out/frame.png', '--task', 'Is the heading visible?', '--wait'); t.need('NOT: a missing picture is ignored', t.calls() == n + 1 and ('frame.png' in r.stdout + r.stderr), r.stdout + r.stderr)
    moved = t.repo.with_name('copy'); shutil.copytree(t.repo, moved); old, t.repo = t.repo, moved; d = t.js('status', ok=(0, 4)); t.need('NOT: a copied folder inherits the review', d['decision'] == 'incomplete' and not d['findings'], d['decision']); t.repo = old
    m = t.js('build', 'start', '--task', 'Refuse at the deadline', '--files', 'invites', '--builder', 'codex', '--check', CHECK, '--yes'); t.run('build', 'check', m['id']); t.run('build', 'inspect', m['id'], '--with', 'gemini', '--yes'); t.put('invites/expiry.py', 'mine = 1\n')
    t.refused('a build overwrites what you wrote meanwhile', '', 'build', 'apply', m['id'], '--yes'); t.need('your file is untouched', (t.repo / 'invites/expiry.py').read_text() == 'mine = 1\n')


def page(t):
    """The local page from this download: everything it needs is there, and nothing happens without one fresh preview."""
    import http.client, re
    t.write(demo.BAD, True); t.git('add', '.'); t.run('test', CHECK, '--save', 'deadline', ok=(0, 5)); web = Path(sys.argv[1]).resolve() / 'peerless/web'; s = subprocess.Popen([sys.executable, '-m', 'peerless', 'live', '--no-open'], cwd=t.repo, env=t.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        link = next((m for l in s.stdout if (m := re.search(r'http://127\.0\.0\.1:(\d+)(/\S+)', l))), None); t.need('the page starts', link); port = int(link[1]); cookie = token = ''
        def ask(path, body=None, **more):
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=60); h = {'Cookie': cookie, 'X-Peerless': token} | ({'Content-Type': 'application/json', 'Origin': f'http://127.0.0.1:{port}'} if body is not None else {}) | more
            c.request('POST' if body is not None else 'GET', path, json.dumps(body) if body is not None else None, h); r = c.getresponse(); got = r.status, r.getheader('Set-Cookie') or '', r.read(), r.getheader('Location') or ''; c.close(); return got
        t.need('NOT: the page opens without its address', ask('/api/state')[0] in (401, 403)); first = ask(link[2]); cookie, token = first[1].split(';')[0], first[3].partition('#k=')[2]; t.need('the address opens it once', cookie and token); kept, token = token, ''; t.need('NOT: the cookie alone is enough', ask('/api/state')[0] == 401); token = kept; kept, cookie = cookie, ''; t.need('NOT: the address works a second time', not ask(link[2])[1]); cookie = kept
        files = sorted(f.name for f in web.iterdir()); t.need('every part is in the download', {'index.html', 'look.css', 'main.js', 'live.js', 'inter.woff2', 'notices.txt'} <= set(files)); t.need('and is served', all(ask('/' + n)[0] == 200 and ask('/' + n)[2] == (web / n).read_bytes() for n in files))
        d = json.loads(ask('/api/state')[2]); t.need('it shows the same decision as the terminal', d['standing']['decision'] == t.js('status', ok=(0, 3, 4, 5))['decision']); n = t.calls(); p = json.loads(ask('/api/ask', dict(what='review', args={'with': ['codex']}))[2]); t.need('a preview calls nobody', p['key'] and t.calls() == n)
        t.need('NOT: another website can act', ask('/api/do', dict(key=p['key']), Origin='http://evil.example')[0] == 403); t.need('one yes starts one review', ask('/api/do', dict(key=p['key']))[0] == 200); t.need('NOT: the same yes counts twice', ask('/api/do', dict(key=p['key']))[0] == 409)
        end = time.time() + 60
        while time.time() < end and json.loads(ask('/api/state')[2])['activity']: time.sleep(0.2)
        t.need('the answer arrives in the page', any(i['kind'] == 'review.answered' for i in json.loads(ask('/api/state')[2])['items'])); t.need('one reviewer was asked', {r['reviewer'] for r in t.js('status', ok=(0, 3, 4, 5))['reviewers']} == {'codex'})
    finally: s.terminate(); s.wait(10)


def advanced(t):
    t.put('trace.txt', ''); t.write(demo.BAD, True); t.git('add', '.'); t.run('test', CHECK, '--save', 'deadline', ok=(0, 5)); t.run('review', '--with', 'codex,gemini', '--yes'); f = t.js('status')['findings'][0]['id']
    t.run('trace', 'add', 'R1', 'Refuse exactly at the deadline'); t.run('trace', 'link', 'R1', '--check', 'deadline'); t.need('D1 a failing proof is shown', 'fail' in t.run('trace', ok=(0, 4, 5)).lower())
    (t.folder / 'good.diff').write_text('--- a/invites/expiry.py\n+++ b/invites/expiry.py\n@@ -5 +5 @@\n-    return now <= expiry\n+    return now < expiry\n'); lines = (t.repo / 'invites/expiry.py').read_text().splitlines(); n = next(i for i, l in enumerate(lines, 1) if 'return now <=' in l); (t.folder / 'good.diff').write_text(f'--- a/invites/expiry.py\n+++ b/invites/expiry.py\n@@ -{n} +{n} @@\n-{lines[n - 1]}\n+{lines[n - 1].replace("<=", "<")}\n')
    b = t.js('branch', 'fixed', '--patch', str(t.folder / 'good.diff')); t.need('D2 an alternative is a separate copy', b['id'] and demo.BAD in (t.repo / 'invites/expiry.py').read_text()); c = t.js('compare', b['id'], '--check', CHECK); t.need('D2 the same check tells it from the unchanged version', c['told_apart_by'] == [CHECK], c)
    t.need('D3 one test settles the claim', 'confirm' in t.run('settle', f, CHECK, '--against', b['id']).lower()); said = t.run('settle', f, 'true', ok=(0, 1, 3, 4, 5)); t.need('NOT: D3 a test that shows nothing closes the finding', 'does not show the problem' in said and t.js('status')['findings'][0]['state'] == 'open', said); t.need('D4 problems become separate fixes', f in t.run('fixes', 'list')); t.need('D5 ways to review are compared before a call', 'call' in t.run('options').lower())
    t.need('D7 the experiment is off', json.loads(t.run('learn', str(t.repo), 'status'))['active_in_reviews'] is False); t.run('adapter', 'ask', 'local', ok=(0, 1, 3, 4, 5)); d = t.js('status'); t.need('D9 NOT: local rules count as an independent review', all(r['reviewer'] != 'local' or not r.get('independent') for r in d['reviewers']))


def one(f):
    t = None; start = time.time()
    try: t = Trip(); f(t); return f.__name__, '', t.seen, time.time() - start
    except Exception as e: return f.__name__, f'{type(e).__name__}: {e}', t.seen if t else [], time.time() - start
    finally: t and t.close()


if __name__ == '__main__':
    every = {f.__name__: f for f in (visitor, solo, team, designs, week, recovery, page, advanced)}; names = [a for a in sys.argv[2:] if a != '-v']; unknown = [n for n in names if n not in every]
    if unknown: sys.exit('no such journey: ' + ', '.join(unknown))
    chosen = [every[n] for n in names or every]; bad = done = 0; print(f'Peerless {__version__} from {Path(sys.argv[1]).name}, decision rules version {decision.VERSION}. Reviewers are simulated')
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for name, error, seen, seconds in pool.map(one, chosen):
            print(f"{'ok  ' if seen and not error else 'FAIL'}  {name:9} {len(seen):2} points, {seconds:.0f} s" + (f'\n      {error}' if error else '')); bad += bool(error); done += not error and len(seen) > 0
            if '-v' in sys.argv: print(''.join(f'        {s}\n' for s in seen), end='')
    print(f'{done} of {len(chosen)} journeys complete'); sys.exit(bool(bad) or done != len(chosen) or not chosen)          # nothing done is not a pass
