"""Commands for people at a terminal. Each one is a thin layer over the same functions the assistants and viewer use."""
import json, os, re, sys, time
from pathlib import Path
from . import checks, decision, more, progress as rounds, savings, show, talk, track, work
from .evidence import PROVIDERS, Refused, preferences, root_of, scrub
from .journal import Journal

ALIAS = {'gemini': 'antigravity', 'google': 'antigravity', 'agy': 'antigravity', 'openai': 'codex', 'anthropic': 'claude', 'claude-code': 'claude'} | {p: p for p in PROVIDERS}
DEFAULT_TASK = 'Review this change. Decide whether it is correct and complete for its purpose. Check boundary cases, callers and tests, and name the smallest test for each problem.'
STATE = {}


def who(text):
    out = []
    for x in re.split(r'[,\s]+', text.strip().lower()):
        if not x: continue
        if x not in ALIAS: raise Refused(f'unknown assistant {x}. Use claude, codex or gemini')
        if ALIAS[x] not in out: out.append(ALIAS[x])
    return out


def host():
    """The assistant this terminal belongs to, if any. Reviewers must be someone else."""
    if os.environ.get('CLAUDECODE') or os.environ.get('CLAUDE_CODE_ENTRYPOINT'): return 'claude'
    if any(k.startswith('CODEX_') for k in os.environ): return 'codex'
    if any(k.startswith(('ANTIGRAVITY_', 'GEMINI_CLI')) for k in os.environ): return 'antigravity'
    return ''


def seats(args):
    """(coordinator, reviewers). The coordinator's provider never reviews, so the author should be the coordinator."""
    chosen = who(args.reviewers) if getattr(args, 'reviewers', '') else preferences()['reviewers']; author = who(args.author)[0] if getattr(args, 'author', '') else host() or preferences()['author']
    if author and author in chosen: raise Refused(f'{decision.name(author)} wrote or coordinates this change, so it cannot also be the independent reviewer. If another assistant wrote it: --author NAME' if hasattr(args, 'author') else f'You are inside {decision.name(author)}, so ask one of the others. To ask {decision.name(author)} itself, run this in Terminal')
    caller = author or next(p for p in ('claude', 'codex', 'antigravity') if p not in chosen)
    others = [p for p in PROVIDERS if p != caller]; args.away = {}
    if not chosen:
        from . import peers
        from .evidence import config
        here = peers.available(config()); found = [p for p in others if not here.get(p)]
        if not demo_profile() and found:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(3) as pool: args.away = {p: why for p, why in zip(found, pool.map(peers.signed_out, found)) if why}
        fit = [p for p in found if p not in args.away]
        if fit: return caller, fit          # only those that can answer. A program that is not here is not in the way
        if not here.get(caller) and not (not demo_profile() and peers.signed_out(caller)): return caller, [caller]          # nobody else can answer: a fresh session of the same assistant
        if found: return caller, found
    return caller, chosen or others


