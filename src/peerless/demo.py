"""The offline example: a bug that exists only in what is staged.

Everything except the two reviewers is the normal product: real Git, real staged content, real checks, real decisions.
The reviewers are small rule-based programs that read the packet they are given. They are labelled as simulated
everywhere, and only a folder created by this module can switch them on.
"""
import json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from .evidence import Refused

MARK = 'SIMULATION'
GOOD, BAD = 'now < expiry', 'now <= expiry'
CODE = '''"""Invitations stop working at their deadline."""


def is_open(now, expiry):
    return {}
'''
RULE = '''# Invitations
An invitation must be refused at its deadline and at any later time.
'''
CHECK = '''from invites.expiry import is_open

cases = [("before", 9, True), {}("after", 11, False)]
wrong = [name for name, now, expected in cases if is_open(now, 10) is not expected]
for name, now, expected in cases:
    print(f"{{name:7}} now={{now:2}} expiry=10  open={{is_open(now, 10)}}")
raise SystemExit(f"wrong result: {{', '.join(wrong)}}" if wrong else 0)
'''


def active(state): return (Path(state) / MARK).is_file()


def script(state):
    try: return json.loads((Path(state) / MARK).read_text())
    except (OSError, ValueError): return {}


def adapter(p, payload, phase, c, stop, state, started):
    """A simulated reviewer. It judges only the lines in its packet, so other content gives another answer."""
    plan = script(state); how = (plan.get(p) or ['answer']); now = how[0] if isinstance(how, list) else how
    if isinstance(how, list) and len(how) > 1: plan[p] = how[1:]; (Path(state) / MARK).write_text(json.dumps(plan))
    meta = dict(provider=p, nonce=payload['nonce'], round=phase, status='ok', simulated=True, actual_model='simulated'); end = time.time() + float(os.environ.get('PEERLESS_DEMO_DELAY', 0) or 0)
    while time.time() < end and not stop(): time.sleep(0.05)
    if now == 'timeout': return meta | dict(status='timeout, uncertain completion'), None
    if now == 'quota': return meta | dict(status='blocked: quota or rate limit'), None
    if now == 'invalid': return meta | dict(status='malformed or wrong nonce'), None
    if c.get('phase') == 'building': return meta, build(p, payload, plan)
    if c.get('phase') == 'talking': return meta, answer(p, payload)
    from . import peers
    lines = []; claim = payload.get('challenge')
    for b in (claim or {}).get('evidence') or (payload.get('evidence') or {}).get('excerpts') or (payload.get('evidence') or {}).get('sources') or []:
        for i, l in enumerate(b.get('lines', [])): n, _, text = (str(b['first'] + i), '', l) if 'first' in b else l.partition(' '); lines.append((b['path'], int(n), text))
    rule = any(re.search(r'refused at its deadline', t) for _, _, t in lines); findings = []; seen = False
    for path, n, text in lines:
        m = re.search(r'return\s+now\s*(<=?|>=?|==)\s*expiry', text)
        if not m: continue
        seen = True
        if m[1] != '<' and (p == 'codex' or plan.get('both')):
            findings.append(dict(path=path, line=n, severity='high', kind='source', issue='An invitation is still accepted exactly at its deadline' if m[1] == '<=' else 'The deadline comparison is wrong', evidence=f'Line {n} compares with {m[1]}' + (', the written rule says refuse at the deadline' if rule else ''), impact='A late guest gets in', fix='Use now < expiry', test='is_open(10, 10) must be False'))
    if claim:
        bad = any(re.search(r'return\s+(?:now\s*<=\s*expiry|not now > expiry)', t) for _, _, t in lines); seen = seen or bad
        return meta, peers.validate(json.dumps(dict(nonce=payload['nonce'], verdict='Simulated: at now == expiry the shown line still returns true.' if bad else 'Simulated: the shown lines refuse the deadline itself.', findings=[], assumptions='', counterexample='', falsifier='', uncertainty='', stance='initial', requests=[], disposition='no_opinion', closures=[dict(id='CLAIM', status='persists' if bad else 'resolved' if seen else 'cannot_tell', evidence='read the comparison')])), payload['nonce'], phase)
    closures = [dict(id=i['id'], status='persists' if findings else 'resolved' if seen else 'cannot_tell', evidence='read the comparison in the packet') for i in payload.get('open_issues', [])] if p == 'codex' or plan.get('both') else [dict(id=i['id'], status='cannot_tell', evidence='no opinion') for i in payload.get('open_issues', [])]
    reply = dict(nonce=payload['nonce'], verdict='Simulated: the deadline is handled wrongly.' if findings else 'Simulated: no problem found in the lines shown.', findings=findings, assumptions='', counterexample='', falsifier='', uncertainty='' if seen else 'the comparison was not in the packet',
                 stance='initial' if phase == 1 else 'uphold', requests=[], disposition='changes' if findings else 'approve' if seen else 'blocked', closures=closures)
    return meta, peers.validate(json.dumps(reply), payload['nonce'], phase)


