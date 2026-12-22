"""Is each assistant usable from here? Nothing on this page costs a model call, and a failed look is not called a logout."""
import json, platform, re, subprocess, sys, tempfile, time
from pathlib import Path
from . import __version__, decision, peers, show
from .evidence import HOME, PROVIDERS, STATE, Refused, config, preferences, scrub

APP = dict(codex='Codex', claude='Claude Code', antigravity='Antigravity (Gemini)')
GET = dict(codex='install Codex, then run: codex login', claude='install Claude Code, then run: claude and use /login', antigravity='install Antigravity with its agy command and sign in there')


def exercised(store, p):
    """When this assistant last answered here, and whether the newest problem was the quota."""
    last = quota = 0
    with store.db() as db:
        for r in db.execute("SELECT kind,at,data FROM events WHERE kind='call.finished' ORDER BY at DESC LIMIT 400"):
            d = json.loads(r['data'])
            if d.get('reviewer') != p: continue
            if d.get('status') == 'ok' and not last: last = r['at']
            if 'quota' in str(d.get('status')) and not quota: quota = r['at']
    return last, quota > last and time.time() - quota < 6 * 3600


def look(store, probe=()):
    """Local facts. `probe` asks the named programs for their sign-in state, which may contact their servers."""
    from . import install
    c = config(); out = []
    for p in PROVIDERS:
        exe = peers.binary(p); there = exe.is_file() and peers.runnable(exe); last, quota = exercised(store, p) if there else (0, False)
        try: registered = install.registered(HOME, p)
        except Exception: registered = None
        row = dict(assistant=p, name=APP[p], installed=there, path=str(exe) if there else None, host_configured=bool(registered), disabled=p in c['disabled'], sign_in='unknown', last_answer=last or None, quota='used up recently' if quota else 'unknown', protections=dict(files='none', shell='none', network='its own provider only', confirmed='sandbox, checked in the offline tests') if sys.platform == 'darwin' else dict(confirmed='live reviews need macOS for now'))
        if p in probe and there:
            STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
            with tempfile.TemporaryDirectory(dir=STATE, prefix='worker-') as t: answer = peers.login(p, peers.environment(Path(t)), t)
            row['sign_in'] = 'signed in' if answer == 'subscription login' else 'this program cannot tell without a real call' if 'cached' in answer else 'not signed in' if 'sign-in required' in answer else 'could not be checked'
        elif last: row['sign_in'] = 'worked ' + show.ago(last)
        row['state'] = 'switched off' if row['disabled'] else 'not installed' if not there else 'not signed in' if row['sign_in'] == 'not signed in' else 'quota used up' if quota else 'has answered before' if last else 'signed in, not used yet' if row['sign_in'] == 'signed in' else 'installed, sign-in unknown'
        row['next'] = {'not installed': GET[p], 'not signed in': GET[p].split(', then ')[-1].removeprefix('run: ').join(('run: ', '')) if ', then ' in GET[p] else GET[p], 'switched off': 'remove it from "disabled" in config.json', 'quota used up': 'wait for the reset, or use another reviewer', 'installed, sign-in unknown': f"peerless setup --probe {'gemini' if p == 'antigravity' else p}"}.get(row['state'], '')
        out.append(row)
    return out


def setup(store, probe=(), reviewers=None, author=None, keep_history=None, wait=None):
    if wait and not 30 <= wait <= 900: raise Refused('choose 30 to 900 seconds for one answer, or 0 for the standard')
    change = {k: v for k, v in dict(reviewers=reviewers, author=author, keep_history=keep_history, wait=wait).items() if v is not None}
    if change: preferences(**change)
    rows = look(store, probe); ready = [r['assistant'] for r in rows if r['state'] in ('has answered before', 'signed in, not used yet', 'installed, sign-in unknown')]; pref = preferences()
    advice = 'Local checks work now, without any account: peerless status, peerless test. ' + (('Your assistants are installed and can review each other once they are signed in.' if any(r['state'] == 'installed, sign-in unknown' for r in rows) else 'Your assistants can review each other.') if len(ready) > 1 else f'{APP[ready[0]]} can review changes you or another assistant made.' if ready else 'For a second opinion, install one assistant.')
    return dict(version=__version__, assistants=rows, ready=ready, preferences=pref, advice=advice, next='peerless demo' if not ready else 'peerless status')