def add(sub):
    def cmd(name, text, root=True):
        x = sub.add_parser(name, help=text, description=text)
        if root: x.add_argument('root', nargs='?', default='.')
        x.add_argument('--json', action='store_true', help='machine-readable output'); x.add_argument('--run', default='', metavar='TASK', help='task label or ID, default: the current one')
        x.set_defaults(verb=name); return x
    def scope(x): x.add_argument('--scope', choices=['staged', 'working'], default='staged')
    def people(x):
        x.add_argument('--with', dest='reviewers', default='', metavar='NAMES', help='reviewers, for example codex,gemini'); x.add_argument('--author', default='', help='the assistant that wrote the change. It will not review it')
        x.add_argument('--model', action='append', default=[], metavar='PROVIDER=ID'); x.add_argument('--effort', action='append', default=[], metavar='PROVIDER=LEVEL')
    def anyway(x): x.add_argument('--anyway', action='store_true', help='ask again even when another round is unlikely to change anything')
    x = cmd('check', 'Commit gate: exit 0 only when exactly this version was reviewed and checked. Local, read-only'); scope(x); x.add_argument('--tests-only', action='store_true', help='also exit 0 when your tests pass on exactly this version and nothing else is open, without any AI review')
    x = cmd('test', 'Run a command on a private copy of the staged files'); x.add_argument('command', nargs='?', default=''); scope(x); x.add_argument('--root', dest='at', default='')
    x.add_argument('--save', default='', metavar='NAME', help='remember this command for this folder'); x.add_argument('--with', dest='extra', action='append', default=[], metavar='PATH', help='also copy an untracked folder such as node_modules')
    x.add_argument('--covers', action='append', default=[], metavar='ID', help='finding or requirement this check proves'); x.add_argument('--optional', action='store_true'); x.add_argument('--timeout', type=int, default=300)
    x.add_argument('--read', action='append', default=[], metavar='FOLDER', help='let tests read this folder with a tool in your home folder, from now on')
    x.add_argument('--no-sandbox', action='store_true', help='run without isolation. Only for commands you trust')
    x.add_argument('--set-aside', dest='aside', default='', metavar='WHY', help='do not run it: its earlier results stop counting. Always shown, with your reason')
    x = cmd('findings', 'List reported issues and whether they still apply'); scope(x)
    x = cmd('recheck', 'Ask one fresh reviewer whether earlier issues are gone', False); anyway(x); x.add_argument('ids', nargs='*', metavar='ID'); x.add_argument('--root', dest='root', default='.'); scope(x); people(x); x.add_argument('--yes', action='store_true')
    x = cmd('decide', 'Set a finding aside, reopen it, or join two', False); x.add_argument('id'); x.add_argument('decision', choices=['reject', 'accept-risk', 'reopen', 'same-as']); x.add_argument('other', nargs='?', default=''); x.add_argument('--reason', default=''); x.add_argument('--root', dest='root', default='.')
    x = cmd('waive', 'Accept this exact version without the missing review. Always shown as waived'); x.add_argument('--reason', required=True); scope(x)
    work.add(sub, cmd, scope, people); more.add(sub, cmd, scope, people)
    talk.add(cmd)
    x = cmd('demo', 'Offline example: three assistants talk about one small bug. No account, no network', False); x.add_argument('--staged', action='store_true', help='the longer example: a bug that only the staged version has'); x.add_argument('--with', dest='reviewers', default='', metavar='NAMES', help='send this small example to real assistants. Shows what would be sent first'); x.add_argument('--yes', action='store_true'); x.add_argument('--wrong-fix', action='store_true', help='stage a fix that does not work'); x.add_argument('--pause', action='store_true', help='wait for Enter after each step'); x.add_argument('--live', action='store_true', help='watch it in the local page'); x.add_argument('--no-open', action='store_true')
    x = cmd('allow', 'Let reviews read a path that is withheld because of its name, such as accounts/', False); x.add_argument('path', nargs='?', default=''); x.add_argument('--remove', action='store_true'); x.add_argument('--root', dest='root', default='.')
    x = cmd('tasks', 'List, switch, label, close or delete tasks of this folder'); x.add_argument('--open', dest='select', default=''); x.add_argument('--new', default=''); x.add_argument('--label', default=''); x.add_argument('--close', default=''); x.add_argument('--delete', default=''); x.add_argument('--dry-run', action='store_true')


def review_options(x):
    """New options on the existing review command."""
    x.add_argument('--with', dest='reviewers', default='', metavar='NAMES', help='reviewers, for example codex,gemini'); x.add_argument('--author', default='', help='the assistant that wrote the change')
    x.add_argument('--about', default='', help='what the change is supposed to do'); x.add_argument('--yes', action='store_true', help='send without asking'); x.add_argument('--anyway', action='store_true', help='ask again even when another round is unlikely to change anything'); x.add_argument('--json', action='store_true')
    x.add_argument('--blind', action='store_true', help='do not ask about earlier findings'); x.add_argument('--run', default='', metavar='TASK')


def wait(store, root, caller, job):
    from .engine import FINAL
    on = show.color(sys.stderr); begin = time.time(); last = ''
    if sys.stderr.isatty(): print('Waiting for the answers. Ctrl+C stops the review and keeps what has arrived.', file=sys.stderr)
    try:
        while True:
            s = store.view(root, caller, job, wait=2); text = progress(store, root, caller, job, begin)
            if text != last and sys.stderr.isatty(): print('\r\033[K' + text if on else text, end='' if on else '\n', file=sys.stderr, flush=True); last = text
            if s['state'] in FINAL: break
    except KeyboardInterrupt:
        store.view(root, caller, job, 'cancel'); print('\nStopped. Answers that already arrived are kept.', file=sys.stderr)
        while store.view(root, caller, job, wait=2)['state'] not in FINAL: pass
    if on: print('\r\033[K', end='', file=sys.stderr)
    return s['state']


