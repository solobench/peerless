"""Compare alternatives, settle a dispute with a test, and combine separate fixes. Everything runs on private copies.

An alternative is the same thing as a delegated build: a frozen base and a changed folder. So it can be checked,
inspected, applied and undone with the same commands, and nothing here writes to the project.
"""
import itertools, re, shutil, subprocess, time, uuid
from pathlib import Path
from . import builds, checks, decision, staged, track
from .evidence import Refused, digest, pack, root_of, scrub
from .journal import Journal


def version_at(store, root, c, letter, side='staged', run=''):
    """Rebuild a recorded version from Git's own objects, or refuse. Nothing that was deleted is ever recreated."""
    log = Journal(store, root, 'claude'); run = log.current(create=False, label=run); events = log.events(run) if run else []; names = {v: k for k, v in decision.revisions(decision.facts(events)[0], {}).items()}          # only versions that were recorded
    want = names.get(letter.upper())
    if not want: raise Refused(f'there is no version {letter} in this task')
    now = staged.Scope(root, c, side=side)
    if now.identity == want: return now
    seen = next((e['data'] for e in events if e['kind'] == 'scope.seen' and e['data'].get('identity') == want), None)
    if not seen: raise Refused(f'version {letter} is not recorded any more')
    s = staged.Scope(root, c, side='staged'); files = dict(s.base)
    for path, (old, new) in seen['files'].items():
        if new: files[path] = (files.get(path, ('100644', ''))[0], new)
        else: files.pop(path, None)
    need = {o for _, o in files.values()}; have = staged.sizes(s.root, need)
    if need - set(have): raise Refused(f'the content of version {letter} is no longer in this repository, so it cannot be rebuilt')
    s.now = files; s.changes = s._changes()
    got = {x['path']: [(s.base.get(x.get('was', x['path'])) or [0, None])[1], (s.now.get(x['path']) or [0, None])[1]] for x in s.changes}
    if got != {k: list(v) for k, v in seen['files'].items()}: raise Refused(f'the last commit changed since version {letter}, so it cannot be rebuilt exactly')
    return s


def branch(store, root, caller, name, side='working', letter='', patch='', source='', note='', run=''):
    """A private alternative from one frozen version. Change one thing in it, by patch or by editing the copy."""
    root = root_of(root); c = store.settings(root); log = Journal(store, root, caller); run = log.current(label=run)
    if not re.fullmatch(r'[\w][\w .-]{0,39}', name): raise Refused('use a short name')
    if note and scrub(note)[1]: raise Refused('the note looks like it contains private data')
    key = 'B-' + uuid.uuid4().hex[:8]; d = builds.home(store, log.project, key); d.mkdir(parents=True, mode=0o700)
    try:
        if source:
            m0 = builds.meta(store, log.project, source); shutil.copytree(builds.home(store, log.project, source) / 'base', d / 'base'); shutil.copytree(builds.home(store, log.project, source) / 'work', d / 'work'); baseline = m0['baseline']; origin = source
        else:
            s = version_at(store, root, c, letter, side if side == 'staged' else 'staged', run) if letter else staged.Scope(root, c, side=side); files = {p: v for p, v in s.now.items()} | {p: v for p, v in s.other.items() if v}; (d / 'base').mkdir()
            staged.write(d / 'base', files, s.blobs([o for _, o in files.values()], 600_000_000), 0o600); shutil.copytree(d / 'base', d / 'work'); baseline = s.identity if not letter else digest(pack(sorted(files.items()))); origin = f'version {letter.upper()}' if letter else side
        if patch:
            text = Path(patch).read_text(); bad = [p for p in re.findall(r'^(?:\+\+\+|---) (?:[ab]/)?(.+?)(?:\t.*)?$', text, re.M) if p != '/dev/null' and (p.startswith('/') or '..' in Path(p).parts)]
            if bad: raise Refused('the patch leaves this folder')
            r = subprocess.run(['/usr/bin/git', 'apply', '--unsafe-paths', '--directory=' + str(d / 'work'), '-p1', '-'], input=text.encode(), capture_output=True, cwd='/', env=dict(PATH='/usr/bin:/bin', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_CEILING_DIRECTORIES='/'))
            if r.returncode: raise Refused('the patch does not apply to this version')
    except BaseException: shutil.rmtree(d, ignore_errors=True); raise
    m = dict(id=key, run=run, created=time.time(), builder='host', authors=['host'] if not source else [*m0['authors'], 'host'], caller=caller, task=note or name, boundaries=[], side=side, baseline=baseline, checks=[], plan=None, attempts=0, inspections=0, state='produced', twins='', parent=source, name=name, origin=origin)
    p = builds.pair(None, c, builds.subject(store, log.project, m)); m.update(identity=p.identity, changes=p.changes); builds.save(store, log.project, m); log.append(run, 'branch.created', dict(build=key, name=name, origin=origin, baseline=baseline, note=note)); return m