def text(s):
    w = show.width(); out = [f"Peerless {s['version']}", '']
    for r in s['assistants']:
        out.append(f"{r['name']:22} {r['state']}" + ('' if r['host_configured'] else ', cannot start Peerless from inside it yet: peerless install' if r['installed'] else ''))
        if r['next']: out.append(show.wrap(r['next'], '    ', w, '    '))
    return '\n'.join(out + ['', show.wrap(s['advice'], w=w), f"Preferred reviewers: {decision.join(decision.name(p) for p in s['preferences']['reviewers']) or 'whoever is available'}", *([f"Longest wait for one answer: {s['preferences']['wait']} seconds"] if s['preferences']['wait'] else []), '', f"Next  {s['next']}"])


def limits(store, root):
    """Which rule wins, strictest first, as it applies right now."""
    c = store.settings(root); p = preferences()
    return dict(order=['built-in limits and denials', 'your exclusions and switched-off assistants', 'limits in config.json and budget.json', 'your preferences', 'options of one command', 'suggestions from project files or assistants, which can never widen anything'],
                now=dict(at_once=c['parallel'], seconds_per_call=c['call_seconds'], seconds_per_review=c['job_seconds'], calls_per_review=c['calls'], input_tokens_per_call=c['context_tokens'], answer_tokens=c['reply_tokens'], strongest_effort='xhigh', excluded=c['exclude'], also_allowed=c['allow'], switched_off=c['disabled'], reviewers=p['reviewers'] or 'any available', history_days=c['retention_days'] if p['keep_history'] else 0),
                never=['writing to your project without peerless build apply', 'staging, committing or pushing', 'reading outside the opened folder', 'sending credential files', 'asking a reviewer to start other reviewers', 'switching to a paid service on its own'])


def support(store, root=None, caller='claude'):
    """A text you can read before you share it. No code, paths, names or messages."""
    import sqlite3
    c = config(); kinds = {}; last = []
    with store.db() as db:
        for r in db.execute('SELECT kind,COUNT(*) AS n FROM events GROUP BY kind'): kinds[r['kind']] = r['n']
        for r in db.execute("SELECT data FROM events WHERE kind='review.failed' ORDER BY at DESC LIMIT 5"): last.append(scrub(str(json.loads(r['data']).get('cause', '')))[0][:120])
        jobs = {r[0]: r[1] for r in db.execute('SELECT phase,COUNT(*) FROM jobs GROUP BY phase')}; broken = db.execute('PRAGMA quick_check').fetchone()[0]
    git = subprocess.run(['git', '--version'], capture_output=True, text=True).stdout.strip(); safe = {r['assistant']: r['state'] for r in look(store)}
    return dict(peerless=__version__, system=f'{platform.system()} {platform.mac_ver()[0] or platform.release()} {platform.machine()}', python=platform.python_version(), git=re.sub(r'[^\w .()-]', '', git), sqlite=sqlite3.sqlite_version, sandbox=Path('/usr/bin/sandbox-exec').exists(), assistants=safe, limits={k: c[k] for k in ('parallel', 'call_seconds', 'job_seconds', 'calls', 'retention_days')}, reviews=jobs, recorded=kinds, last_failures=last, database='ok' if broken == 'ok' else 'damaged', removed=['project names and paths', 'code and diffs', 'questions and answers', 'account names'], reproduce='Write the commands you ran and what you expected. Please do not add logs or source code.')