def ids(values):
    out = {}
    for v in values:
        p, sep, value = v.partition('=')
        if not sep: raise Refused('expected PROVIDER=VALUE')
        out[who(p)[0]] = value
    from . import routing
    return routing.overrides(out)


def emit(args, data, text):
    print(json.dumps(data, ensure_ascii=False, indent=2) if args.json or text is None else text)


def plan_review(store, root, caller, chosen, side, task, models=None, efforts=None, focus=(), run='', named=False, author='', blind=False):
    """What a review would send, to whom, and at most how many calls. No network and no model."""
    from . import brief, peers
    scope = {'staged': 'staged', 'working': 'changes'}[side]; now = track.observe(root, store.settings(root), side)
    if now['state'] == 'empty':
        from . import staged
        raise Refused(staged.nothing(side, now['omitted']) + ('. Look at it yourself. Your own tests still run on it: peerless test "your command"' if now['omitted'] else '. Next: git add <files>, then peerless review' if side == 'staged' else ''))
    if now['state'] != 'ok': raise Refused(now['reason'])
    from . import registry
    ready = peers.available(store.settings(root)); known = brief.cache(); ask = [r for r in chosen if not ready.get(r) and not (known.get(r) or {}).get('models')]
    if ask and not demo_profile():          # the first time on this computer
        print(f"Asking {decision.join(decision.name(r) for r in ask)} once which models are available. Nothing from your project is sent.", file=sys.stderr); registry.read(providers=ask)
    with store.db() as db: project = store.bind(db, root, caller)['project']
    issues = [] if blind else track.open_issues(store, root, caller, project, scope, only=focus, run=run)
    solo = chosen == [caller]; peer = chosen[0] if len(chosen) == 1 and not solo else ''; p = brief.preview(root, caller, task, 'standard' if len(chosen) > 1 else 'quick' if focus else 'auto', scope, peer, False, False, 'both' if len(chosen) > 1 else 'single', models, efforts, issues, store)
    here = peers.available(store.settings(root)); rows = []; away = {} if demo_profile() else {r: peers.signed_out(r) for r in chosen if not here.get(r)}
    for r in chosen:
        x = p['participants'].get(r, {}); problem = here.get(r) or away.get(r) or x.get('blocked') or ''
        rows.append(dict(reviewer=r, solo=solo, model=x.get('model'), effort=x.get('effort'), tokens=x.get('estimated_initial_input', 0), problem=problem, why=savings.why(r, dict(x, model=None if (models or {}).get(r) else x.get('model')), p['routing'], decision.name, solo, named, author)))
    rounds = len(chosen) if blind else min(p['envelope'][2], store.settings(root)['calls']); lines = {}
    if side == 'staged':
        from . import staged
        with staged.View(root, store.settings(root)) as v: lines = {k: sum(b - a + 1 for a, b in s) for k, s in v.lines.items()}; omitted = v.describe()['omitted']
    else: omitted = now['omitted']
    side_text = {'staged': 'staged changes in this folder. The working copy is not sent', 'working': 'changed working files in this folder'}[side]
    return dict(network_calls=0, scope=side, identity=now['identity'], scope_text=side_text, files=[dict(x, lines=lines.get(x['path'])) for x in now['changes']], omitted=omitted, reviewers=rows, destinations=[f"{decision.name(r)} ({track.FAMILY[r]})" for r in chosen],
                calls=len(chosen), limit=rounds, open_issues=[i['id'] for i in issues], cost='uses your existing subscription or plan for each assistant, price unknown',
                protection='each reviewer runs without tools, files or shell. It gets your question, lines from the files above and from related files, some other file paths of this folder, and open findings. Recognised secrets are replaced. What the provider keeps is up to the provider', batches=p['batches'], whole_file_tokens=savings.whole(root, store.settings(root), side))


def demo_profile():
    from . import demo
    from .evidence import STATE
    return demo.active(STATE)


def send(store, root, caller, chosen, side, task, args, focus=(), identity=None):
    scope = {'staged': 'staged', 'working': 'changes'}[side]; both = len(chosen) > 1
    q = store.start(root, caller, task, '', scope, chosen[0] if not both and chosen != [caller] else '', memory='none', mode='standard' if both else 'quick' if focus else 'auto', participation='both' if both else 'single', models=ids(args.model), efforts=ids(args.effort), focus=focus, blind=getattr(args, 'blind', False), label=args.run, expect=identity and dict(identity=identity))
    try: wait(store, root, caller, q['job'])
    except KeyboardInterrupt: store.view(root, caller, q['job'], 'cancel'); raise          # pressed just outside the waiting loop: the review must not go on alone
    return q


