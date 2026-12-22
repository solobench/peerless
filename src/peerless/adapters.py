"""Version 1 of the adapter interface: let another local program act as a reviewer.

An adapter gets one JSON request on its input and returns one JSON reply. It runs without network and without access to
your project, sees only its packet, and has no rights until you add it yourself. Programs inside a reviewed project are
never discovered or started. Everything after the reply (journal, decision, receipts, viewer) is the same code as for
the built-in assistants.
"""
import ast, hashlib, json, os, re, shutil, subprocess, tempfile, time, uuid
from pathlib import Path
from . import checks, peers, staged, track
from .evidence import BASE, STATE, Refused, constants_checks, pack, root_of, snapshot
from .journal import Journal

INTERFACE = 1
CAPABILITIES = ('read', 'write', 'resume', 'identity', 'structured', 'vision', 'cost', 'cancel')
BUILT_IN = {
    'codex': dict(read=True, write='edits returned as data', resume=False, identity=True, structured=True, vision=True, cost=False, cancel=True), 'claude': dict(read=True, write='edits returned as data', resume=False, identity=True, structured=True, vision=True, cost=False, cancel=True),
    'antigravity': dict(read=True, write='edits returned as data', resume=False, identity=False, structured=True, vision=False, cost=False, cancel=True), 'local': dict(read=True, write=False, resume=False, identity=True, structured=True, vision=False, cost=True, cancel=True)}


def registry():
    try: d = json.loads((BASE / 'adapters.json').read_text())
    except FileNotFoundError: return {}
    except ValueError: raise Refused('adapters.json is damaged') from None
    return {k: v for k, v in d.items() if isinstance(v, dict) and v.get('interface') == INTERFACE}


def store_registry(d):
    BASE.mkdir(parents=True, exist_ok=True, mode=0o700); f = BASE / 'adapters.json'; t = f.with_suffix('.new'); t.write_text(json.dumps(d, indent=1)); os.chmod(t, 0o600); os.replace(t, f)