def answer(p, payload):
    """A simulated answer in a conversation. Read from the lines it was given, like everything in this file."""
    from . import talk
    rows = [(b['path'], int(l.split(' ', 1)[0]), l.split(' ', 1)[1]) for b in payload['material'] for l in b['lines']]; say = dict(nonce=payload['nonce'], verdict='', agrees='', places=[], needs=[])
    at = lambda row: [dict(path=row[0], line=row[1])]; compare = next((r for r in rows if re.search(r'return\s+now\s*<=?\s*expiry', r[2])), None)
    if payload.get('read'):
        words = [w for w in re.findall(r'[a-z]{5,}', payload['question'].lower())]; best = max(rows, key=lambda r: sum(w in r[2].lower() for w in words)); found = sum(w in best[2].lower() for w in words) > 1
        say.update(answer=best[2].strip('# ') if found else 'These files do not say.', places=at(best) if found else [])
    elif not compare: say.update(answer='I cannot tell without the file that compares the two times.', needs=['the file with the deadline check'])
    elif '<=' not in compare[2]: say.update(answer='Yes, fixed. At the deadline itself the link is refused now.', places=at(compare))
    elif payload.get('others'): say.update(dict(answer='I missed that. At the exact deadline both times are equal, so the link still opens. Codex is right.', agrees='yes') if p != 'codex' else dict(answer='Look at the equals sign. At the exact deadline the link still opens.', agrees='no'), places=at(compare))
    else: say.update(dict(verdict='no', answer='No. A guest can still get in exactly at the deadline. Use < instead of <=.', places=at(compare)) if p == 'codex' else dict(verdict='yes', answer='Yes. It compares the time with the deadline, so old links stop working.', places=at(compare)))
    return talk.validate(json.dumps(say), payload['nonce'])


def handbook():
    """A long file nobody wants to load for one answer."""
    topics = ['parking', 'catering', 'lighting', 'cloakroom', 'music', 'signage', 'cleaning', 'seating', 'heating', 'photography', 'flowers', 'deliveries']; out = ['# Event handbook', '']
    for i in range(1, 361):
        t = topics[i % len(topics)]; out += [f'## {i}. {t.capitalize()}', f'The {t} team meets the venue manager {i % 9 + 2} days before the event and writes down who is responsible for {t} on the day.', '']
        if i == 214: out += ['Guest lists are deleted 30 days after the event. Only the number of guests is kept.', '']
    return '\n'.join(out)


def build(p, payload, plan):
    """A simulated builder. Codex fixes the comparison. Gemini's fix handles the ordinary cases and misses the exact deadline."""
    wrong = plan.get('wrong_builder', 'antigravity') == p and not payload.get('earlier'); edits = []
    for f in payload['material']['files']:
        m = re.search(r'return (?:now\s*[<>=]+\s*expiry|not now > expiry)', f['text'])
        if f['may_change'] and m and f['path'].endswith('expiry.py'): edits.append(dict(path=f['path'], action='replace', old=m[0], new='return not now > expiry' if wrong else 'return now < expiry'))
    if plan.get('extra'): edits.append(dict(path=plan['extra'], action='write', old='', new='unrequested\n'))
    return dict(nonce=payload['nonce'], summary='Simulated: changed the deadline comparison.', edits=edits, deviations=[], unverified=['the checks were not run by the builder'], blocked='' if edits else 'the comparison was not in the packet')