def progress(store, root, caller, job, begin):
    log = Journal(store, root, caller); run = log.current(create=False); state = {}; left = None
    for e in log.events(run) if run else []:
        d = e['data']
        if d.get('review') != job: continue
        if e['kind'] == 'review.requested': state = {p: 'waiting' for p in d['reviewers']}
        if e['kind'] == 'call.started': state[d['reviewer']] = 'running'; left = d['left']
        if e['kind'] == 'call.finished': state[d['reviewer']] = 'received' if d['status'] == 'ok' else 'no answer'
    return f"{int(time.time() - begin)} s  " + '  '.join(f'{decision.name(p)}: {s}' for p, s in state.items()) + (f'  calls left: {left}' if left is not None else '')


def confirm(text):
    if not sys.stdin.isatty() or not sys.stdout.isatty(): return False
    print(text, end=' ', flush=True); return sys.stdin.readline().strip().lower() in ('y', 'yes')


def handle(args):
    """Run one command. Returns the exit code. Without history, everything recorded for it is deleted at the end."""
    try: return act(args)
    finally:
        if args.verb not in ('demo', 'setup') and not preferences()['keep_history']: clear()


def clear():
    from .engine import Store
    from . import builds
    store = Store()
    with store.db() as db:
        for t in ('events', 'runs'): db.execute('DELETE FROM ' + t)
        db.execute('DELETE FROM jobs WHERE lease<?', (time.time(),))
    builds.purge(store); talk.purge(store)


def act(args):
    if args.verb == 'demo': return perform(args, None)          # the example has its own records and leaves nothing behind
    from .engine import Store
    store = Store(); store.person = not host()
    try: return perform(args, store)
    finally: store.rest()