def fingerprint(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def add(name, command, can=(), root=None):
    """Only by the user, with an absolute path. It starts with no rights beyond reading its packet."""
    if not re.fullmatch(r'[a-z][a-z0-9-]{1,30}', name) or name in BUILT_IN: raise Refused('choose another short lowercase name')
    p = Path(command).expanduser()
    if not p.is_absolute() or not p.is_file() or p.is_symlink() or not os.access(p, os.X_OK): raise Refused('give the absolute path of an executable program')
    if root and p.resolve().is_relative_to(root_of(root)): raise Refused('a program inside the reviewed project cannot become a reviewer')
    if set(can) - {'vision', 'cost', 'identity'}: raise Refused('an adapter may declare: vision, cost, identity')
    d = registry(); d[name] = dict(interface=INTERFACE, command=str(p), sha256=fingerprint(p), can=sorted(set(can)), enabled=True, added=time.time()); store_registry(d); return describe(name)


def remove(name):
    d = registry()
    if name not in d: raise Refused('unknown adapter')
    del d[name]; store_registry(d); return dict(removed=name)


def describe(name):
    if name in BUILT_IN: return dict(name=name, interface=INTERFACE, built_in=True, enabled=True, **{k: BUILT_IN[name].get(k, False) for k in CAPABILITIES})
    x = registry().get(name)
    if not x: raise Refused(f'unknown adapter {name}. Add it with: peerless adapter add {name} /absolute/path')
    return dict(name=name, interface=INTERFACE, built_in=False, enabled=x['enabled'], command=x['command'], changed=not Path(x['command']).is_file() or fingerprint(x['command']) != x['sha256'], **{k: k in ('read', 'structured', 'cancel') or k in x['can'] for k in CAPABILITIES})


def allowed(name, need=()):
    d = describe(name)
    if not d['built_in'] and d['changed']: raise Refused(f'{name} changed since you added it. Remove and add it again if you trust the new version')
    if not d['enabled']: raise Refused(f'{name} is switched off')
    for k in need:
        if not d[k]: raise Refused(f'{name} cannot do this: {k} is not supported')
    return d


def call(name, request, timeout=120, stop=lambda: False):
    """One bounded request in an empty folder. Output that is not exactly one JSON object is refused."""
    allowed(name); x = registry()[name]; STATE.mkdir(parents=True, exist_ok=True, mode=0o700); home = Path(tempfile.mkdtemp(dir=STATE, prefix='worker-adapter-')).resolve()
    try:
        (home / 'files').mkdir(); (home / 'tmp').mkdir(); args, isolation = checks.wrapped([x['command']], home, home / 'no-project', read=checks.program(x['command'])); env = dict(PATH='/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin', HOME=str(home), TMPDIR=str(home / 'tmp'), LANG='en_US.UTF-8', PEERLESS_ADAPTER=str(INTERFACE))
        child = subprocess.Popen(args, cwd=home / 'files', env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True); begin = time.time(); data = pack(request).encode()
        while True:
            try: out, _ = child.communicate(data, timeout=0.3); break
            except subprocess.TimeoutExpired: data = None
            still = name in registry() and registry()[name]['enabled']
            if time.time() - begin > timeout or stop() or not still:
                import signal
                try: os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError: pass
                child.communicate(); raise Refused('the adapter was removed while it ran' if not still else 'the adapter did not answer in time' if not stop() else 'cancelled')
        if child.returncode: raise Refused(f'the adapter ended with code {child.returncode}')
        if len(out) > 200_000: raise Refused('the adapter answer is too large')
        return out.decode(errors='replace'), dict(isolation=isolation, seconds=round(time.time() - begin, 2))
    finally: shutil.rmtree(home, ignore_errors=True)


def local_rules(request):
    """The reference adapter, built in: plain rules that need no model. It finds slips, it does not understand code."""
    files = {b['path']: {int(l.split(' ', 1)[0]): l.split(' ', 1)[1] if ' ' in l else '' for l in b['lines']} for b in request['evidence']['excerpts']}; touched = {p: {n for a, b in r for n in range(a, b + 1)} for p, r in request.get('changed', {}).items()}; out = []
    say = lambda p, n, sev, issue, fix, test: out.append(dict(path=p, line=n, severity=sev, kind='source', issue=issue, evidence='matched by a fixed rule', impact='visible to anyone who runs or reads this version', fix=fix, test=test))
    for p, lines in files.items():
        for n, l in lines.items():
            if n not in touched.get(p, set()): continue
            if re.match(r'^(?:<{7} |>{7} |={7}$)', l): say(p, n, 'critical', 'An unresolved merge marker is part of the change', 'Resolve the conflict', 'The file parses')
            if re.search(r'^\s*(?:breakpoint\(\)|import pdb|pdb\.set_trace\(\)|debugger;?\s*$|binding\.pry)', l): say(p, n, 'high', 'A debugger stop is part of the change', 'Remove the line', 'Run the code without a terminal')
            if re.search(r'^\s*(?:it|test|describe)\.only\(|^\s*@?(?:pytest\.mark\.skip\b|unittest\.skip\()|\bassert True\b', l): say(p, n, 'medium', 'A test is skipped, focused or always true', 'Run the real test', 'The test fails when the code is broken')
    for p, t in request.get('whole', {}).items():
        if p.endswith('.py'):
            try: ast.parse(t)
            except SyntaxError as e: say(p, max(1, e.lineno or 1), 'critical', 'This Python file does not parse: ' + str(e.msg)[:80], 'Fix the syntax', 'python -m py_compile')
        elif p.endswith('.json'):
            try: json.loads(t)
            except ValueError as e: say(p, getattr(e, 'lineno', 1), 'high', 'This JSON file does not parse', 'Fix the syntax', 'Load the file')
    for x in request.get('static', []):
        if not x['passed']: say(x['source'], x['line'], 'high', f"The check in {x['test']} line {x['assertion']} gives the opposite result for {x['argument']}", 'Make the code and the check agree', f"{x['test']} line {x['assertion']}")
    return dict(nonce=request['nonce'], verdict='Fixed rules found a problem.' if out else 'Fixed rules found nothing. This is not a review of the logic.', findings=out[:6], assumptions='', counterexample='', falsifier='', uncertainty='Only fixed rules were used', stance='initial', requests=[], disposition='changes' if any(f['severity'] != 'low' for f in out) else 'no_opinion', closures=[])


def request(root, c, side, task):
    """The same packet format that the built-in reviewers get."""
    with staged.View(root, c, side=side) as v:
        if not v.scope.changes: raise Refused(staged.nothing(side, v.scope.omitted))
        m, ev, texts = snapshot(v.folder, task, 'changes', v.settings); static = constants_checks(texts, texts); whole = {}
        for x in v.scope.changes:
            f = v.folder / x['path']
            if x['path'] in v.scope.now and f.is_file() and f.stat().st_size < 400_000 and f.suffix in ('.py', '.json'): whole[x['path']] = f.read_text(errors='replace')
        return v.scope, v.lines, m['removed'], dict(interface=INTERFACE, nonce=uuid.uuid4().hex[:16], task=task, evidence=dict(excerpts=ev['excerpts']) | (dict(also_changed=staged.unseen(v.scope)) if v.scope.notes else {}), changed=v.lines, whole={}, static=static), whole, texts


def review(store, root, caller, name, side='staged', task='', run='', timeout=120):
    """Ask one adapter and record it like any other reviewer."""
    root = root_of(root); d = allowed(name, ('read', 'structured')); c = store.settings(root); scope, need, cut, req, whole, texts = request(root, c, side, task or 'Review this change. Decide whether it is correct and complete.')
    log = Journal(store, root, caller); run = log.current(label=run); job = 'A-' + uuid.uuid4().hex[:12]; now = track.seen(scope)
    log.append(run, 'scope.seen', dict(identity=scope.identity, scope=side, files=now['files'], omitted=scope.omitted), id=f'seen-{side}-{scope.identity}')
    log.append(run, 'review.requested', dict(review=job, reviewers=[name], identity=scope.identity, scope=side, blind=True, task=req['task'], extra=True), id='req-' + job); log.append(run, 'call.started', dict(review=job, reviewer=name, round=1, role='peer', left=0))
    j = dict(job=job, scope='staged' if side == 'staged' else 'changes', seats=[name], binding=dict(project=log.project), run=run, rounds=[], calls=[], packets={}, focus=[], authors=[], manifest=dict(removed=cut)); track.delivered(j, name, req)
    try:
        if name == 'local': raw, info = pack(local_rules(req | dict(whole=whole))), dict(seconds=0)
        else: raw, info = call(name, {k: v for k, v in req.items() if k not in ('whole', 'static')}, timeout)
        reply = peers.validate(raw, req['nonce'], 1); j['rounds'].append({name: reply}); j['calls'].append(dict(provider=name, role='peer', status='ok', actual_model=name if d['identity'] else None, requested_model=name)); status = 'ok'
    except (Refused, ValueError) as e: status = str(e) if isinstance(e, Refused) else 'malformed answer'; j['calls'].append(dict(provider=name, role='peer', status=status))
    log.append(run, 'call.finished', dict(review=job, reviewer=name, round=1, role='peer', status=status, seconds=locals().get('info', {}).get('seconds', 0))); track.finished(store, root, caller, j, 'complete' if status == 'ok' else 'partial', scope, need, texts); return dict(adapter=name, status=status, review=job)