def run_on(store, root, project, c, commands, folder, name, known):
    out = []
    for cmd in commands:
        text = known[cmd]['command'] if cmd in known else cmd; r = checks.run(root, c, text, side=name, folder=folder, identity=name, extra=known.get(cmd, {}).get('extra', ())); out.append(dict(name=cmd if cmd in known else checks.called(known, cmd), command=cmd, outcome=r['outcome'], seconds=r['seconds'], tail=r['tail'][-500:]))
    return out


def compare(store, root, caller, ids, commands):
    """The unchanged version and every alternative, same checks, same isolation. Reports, never decides."""
    root = root_of(root); c = store.settings(root); log = Journal(store, root, caller); ms = [builds.meta(store, log.project, i) for i in ids]; known = checks.saved(store, root)
    if not ms: raise Refused('name at least one alternative. See: peerless build list')
    if len({m['baseline'] for m in ms}) > 1: raise Refused('these alternatives started from different versions, so the difference could come from that')
    commands = list(commands) or [k for k, v in known.items() if v['required']]
    if not commands: raise Refused('name the check that should tell them apart, with --check')
    home = lambda m: builds.home(store, log.project, m['id']); rows = [dict(id='unchanged', name='unchanged version', files=[], checks=run_on(store, root, log.project, c, commands, home(ms[0]) / 'base', 'unchanged', known))]
    for m in ms:
        s = builds.refresh(store, log.project, m, c, caller); rows.append(dict(id=m['id'], name=m.get('name') or decision.name(m['builder']), files=[x['path'] for x in s.changes], checks=run_on(store, root, log.project, c, commands, home(m) / 'work', m['id'], known)))
    rivals = rows[1:] if len(ms) > 1 else rows          # a single alternative is compared with the unchanged version
    split = [n for n in {x['command'] for x in rows[1]['checks']} if len({next(x['outcome'] for x in r['checks'] if x['command'] == n) for r in rivals}) > 1]
    return dict(constant=['the starting version', 'the checks', 'the isolation'], differs=sorted({f for r in rows[1:] for f in r['files']}), rows=rows, told_apart_by=sorted(split), model_calls=0, note='One run of these checks on this version. It says nothing about which assistant is better in general.')


# --- settle a disagreement
def predictions(store, root, caller, finding, side='staged', run=''):
    d = track.standing(store, root, caller, side, run); f = next((f for f in d['findings'] if f['id'] == finding), None)
    if not f: raise Refused('unknown finding. See: peerless findings')
    against = [r['reviewer'] for r in d['reviewers'] if r['state'] == 'current' and r.get('disposition') == 'approve']; taste = f['severity'] == 'low' and not f.get('test')
    return dict(finding=f, against=against, taste=taste, if_right='The test fails on this version, because the problem exists.', if_wrong='The test passes on this version.', smallest_test=f.get('test') or 'not proposed', question=None if taste else f"What observation would settle this: {f['issue']}", for_you='This is a matter of taste. No test can settle it, so it is your decision.' if taste else '')