def perform(args, store):
    name = args.verb
    if name == 'demo':
        from . import demo
        if args.live: demo.watch(not args.no_open); return 0
        if args.reviewers: return demo.real(who(args.reviewers), args.yes, confirm)
        if not (args.staged or args.wrong_fix or args.json): return 0 if demo.chat(print, (lambda: input('\n[Enter] ')) if args.pause else lambda: None) else 1
        d = demo.story('now >= expiry' if args.wrong_fix else demo.GOOD, (lambda *a: None) if args.json else print, (lambda: input('\n[Enter] ')) if args.pause else lambda: None)
        if args.json: print(json.dumps(d, ensure_ascii=False, indent=2))
        return 0 if d['decision'] == ('changes_requested' if args.wrong_fix else 'verified') else 1
    at = getattr(args, 'at', '') or getattr(args, 'root', '.')
    if name == 'test' and not getattr(args, 'at', '') and args.root not in ('.',) and not args.command: args.command, at = args.root, '.'         # peerless test "command"
    if name == 'test' and args.command and at == args.root and not Path(at).is_dir(): raise Refused(f'put the whole command in quotes: peerless test "{args.root} {args.command}"')
    anywhere = name in ('setup', 'support') or name == 'adapter' and args.action != 'ask'          # these are about this computer, not about a project
    try: root = root_of(Path(at).resolve())
    except Refused:
        if not anywhere: raise
        root = None
    log = lambda: Journal(store, root, host() or 'claude')
    if name == 'talk': return talk.handle(args, store, root, emit, seats, confirm)
    if name in more.VERBS: return more.handle(args, store, root, emit, seats, ids, wait, confirm)
    if name in ('plan', 'build', 'handoff', 'resume', 'live', 'replay', 'note', 'challenge', 'stop', 'trace'): return work.handle(args, store, root, dict(emit=emit, seats=seats, ids=ids, wait=wait, confirm=confirm))
    if name in ('status', 'check'):
        d = track.standing(store, root, side=args.scope, run=args.run); emit(args, d, show.standing(d, tests=name == 'check' and args.tests_only)); return 0 if name == 'check' and args.tests_only and d['tests_only'] else d['exit'] if name == 'check' or d['decision'] == 'unavailable' else 0
    if name == 'findings':
        d = track.standing(store, root, side=args.scope, run=args.run); emit(args, d['findings'], show.findings(d)); return 0
    if name == 'test':
        known = checks.saved(store, root); todo = []
        if args.read:
            print('Tests may read from now on: ' + ', '.join(checks.may_read(args.read)), file=sys.stderr)
            if not args.command and not known: return 0
        if args.aside: return aside(args, store, root, known, log())
        if args.save:
            if not args.command: raise Refused('name the command to remember')
            checks.save(store, root, args.save, args.command, args.extra, not args.optional); known = checks.saved(store, root)
        if args.command: todo = [(args.save or (args.command if args.command in known else ''), known[args.command]['command'] if args.command in known else args.command, known.get(args.command, {}).get('extra') or args.extra)]
        else: todo = [(k, v['command'], v['extra']) for k, v in known.items()]
        if not todo: raise Refused('no command yet. Try: peerless test "python -m pytest -q" --save tests')
        out = [checks.record(store, root, c, name=n, side=args.scope, extra=x, required=not args.optional, covers=args.covers, timeout=args.timeout, unsafe=args.no_sandbox, label=args.run) for n, c, x in todo]
        emit(args, out, '\n'.join(show.check(r) for r in out)); return 0 if all(r['outcome'] == 'passed' for r in out) else 1 if any(r['outcome'] == 'error' for r in out) else 5
    if name == 'decide':
        d = track.standing(store, root, run=args.run); known = {k['id'] for k in d['findings']}; j = log(); run = j.current(create=False, label=args.run)
        if args.id not in known: raise Refused('unknown finding. See: peerless findings')
        if args.decision == 'same-as':
            if args.other not in known or args.other == args.id: raise Refused('name the other finding')
            j.append(run, 'finding.linked', dict(id=args.id, same_as=args.other))
        else:
            if args.decision != 'reopen' and not args.reason: raise Refused('say why with --reason')
            j.append(run, 'finding.decided', dict(id=args.id, decision={'reject': 'rejected', 'accept-risk': 'accepted_risk', 'reopen': 'reopened'}[args.decision], reason=args.reason))
        d = track.standing(store, root, run=args.run); emit(args, d, show.standing(d)); return 0
    if name == 'waive':
        d = track.standing(store, root, side=args.scope, run=args.run)
        if d['decision'] in ('verified', 'nothing_staged', 'unavailable'): raise Refused('there is nothing to waive')
        j = log(); j.append(j.current(label=args.run), 'waived', dict(identity=d['identity'], reason=args.reason)); d = track.standing(store, root, side=args.scope, run=args.run); emit(args, d, show.standing(d)); return 0
    if name == 'allow': return allow(args, store, root)
    if name == 'tasks': return tasks(args, store, root, log())
    if name in ('review', 'recheck'):
        caller, chosen = seats(args); side = args.scope if args.scope in ('staged', 'working') else 'staged'; focus = []
        if name == 'recheck':
            d = track.standing(store, root, caller, side, args.run); focus = args.ids or [k['id'] for k in d['findings'] if k['blocking'] and k['state'] in ('open', 'needs a recheck', 'recheck by its own author only')]
            if not focus: raise Refused('no earlier finding is waiting for a recheck')
            if not args.reviewers: first = {p for k in d['findings'] if k['id'] in focus for p in k['by']}; chosen = sorted(chosen, key=lambda p: p in first)[:1]       # someone new when possible
            task = 'Recheck only the listed open_issues against the version you are shown. For each one say in closures whether the shown lines prove it is resolved. Report a new finding only if the fix itself introduces it.'
        else: task = DEFAULT_TASK + (f' Purpose of the change: {args.about}' if args.about else '')
        if scrub(task)[1]: raise Refused('the description looks like it contains private data')
        before = track.standing(store, root, caller, side, args.run)
        p = plan_review(store, root, caller, chosen, side, task, ids(args.model), ids(args.effort), focus, args.run, named=bool(getattr(args, 'reviewers', '')), author=host() or (who(args.author)[0] if getattr(args, 'author', '') else ''), blind=bool(getattr(args, 'blind', False)))
        again = f"peerless {name}{' ' + ' '.join(args.ids) if name == 'recheck' and args.ids else ''}{' --scope working' if side == 'working' else ''}{' --with ' + args.reviewers if args.reviewers else ''} --yes"; p['confirm'] = again
        p['away'] = [dict(reviewer=r, problem=why) for r, why in args.away.items() if r not in chosen]
        if all(r['problem'] for r in p['reviewers']): raise Refused('no reviewer is available: ' + '; '.join(f"{decision.name(r['reviewer'])} {r['problem']}" for r in p['reviewers']) + '. See: peerless setup')
        why = rounds.enough(before['progress'], before, chosen)
        if why: p['stop'] = why
        if why and args.yes and not args.anyway: raise Refused(why)
        if not args.yes:
            if sys.stdin.isatty() and not args.json: p['confirm'] = 'type y to send this, or press Enter to send nothing'
            emit(args, p, show.preview(p))
            if args.json: return 0
            if not confirm('Send this now? [y/N]'):
                if sys.stdin.isatty() and sys.stdout.isatty(): print('Nothing was sent. The preview is there again whenever you want: peerless ' + name)
                return 0
            if track.observe(root, store.settings(root), side).get('identity') != p['identity']: raise Refused('the files changed since the preview. Look at the new preview first')
        q = send(store, root, caller, chosen, side, task, args, focus, p['identity']); d = track.standing(store, root, caller, side, args.run); emit(args, d, show.standing(d, sent=track.asked(log(), q['job'], args.run) or None)); return 0
    raise Refused('unknown command')