class Example:
    """A disposable home, state and repository. Nothing outside this folder is read or written."""
    def __init__(self, folder=None):
        self.folder = Path(folder or tempfile.mkdtemp(prefix='peerless-demo-')).resolve(); self.repo = self.folder / 'invitations'
        self.home, self.state = self.folder / 'home', self.folder / 'state'
        for d in (self.home, self.state): d.mkdir(mode=0o700)
        (self.state / MARK).write_text('{}'); self.bins = self.folder / 'bin'; self.bins.mkdir()
        for n in ('codex', 'claude', 'agy'): f = self.bins / n; f.write_text('#!/bin/sh\necho "simulated, offline" >&2; exit 64\n'); f.chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'TERM', 'NO_COLOR', 'COLUMNS', 'TMPDIR', 'PEERLESS_DEMO_DELAY')} | dict(HOME=str(self.home), PEERLESS_HOME=str(self.home), PEERLESS_STATE=str(self.state), PEERLESS_BIN_DIR=str(self.bins),
            GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', PYTHONPATH=str(Path(__file__).resolve().parents[1]), PYTHONPYCACHEPREFIX=str(self.folder / 'cache'))          # each step starts faster, and the cache goes with the folder
    def git(self, *a):
        return subprocess.run(['git', '-c', 'user.name=Example', '-c', 'user.email=example@example.invalid', '-c', 'commit.gpgsign=false', *a], cwd=self.repo, env=self.env, check=True, capture_output=True, text=True).stdout
    def write(self, expression, equal=False):
        (self.repo / 'invites').mkdir(parents=True, exist_ok=True); (self.repo / 'invites/expiry.py').write_text(CODE.format(expression))
        (self.repo / 'check_deadline.py').write_text(CHECK.format('("equal", 10, False), ' if equal else ''))
    def start(self):
        self.write(GOOD, True); (self.repo / 'RULES.md').write_text(RULE); self.git('init', '-q', '-b', 'main'); self.git('add', '.'); self.git('commit', '-qm', 'Invitations with a deadline')
    def stage_bug(self):
        """Version B is staged, then the working file is put back. Git alone shows MM."""
        self.write(BAD, True); self.git('add', '.'); self.write(GOOD, True)
    def reviewers(self, **how): (self.state / MARK).write_text(json.dumps(how))
    def peerless(self, *a, ok=None):
        r = subprocess.run([sys.executable, '-m', 'peerless', *a], cwd=self.repo, env=self.env, capture_output=True, text=True)
        if ok is not None and r.returncode not in ok: raise Refused('the example failed: ' + ' '.join((r.stderr or r.stdout).splitlines()[-3:]))
        return r
    def close(self): shutil.rmtree(self.folder, ignore_errors=True)


def chat(say=print, step=lambda: None):
    """The short walk-through shown by `peerless demo`: assistants that talk, so nobody has to carry messages."""
    on = sys.stdout.isatty() and not os.environ.get('NO_COLOR'); e = Example(); seen = []
    def run(title, *a):
        say(''); say(f'\033[1m{title}\033[0m' if on else title); say('$ peerless talk ' + ' '.join(f'"{x}"' if ' ' in x else x for x in a)); r = e.peerless('talk', *a, '--yes', ok=(0,)); seen.append(r.stdout); [say('  ' + l if l else '') for l in r.stdout.rstrip().splitlines()]
    try:
        say('Peerless demo, offline. Codex and Gemini are SIMULATED here: no account, and nothing leaves this Mac.'); say('The rest is the real program. Token counts are estimates of what the real ones would be sent.')
        e.start(); e.write(BAD); (e.repo / 'handbook.md').write_text(handbook())
        run('1. You ask once. They answer, then they answer each other.', 'Do old invitation links stop working at the deadline?', '--with', 'codex,gemini', '--files', 'invites/expiry.py', '--discuss'); step()
        e.write(GOOD)
        run('2. You fix it and go on. Only the lines they pointed at are sent again.', 'I changed it. Is it right now?', '--more', '--with', 'codex'); step()
        run('3. A long file? Codex reads it, so your own assistant does not have to.', 'When are guest lists deleted?', '--read', '--with', 'codex', '--files', 'handbook.md')
        say(''); say('That was everything: you asked, they talked. Inside Claude Code, Codex or Gemini you just say it:'); say('  "Ask Codex and Gemini if this is right, and let them discuss it."'); say('Another example, about files chosen for a commit: peerless demo --staged')
        return 'disagrees' in seen[0] and 'fixed' in seen[1] and '30 days' in seen[2]
    finally: e.close()


def story(fix=GOOD, say=print, step=lambda: None):
    """The walk-through shown by `peerless demo`. Returns the final decision."""
    on = sys.stdout.isatty() and not os.environ.get('NO_COLOR'); bold = lambda t: f'\033[1m{t}\033[0m' if on else t; py = f'"{sys.executable}" check_deadline.py'
    e = Example()
    def title(n, t): say(''); say(bold(f'{n}. {t}'))
    def run(*a, show=True, ok=None):
        r = e.peerless(*a, ok=ok); text = '$ peerless ' + ' '.join(x if ' ' not in x else '"…"' if 'check_deadline' in x else f'"{x}"' for x in a); say(text) if show else None
        for l in (r.stdout + (r.stderr if r.returncode == 1 else '')).rstrip().splitlines(): say('  ' + l) if show else None
        return r
    try:
        say('Peerless example, offline. The two reviewers are SIMULATED. Git, the staged files, the checks and the decision are real.')
        say('"Staged" means chosen with git add for the next commit. Each time that changes, Peerless calls it a new version: A, B, C.')
        e.start(); e.stage_bug()
        title(1, 'The file on screen is right. What is staged is not.')
        say('$ git status --short'); say('  ' + e.git('status', '--short').rstrip()); say('$ git diff --cached -U0 invites/expiry.py'); [say('  ' + l) for l in e.git('diff', '--cached', '-U0', 'invites/expiry.py').splitlines()[-2:]]
        run('test', py, '--save', 'deadline', '--scope', 'working', ok=(0,)); run('test', 'deadline', ok=(5,)); step()
        title(2, 'Two reviewers get the staged version, not the file on screen.')
        run('review', '--yes', '--with', 'codex,gemini', ok=(0,)); step()
        title(3, 'You stage a fix. The old answers stay with the old version.')
        e.write(fix, True); (e.repo / 'invites/expiry.py').write_text(CODE.format(fix) + '\n# The deadline itself is already too late.\n'); e.git('add', '.'); run('test', 'deadline'); run('status'); step()
        title(4, 'You ask again. One reviewer does not answer in time.')
        e.reviewers(antigravity=['timeout', 'answer']); run('review', '--yes', '--with', 'codex,gemini', ok=(0,)); step()
        title(5, 'The missing answer arrives on the second try.')
        run('review', '--yes', '--with', 'codex,gemini', show=False, ok=(0,)); last = run('check'); d = json.loads(run('status', '--json', show=False).stdout)
        say(''); say('$ git log --oneline' + '   (nothing was committed for you)'); say('  ' + e.git('log', '--oneline').rstrip())
        say(''); say(f"`peerless check` ended with exit code {last.returncode}: {d['decision'].replace('_', ' ')}. That was a rehearsal. For your own work, in a Git project: git add <files>, then: peerless review")
        return d
    finally: e.close()


def real(names, yes, confirm):
    """One real review of the small example. Your own files are not involved, and its records are deleted at the end."""
    from .evidence import BASE, STATE
    e = Example(); (e.state / MARK).unlink()
    if (STATE / 'models.json').is_file(): shutil.copy2(STATE / 'models.json', e.state / 'models.json')          # which models exist is already known
    mine = {k: v for k, v in os.environ.items() if k not in ('PEERLESS_STATE', 'PEERLESS_DEMO_DELAY')}
    e.env = mine | dict(PEERLESS_HOME=str(BASE), PEERLESS_STATE=str(e.state), PYTHONPATH=e.env['PYTHONPATH'], PYTHONPYCACHEPREFIX=e.env['PYTHONPYCACHEPREFIX'], GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
    try:
        e.start(); e.stage_bug(); ask = ['review', '--with', ','.join(names), '--about', 'Invitations must be refused at their deadline']; shown = e.peerless(*ask); print('A small made-up project with one staged bug. Real assistants, nothing of yours.\n\n' + (shown.stdout or shown.stderr).split('\nNext ')[0].rstrip())
        if shown.returncode: return 1
        if not yes and not confirm('\nSend this example now? [y/N]'): print('\nNothing was sent.'); return 0
        r = e.peerless(*ask, '--yes'); print('\n' + (r.stdout or r.stderr).split('\nNext ')[0].rstrip()); d = json.loads(e.peerless('status', '--json').stdout); answered = [x for x in d['reviewers'] if x['state'] in ('current', 'partial')]; found = any(f['path'] == 'invites/expiry.py' and f['blocking'] for f in d['findings'])
        print('\n' + (f"{len(answered)} of {len(d['reviewers'])} answered. " + ('The planted bug was found.' if found else 'The planted bug was not reported. That can happen with real reviewers.') if answered else 'Nobody answered. See: peerless setup') + ' The example and its records are deleted now.'); return 0 if answered else 1
    finally: e.close()


def scenes(e):
    """The same example as separate steps, for the live page and for screenshots."""
    py = f'"{sys.executable}" check_deadline.py'; run = lambda *a: e.peerless(*a)
    yield 'a bug is staged', lambda: (run('tasks', '--new', 'Invitation deadline'), run('trace', 'add', 'R1', 'An invitation is refused at its deadline', '--path', 'invites', '--check', 'deadline'), run('test', py, '--save', 'deadline'))
    yield 'two reviewers read the staged version', lambda: run('review', '--yes', '--with', 'codex,gemini')
    yield 'one claim is challenged', lambda: run('challenge', json.loads(run('status', '--json').stdout)['findings'][0]['id'], '--concern', 'Maybe the deadline itself is still allowed', '--yes')
    def fixed(): (e.repo / 'invites/expiry.py').write_text(CODE.format(GOOD) + '\n# The deadline itself is already too late.\n'); e.git('add', '.'); run('test', 'deadline')
    yield 'a fix is staged and checked', fixed
    yield 'one reviewer does not answer in time', lambda: (e.reviewers(antigravity=['timeout', 'answer']), run('review', '--yes', '--with', 'codex,gemini'))
    yield 'the second try completes the review', lambda: run('review', '--yes', '--with', 'codex,gemini')


def watch(show=True, pause=2.5):
    """Open the live page on the example and let it run."""
    e = Example(); e.env['PEERLESS_DEMO_DELAY'] = '1.5'
    try:
        e.start(); e.stage_bug(); server = subprocess.Popen([sys.executable, '-m', 'peerless', 'live', *([] if show else ['--no-open'])], cwd=e.repo, env=e.env)
        for _ in range(30):
            time.sleep(0.1)
            if server.poll() is not None: raise Refused('the live page could not start')
        for text, step in scenes(e):
            print('  ' + text, flush=True); step(); time.sleep(pause)
        print('The example is finished. The page stays open until you press Ctrl+C. Try Replay.', flush=True); server.wait()
    except KeyboardInterrupt: pass
    finally:
        if 'server' in locals() and server.poll() is None: server.terminate(); server.wait(5)
        e.close()