def settle(store, root, caller, finding, command, test='', others=(), side='staged', run='', timeout=120):
    """One test on this version and on each alternative. A test that gives the same answer everywhere settles nothing."""
    root = root_of(root); c = store.settings(root); p = predictions(store, root, caller, finding, side, run)
    if p['taste']: return p | dict(result='your decision', rows=[])
    log = Journal(store, root, caller); tmp = builds.home(store, log.project) / ('T-' + uuid.uuid4().hex[:8]); rows = []
    try:
        s, _ = staged.export(root, c, tmp / 'here', side=side); places = [('this version', tmp / 'here', s.identity)] + [(i, builds.home(store, log.project, i) / 'work', builds.meta(store, log.project, i)['identity']) for i in others]
        source = Path(test) if test else None
        if source and (not source.is_file() or source.stat().st_size > 100_000): raise Refused('the test file was not found')
        for name, folder, identity in places:
            here = folder
            if source:
                here = tmp / ('with-test-' + str(len(rows))); shutil.copytree(folder, here); target = here / source.name
                if target.exists(): raise Refused(f'{source.name} already exists in the project, choose another name')
                target.write_bytes(source.read_bytes())
            r = checks.run(root, c, command, side=side if name == 'this version' else 'alternative', folder=here, identity=identity, timeout=timeout); rows.append(dict(where=name, outcome=r['outcome'], tail=r['tail'][-600:], why=r['why']))
    finally: shutil.rmtree(tmp, ignore_errors=True)
    here = rows[0]['outcome']; seen = {r['outcome'] for r in rows}
    if 'error' in seen: result, why = 'not settled', 'the test could not run everywhere'
    elif len(rows) > 1 and len(seen) == 1: result, why = 'not settled', f"the test {'passes' if here == 'passed' else 'fails'} everywhere, so it does not tell the versions apart"
    elif len(rows) == 1: result, why = ('claim reproduced', 'it fails as predicted') if here == 'failed' else ('claim not reproduced', 'it passes, so this test does not show the problem'); why += '. Add a fixed alternative to be sure the test looks at the right thing'
    else: result, why = ('claim confirmed', 'it fails here and passes on an alternative') if here == 'failed' else ('claim not reproduced', 'it passes here')
    if result == 'claim confirmed' or result == 'claim not reproduced' and len(rows) > 1: log.append(log.current(label=run), 'check.finished', dict(check=checks.key(command, [digest(source.read_bytes())] if source else ()), name=f'settle {finding}' if source else checks.called(checks.saved(store, root), command), outcome=here, seconds=0, identity=s.identity, target=side, environment='copy', required=False, covers=[finding]))
    minority = p['finding']['by'] if result == 'claim confirmed' and len(p['against']) >= len(p['finding']['by']) else []
    return p | dict(result=result, why=why, rows=rows, correct_minority=minority, model_calls=0)


def keep_test(store, root, caller, finding, test, where, side='working', run=''):
    """Offer the test as a candidate. It reaches the project only through: peerless build apply"""
    if Path(where).is_absolute() or '..' in Path(where).parts: raise Refused('choose a path inside this folder')
    m = branch(store, root, caller, 'test for ' + finding, side, note=f'Keep the test that settled {finding}', run=run); d = builds.home(store, Journal(store, root, caller).project, m['id']) / 'work' / where
    if d.exists(): raise Refused('that file already exists')
    d.parent.mkdir(parents=True, exist_ok=True); d.write_bytes(Path(test).read_bytes()); return m


# --- several fixes
def queue(store, root, caller, side='staged', run=''):
    """Open findings in groups that can be fixed separately. Files that depend on each other stay together."""
    from .trace import graph
    root = root_of(root); d = track.standing(store, root, caller, side, run); todo = [f for f in d['findings'] if f['blocking'] and f['state'] in ('open', 'needs a recheck')]
    if not todo: raise Refused('no verified problem is waiting for a fix')
    with staged.View(root, store.settings(root), side=side) as v: g = graph(v)
    groups = []
    for f in todo:
        near = {f['path']} | g['deps'].get(f['path'], set()) | {p for p, ds in g['deps'].items() if f['path'] in ds}; hit = [x for x in groups if x['near'] & near and (f['path'] in x['files'] or g['deps'].get(f['path'], set()) & x['files'] or any(f['path'] in g['deps'].get(p, set()) for p in x['files']))]
        new = dict(findings=[f], files={f['path']}, near=near)
        for x in hit: groups.remove(x); new = dict(findings=x['findings'] + new['findings'], files=x['files'] | new['files'], near=x['near'] | new['near'])
        groups.append(new)
    tests = [p for p in g['texts'] if re.search(r'(?:^|[/_.])(?:tests?|spec)(?:[/_.]|$)', p, re.I)]
    return [dict(number=n, findings=[dict(id=f['id'], issue=f['issue'], path=f['path'], line=f['line'], fix=f.get('test', '')) for f in x['findings']], files=sorted(x['files'] | {t for t in tests if g['deps'].get(t, set()) & x['files']}), alone=len(x['files']) == 1) for n, x in enumerate(groups, 1)]