def aside(args, store, root, known, j):
    """A command that was only tried should not block this task for ever. Recorded with a reason and always shown."""
    from . import checks
    if not args.command: raise Refused('name the check: peerless test "its name" --set-aside "why"')
    run = j.current(create=False, label=args.run); seen = {}
    for e in j.events(run) if run else ():          # the same command with other folders next to it is another check with the same name
        if e['kind'] == 'check.finished' and e['data']['name'] in (args.command, checks.label(args.command)): seen.setdefault(e['data']['check'], set()).add(e['data']['outcome'])
    if not seen: raise Refused(f'no result of "{args.command}" in this task. See: peerless status')
    if args.command in known: raise Refused(f'{args.command} is a saved check of this folder, so it stays. To accept this version without it: peerless waive --reason "why"')
    for key in [k for k, was in seen.items() if was != {'passed'}] or list(seen): j.append(run, 'check.set_aside', dict(check=key, name=args.command, reason=args.aside))
    d = track.standing(store, root, run=args.run); emit(args, d, show.standing(d)); return 0


def allow(args, store, root):
    from . import staged
    from .evidence import HARD
    with store.db() as db:
        project = store.bind(db, root, host() or 'claude')['project']; path = args.path.strip().strip('/')
        if path:
            if path.startswith(('..', '/')) or '..' in Path(path).parts or path in ('.', '*', '**'): raise Refused('name one file or folder inside this project')
            if any(HARD.match(x) for x in Path(path).parts): raise Refused('files made to hold credentials are never sent')
            if args.remove: db.execute('DELETE FROM allowed WHERE project=? AND path=?', (project, path))
            else: db.execute('INSERT OR IGNORE INTO allowed VALUES(?,?)', (project, path))
    c = store.settings(root); hidden = []
    for side in ('staged', 'working'):
        try: hidden += [p for p in staged.Scope(root, c, side=side).hidden if p not in hidden]
        except Refused: pass
    data = dict(allowed=c['allow'], withheld=hidden)
    emit(args, data, '\n'.join(['Allowed in this folder: ' + (', '.join(c['allow']) or 'nothing extra')] + [f'Withheld by name: {p}' for p in hidden] + ['Lines that look like secrets are removed in any case.'])); return 0


def tasks(args, store, root, j):
    if args.new: j.append(j.current(label=args.new), 'message', dict(text='task started'))
    if args.select:
        run = j.current(create=False, label=args.select)
        if not run: raise Refused('no such task')
        j.close(run, False)
    run = j.current(create=False, label=args.run)
    if args.label and run: j.label(run, args.label)
    if args.close: j.close(j.current(create=False, label=args.close) or args.close)
    if args.delete:
        target = j.current(create=False, label=args.delete) or args.delete; j.row(target); r = j.forget(target, args.dry_run); emit(args, r, f"{'Would delete' if args.dry_run else 'Deleted'} {r['tasks']} task with {r['events']} records. Copies you exported and data a provider kept are not affected."); return 0
    rows = j.runs(); now = j.current(create=False)
    emit(args, rows, '\n'.join([f"{'*' if r['id'] == now else ' '} {r['id']}  {r['label'][:30]:30}  {r['events']:4} events  {show.ago(r['updated'])}{'  closed' if r['closed'] else ''}" for r in rows]) or 'No tasks yet in this folder.'); return 0