def combine(store, root, caller, ids, commands, run=''):
    """Merge separate candidates, then test the result. Parts that pass alone can still fail together."""
    root = root_of(root); c = store.settings(root); log = Journal(store, root, caller); ms = [builds.meta(store, log.project, i) for i in ids]; known = checks.saved(store, root); commands = list(commands) or list(dict.fromkeys(x for m in ms for x in m['checks'])) or [k for k, v in known.items() if v['required']]
    if len(ms) < 2: raise Refused('name at least two builds')
    if len({m['baseline'] for m in ms}) > 1: raise Refused('these builds started from different versions. Start them together')
    if not commands: raise Refused('name the check for the combined result with --check')
    home = lambda m: builds.home(store, log.project, m['id'])
    def merged(parts, target):
        shutil.copytree(home(parts[0]) / 'base', target); clash = []
        for m in parts:
            for x in builds.meta(store, log.project, m['id']).get('changes', []):
                for path in dict.fromkeys((x.get('was', x['path']), x['path'])):
                    base, mine, out = home(m) / 'base' / path, home(m) / 'work' / path, target / path; a = base.read_bytes() if base.is_file() else None; b = mine.read_bytes() if mine.is_file() else None; now = out.read_bytes() if out.is_file() else None
                    if now == b: continue
                    if now == a:
                        if b is None: out.unlink()
                        else: out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b)
                        continue
                    if a is not None and b is not None and now is not None:
                        r = subprocess.run(['/usr/bin/git', 'merge-file', '-p', '--diff3', str(out), str(base), str(mine)], capture_output=True, env=dict(PATH='/usr/bin:/bin'))
                        if r.returncode == 0: out.write_bytes(r.stdout); continue
                    clash.append(path)
        return clash
    key = 'B-' + uuid.uuid4().hex[:8]; d = builds.home(store, log.project, key); d.mkdir(parents=True, mode=0o700); clash = merged(ms, d / 'work')
    if clash: shutil.rmtree(d, ignore_errors=True); return dict(state='conflict', files=sorted(set(clash)), parts=ids, next='These builds change the same lines. Decide which change wins, then build the other one again on top of it')
    shutil.copytree(home(ms[0]) / 'base', d / 'base'); authors = list(dict.fromkeys(a for m in ms for a in m['authors'])); run = ms[0]['run']
    m = dict(id=key, run=run, created=time.time(), builder=authors[0], authors=authors, caller=caller, task='Combined: ' + '; '.join(x['task'][:120] for x in ms), boundaries=[], side=ms[0]['side'], baseline=ms[0]['baseline'], checks=commands, plan=None, attempts=0, inspections=0, state='produced', twins='', parent='', name='combined', parts=ids)
    p = builds.pair(None, c, builds.subject(store, log.project, m)); m.update(identity=p.identity, changes=p.changes); builds.save(store, log.project, m); log.append(run, 'build.started', dict(build=key, builder=authors[0], base=m['baseline'], boundaries=[], parts=ids), id='build-' + key)
    log.append(run, 'build.produced', dict(build=key, builder=authors[0], attempt=0, state='produced', identity=p.identity, changes=p.changes, summary='Combined from ' + ', '.join(ids)))
    alone = {x['id']: run_on(store, root, log.project, c, commands, home(x) / 'work', x['id'], known) for x in ms}; together = builds.check(store, root, caller, m, commands); bad = [r['name'] for r in together if r['outcome'] != 'passed']; pair_ = []
    if bad and all(r['outcome'] == 'passed' for rs in alone.values() for r in rs) and len(ms) > 2:
        for a, b in itertools.combinations(ms, 2):
            t = d / 'pair'; shutil.rmtree(t, ignore_errors=True)
            if not merged([a, b], t) and any(r['outcome'] != 'passed' for r in run_on(store, root, log.project, c, commands, t, 'pair', known)): pair_ = [a['id'], b['id']]; break
        shutil.rmtree(d / 'pair', ignore_errors=True)
    elif bad and all(r['outcome'] == 'passed' for rs in alone.values() for r in rs): pair_ = ids
    return dict(state='works together' if not bad else 'fails together' if pair_ else 'fails', build=key, parts=ids, alone={k: [dict(name=r['name'], outcome=r['outcome']) for r in v] for k, v in alone.items()}, combined=[dict(name=r['name'], outcome=r['outcome'], tail=r['tail'][-500:]) for r in together], interacting=pair_, next=f'peerless build inspect {key}' if not bad else f"Nothing was written to your project. Leave out one of {' and '.join(pair_)}, or repair it" if pair_ else 'Nothing was written to your project. Look at the failing check')
