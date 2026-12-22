"""Terminal commands for plans, delegated builds and passing a task on."""
import json
from . import builds, checks, decision, handover, plans, show
from .evidence import PROVIDERS, Refused
from .journal import Journal


def add(sub, cmd, scope, people):
    x = cmd('plan', 'Write, review and approve a plan. Approval counts for the exact text only', False); x.add_argument('action', nargs='?', default='status', choices=['new', 'status', 'review', 'approve', 'withdraw', 'verify', 'log', 'context', 'template']); x.add_argument('path', nargs='?', default='')
    x.add_argument('--root', dest='root', default='.'); x.add_argument('--goal', default=''); x.add_argument('--title', default=''); x.add_argument('--research', choices=['local', 'web', 'deep'], default='local'); x.add_argument('--unreviewed', action='store_true', help='approve or use without an independent review. It stays marked'); x.add_argument('--yes', action='store_true'); x.add_argument('--write', default='', metavar='FILE'); x.add_argument('--about', default='', help='your own question to the reviewers, or your answer to an earlier objection'); scope(x); people(x)
    x = cmd('build', 'Let another assistant build in a private copy, then check, inspect and apply it', False); x.add_argument('action', choices=['start', 'list', 'show', 'diff', 'check', 'inspect', 'repair', 'compare', 'apply', 'undo', 'drop', 'path']); x.add_argument('ids', nargs='*', metavar='ID')
    x.add_argument('--root', dest='root', default='.'); x.add_argument('--task', default=''); x.add_argument('--plan', default=''); x.add_argument('--unreviewed', action='store_true'); x.add_argument('--files', action='append', default=[], metavar='PATH', help='paths the builder may change'); x.add_argument('--check', dest='commands', action='append', default=[], metavar='COMMAND')
    x.add_argument('--builder', default='', metavar='NAMES'); x.add_argument('--uninspected', action='store_true', help='apply without a finished inspection. It stays marked'); x.add_argument('--yes', action='store_true'); scope(x); people(x); x.set_defaults(scope='working')
    x = cmd('handoff', 'Show and offer this task to another assistant'); x.add_argument('--to', default=''); x.add_argument('--blind', action='store_true', help='preview what a blind reviewer would get'); scope(x)
    x = cmd('resume', 'Continue a task here and become its coordinator', False); x.add_argument('handle', nargs='?', default=''); x.add_argument('--root', dest='root', default='.'); x.add_argument('--as', dest='caller', default=''); x.add_argument('--force', action='store_true', help='take over even if the other side is still active'); scope(x)

    x = cmd('live', 'Follow this task in a local page, or as text'); x.add_argument('--text', action='store_true'); x.add_argument('--port', type=int, default=0); x.add_argument('--no-open', action='store_true'); x.add_argument('--once', action='store_true', help='print what happened so far and stop'); scope(x)
    x = cmd('replay', 'Play back the recorded steps. No assistant is called'); x.add_argument('--speed', type=float, default=1.0); x.add_argument('--fast', action='store_true', help='without pauses')
    x = cmd('note', 'Leave a private note for your assistant. It starts nothing', False); x.add_argument('text', nargs='?', default=''); x.add_argument('--collect', action='store_true', help='for the assistant: read new notes'); x.add_argument('--handled', default='', metavar='ID'); x.add_argument('--root', dest='root', default='.')
    x = cmd('challenge', 'Let one other assistant check a single claim', False); x.add_argument('target'); x.add_argument('--concern', default=''); x.add_argument('--with', dest='reviewers', default=''); x.add_argument('--yes', action='store_true'); x.add_argument('--root', dest='root', default='.'); scope(x)
    x = cmd('stop', 'Stop what is running. Answers that arrived are kept'); x.add_argument('--after-round', action='store_true')
    x = cmd('trace', 'Which proof each requirement has for this version', False); x.add_argument('action', nargs='?', default='show', choices=['show', 'add', 'link']); x.add_argument('id', nargs='?', default=''); x.add_argument('text', nargs='?', default=''); x.add_argument('--path', default=''); x.add_argument('--symbol', default=''); x.add_argument('--check', default=''); x.add_argument('--root', dest='root', default='.'); scope(x)


def short(b): return f"{b['id']}  {decision.name(b['builder']):7} {b['state']:13} {len(b.get('changes', []))} files  {show.ago(b['created'])}  {b['task'][:44]}"


def handle(args, store, root, helpers):
    name = args.verb; emit, seats, ids, send_job, confirm = (helpers[k] for k in ('emit', 'seats', 'ids', 'wait', 'confirm')); from .commands import host, who
    if name == 'handoff':
        caller = host() or 'claude'
        if args.to: b = handover.offer(store, root, caller, who(args.to)[0], args.scope, args.run)
        else: b = handover.brief(store, root, caller, 'blind reviewer' if args.blind else 'coordinator', args.scope, args.run)
        emit(args, b, handover.text(b)); return 0
    if name == 'resume':
        caller = who(args.caller)[0] if args.caller else host() or 'claude'; b = handover.resume(store, root, caller, args.handle or args.run, '', args.scope, args.force); emit(args, b, handover.text(b)); return 0
    if name in ('live', 'replay', 'note', 'challenge', 'stop', 'trace'): return follow(args, store, root, emit, send_job, confirm)
    if name == 'plan': return plan(args, store, root, emit, seats, ids, send_job, confirm)
    return build(args, store, root, emit, seats, ids, send_job, confirm)


def follow(args, store, root, emit, send_job, confirm):
    from . import room, trace, viewer
    from .commands import host, who
    name = args.verb; caller = host() or 'claude'
    if name == 'live':
        if args.json: emit(args, room.state(store, root, caller, args.run, 0, args.scope), None); return 0
        if args.text or args.once: return viewer.terminal(store, root, caller, args.run, args.scope, seconds=-1 if args.once else 0)
        from .demo import active
        viewer.Viewer(store, root, caller, args.port, args.scope, active(store.state)).serve(not args.no_open); return 0
    if name == 'replay': return viewer.terminal(store, root, caller, args.run, replay=True, speed=1e6 if args.fast else args.speed)
    if name == 'note':
        if args.handled: room.handled(store, root, args.handled, caller, args.run); emit(args, dict(handled=args.handled), 'Marked as handled.'); return 0
        if args.text: key = room.note(store, root, args.text, caller, args.run); emit(args, dict(id=key), f'Queued {key}. Your assistant gets it at its next step. Reviewers never see it.'); return 0
        rows = room.notes(store, root, caller, args.run, args.collect); emit(args, rows, '\n'.join(f"{r['id']}  {r['state']:9} {r['text']}" for r in rows) or 'No notes.'); return 0
    if name == 'stop':
        r = room.stop(store, root, caller, args.after_round, args.run); emit(args, r, 'Nothing was running.' if not r['stopped'] else ('Stops after this round.' if args.after_round else 'Stopped. Answers that already arrived are kept.') + (f" Already sent to {decision.join(decision.name(p) for p in r['already_sent_to'])}: {r['note']}" if r['note'] else '')); return 0
    if name == 'trace':
        if args.action in ('add', 'link'): trace.declare(store, root, caller, args.id, args.path, args.symbol, args.check, args.text, args.run); select = ''
        else: select = args.id
        t = trace.trace(store, root, caller, args.scope, args.run, select); emit(args, t, trace.text(t)); return 0
    p = room.preview(store, root, caller, args.target, args.concern, who(args.reviewers)[0] if args.reviewers else '', args.scope, args.run)
    if not args.yes:
        emit(args, p, '\n'.join([f"Nothing has been sent yet. {p['kind'].capitalize()} by {decision.name(p['reviewer'])} ({p['family']}), one call, advice only.", 'Everything that would be sent:', json.dumps(p['sent'], ensure_ascii=False, indent=1), 'Not sent: ' + ', '.join(p['excluded']), 'Next  repeat with --yes']))
        if args.json or not confirm('Send this once? [y/N]'): return 0
    q = room.confirm(store, root, caller, p['preview'], args.run); send_job(store, root, caller, q['job']); s = room.state(store, root, caller, args.run, 0, args.scope); a = next((i for i in reversed(s['items']) if i['kind'] == 'challenge.answered'), None)
    emit(args, a, f"{decision.name(a['who'])}: {a['title']}. {a['text']}\nThis is advice. It changed no decision. To act on it: peerless decide, or peerless recheck" if a else 'No answer.'); return 0


def plan(args, store, root, emit, seats, ids, send_job, confirm):
    path = args.path or 'PLAN.md'; a = args.action; caller, chosen = seats(args)
    if a == 'template':
        if path not in plans.TEMPLATES: raise Refused('templates: ' + ', '.join(plans.TEMPLATES))
        made = plans.write(root, path, args.title); emit(args, dict(written=made), f'Wrote {made}'); return 0
    if a == 'new':
        made = plans.write(root, 'plan', args.title, args.goal, {'local': 'local only', 'web': 'web', 'deep': 'deep'}[args.research], path); s = plans.status(store, root, made, caller, args.run); log = Journal(store, root, caller); log.append(log.current(label=args.run), 'plan.saved', dict(path=made, digest=s['digest'], note='started from the template'))
        found = plans.context(root, store.settings(root), (args.goal or args.title).split()) if args.goal or args.title else {}; emit(args, dict(written=made, start_here=found), '\n'.join([f'Wrote {made}. Fill it in, then: peerless plan review'] + [f"  {k}: " + ', '.join(x['path'] for x in v[:5]) for k, v in found.items() if v])); return 0
    if a == 'context':
        found = plans.context(root, store.settings(root), (args.goal or path).split()); emit(args, found, '\n'.join(f"{k}: " + (', '.join(f"{x['path']}" + (f":{x['line']}" if x.get('line') else '') for x in v) or 'nothing found') for k, v in found.items())); return 0
    if a == 'log':
        text = plans.review_log(store, root, path, caller, args.run)
        if args.write:
            target = root / args.write
            if target.exists(): raise Refused(f'{args.write} already exists')
            target.write_text(text)
        emit(args, dict(log=text), text); return 0
    s = plans.status(store, root, path, caller, args.run)
    if a == 'review':
        if s['problems']: raise Refused('the plan is not ready for a review: ' + '; '.join(s['problems']))
        raw, text = plans.read(root, path); told = f"Nothing has been sent yet\nPlan: {path}, revision {s['revision']}, {len(text.splitlines())} lines. Reviewers: {decision.join(decision.name(p) for p in chosen)}. They also get files the plan names.\nEach reviews alone and does not see the other answer."
        if not args.yes:
            emit(args, dict(plan=path, reviewers=chosen, network_calls=0), told + f'\nNext  peerless plan review {path} --yes')
            if args.json or not confirm('Send this now? [y/N]'): return 0
        named = [f for f in s['files'] if (root / f).is_file()][:8]; both = len(chosen) > 1
        q = store.start(root, caller, plans.question(path, args.about), '', 'project', '' if both else chosen[0], memory='none', mode='standard' if both else 'auto', participation='both' if both else 'single', paths=[path, *named], models=ids(args.model), efforts=ids(args.effort), label=args.run, subject=plans.subject(s, text))
        send_job(store, root, caller, q['job'])
    elif a == 'approve':
        if not args.yes and not confirm(f"Approve revision {s['revision']} of {path}, exactly as it is now? [y/N]"): raise Refused('not approved. Add --yes to confirm')
        s = plans.approve(store, root, path, caller, args.unreviewed, args.run)
    elif a == 'withdraw':
        if not s['approval']: raise Refused('there is no approval to withdraw')
        log = Journal(store, root, caller); log.append(log.current(label=args.run), 'plan.withdrawn', dict(path=path, target=s['approval']))
    elif a == 'verify':
        plans.require(store, root, path, caller, args.unreviewed, args.run); out = [checks.record(store, root, c, caller, side=args.scope, covers=[r['id'] for r in s['requirements']], label=args.run) for c in s['commands']]; emit(args, out, '\n'.join(show.check(r) for r in out)); return 0 if all(r['outcome'] == 'passed' for r in out) else 5
    s = plans.status(store, root, path, caller, args.run); w = show.width()
    lines = [f"{s['state'].upper()}  {s['title']}", f"{path}, revision {s['revision']}, {len(s['requirements'])} acceptance checks, {len(s['files'])} paths may change"] + [show.wrap('missing: ' + p, '    ', w, '  - ') for p in s['problems']]
    for r in s['reviews']:
        lines.append(show.wrap(f"{decision.name(r['reviewer'])}: {r['disposition']}" + (' (contradicts its own findings)' if r['conflict'] else '') + ('' if r['coverage'] == 'full' else ', did not receive every line') + f". {r['verdict']}", '    ', w, '  - ')); lines += [show.wrap(f"{f['severity']}, line {f['line']}: {f['issue']} Fix: {f['fix']}", '        ', w, '      ') for f in r['findings']]
    for r in s['earlier']: lines.append(f"  . {decision.name(r['reviewer'])} reviewed revision {r['revision']}, not this one")
    nxt = {'approved': f'peerless build start --plan {path} --builder codex', 'approved without review': 'peerless plan review', 'ready to approve': f'peerless plan approve {path}', 'changes requested': 'change the plan, then: peerless plan review', 'edited after approval': 'peerless plan review, the old approval does not cover this text'}.get(s['state'], 'fill in the missing parts' if s['problems'] else f'peerless plan review {path}')
    emit(args, s, '\n'.join(lines + ['', 'Next  ' + nxt])); return 0


def build(args, store, root, emit, seats, ids, send_job, confirm):
    from .commands import host, who
    log = Journal(store, root, host() or 'claude'); project = log.project; a = args.action; c = store.settings(root); builds.recover(store, root, log.caller)
    if a == 'list': rows = builds.every(store, project); emit(args, rows, '\n'.join(short(b) for b in rows) or 'No builds yet. Start one with: peerless build start --task "..." --builder codex'); return 0
    if a == 'start':
        chosen = who(args.builder) if args.builder else []; caller = host() or next((p for p in ('claude', 'codex', 'antigravity') if p not in chosen), 'claude')
        if not chosen: raise Refused('name who builds it, for example --builder codex')
        if caller in chosen: raise Refused(f'{decision.name(caller)} coordinates this task. It can change the project itself, then ask for a review')
        if len(chosen) > 2: raise Refused('at most two builders')
        plan = plans.require(store, root, args.plan, caller, args.unreviewed, args.run) if args.plan else None; task = args.task
        if plan:
            text = plans.read(root, args.plan)[1]; task = (args.task + '\n\n' if args.task else '') + f"Implement this approved plan, revision {plan['revision']}:\n\n{text}"; files, commands = plan['files'], args.commands or plan['commands']
            if args.files and any(not builds.inside(f, files) for f in args.files): raise Refused('--files may only narrow what the plan allows')
            files = args.files or files
        else: files, commands = args.files, args.commands
        if not task.strip(): raise Refused('say what to build with --task, or use --plan')
        if len(task) > 6000: raise Refused('the request is too long, keep it under 6000 characters')
        told = [f"Nothing has been sent yet. {decision.join(decision.name(p) for p in chosen)} would build in {'separate private copies' if len(chosen) > 1 else 'a private copy'} of your {'staged' if args.scope == 'staged' else 'current'} files.", f"May change: {', '.join(files) or 'any reviewable file in this folder'}", f"Checks: {', '.join(commands) or 'none named'}", 'The builder has no shell, files or network. Your project is not touched until: peerless build apply']
        if not args.yes:
            emit(args, dict(builders=chosen, files=files, checks=commands, network_calls=0), '\n'.join(told) + '\nNext  repeat with --yes')
            if args.json or not confirm('Send this now? [y/N]'): return 0
        made = builds.create(store, root, caller, task, chosen, files, args.scope, commands, plan and {k: plan[k] for k in ('path', 'digest', 'revision', 'reviewed')}, args.run)
        for m in made: dispatch(store, root, caller, project, m, args, ids, send_job)
        return overview(args, store, root, caller, project, [m['id'] for m in made], emit)
    if not args.ids and a in ('show', 'diff', 'check', 'inspect', 'repair', 'apply', 'undo', 'path'):
        rows = builds.every(store, project)
        if not rows: raise Refused('no builds yet')
        args.ids = [rows[-1]['id']]
    caller = builds.meta(store, project, args.ids[0])['caller'] if args.ids else log.caller
    if a == 'show': return overview(args, store, root, caller, project, args.ids, emit)
    m = builds.meta(store, project, args.ids[0])
    if a == 'path': emit(args, dict(path=str(builds.home(store, project, m['id']) / 'work')), str(builds.home(store, project, m['id']) / 'work')); return 0
    if a == 'diff': text = diff(store, project, m, c); emit(args, dict(diff=text), text or 'no changes'); return 0
    if a == 'check': out = builds.check(store, root, caller, m, args.commands); emit(args, out, '\n'.join(show.check(r) for r in out) or 'no check is named. Use --check "command"'); return 0 if out and all(r['outcome'] == 'passed' for r in out) else 5
    if a == 'inspect':
        if m['inspections'] >= builds.INSPECTIONS: raise Refused('both inspection rounds for this build are used. Start a new build, or decide yourself')
        if args.reviewers and who(args.reviewers)[0] in m['authors']: raise Refused(f"{decision.name(who(args.reviewers)[0])} wrote part of this build, so it cannot inspect it")
        free = builds.inspector(m, who(args.reviewers) if args.reviewers else [p for p in PROVIDERS if p != caller or p not in m['authors']], caller)
        free = [p for p in free if p != caller] or free
        if not free: raise Refused('every available assistant wrote part of this build. Nobody independent is left')
        p = free[0]; seat = caller if caller != p else next(x for x in PROVIDERS if x != p)
        if not args.yes and not confirm(f"Send this candidate to {decision.name(p)} for inspection? [y/N]"): emit(args, dict(inspector=p, network_calls=0), f"Nothing has been sent. {decision.name(p)} would inspect {m['id']}. Repeat with --yes"); return 0
        task = 'Inspect this change. Decide whether it does exactly what was asked, nothing else, and whether it is safe to use. Request: ' + builds.request(m)
        q = store.start(root, seat, task, '', 'candidate', p, memory='none', mode='auto', participation='single', models=ids(args.model), efforts=ids(args.effort), label=m['run'], authors=m['authors'], subject=builds.subject(store, project, m)); m['inspections'] += 1; builds.save(store, project, m); send_job(store, root, seat, q['job']); return overview(args, store, root, caller, project, [m['id']], emit)
    if a == 'repair':
        if m['attempts'] > builds.REPAIRS: raise Refused('both repairs are used. Fix it yourself in the copy (peerless build path), or start again')
        d = builds.standing(store, root, caller, m); fails = [r for r in builds.check(store, root, caller, m)] if m['checks'] or args.commands else []; earlier = dict(problems=[r['text'] for r in d['reasons'] if r['code'] in ('finding_open', 'check_failed', 'reviewer_asks_for_changes')], failing=[dict(command=r['name'], output=r['tail'][-1200:]) for r in fails if r['outcome'] != 'passed'], note=m.get('note', ''))
        if not earlier['problems'] and not earlier['failing'] and not args.task and m['state'] == 'produced': raise Refused('nothing to repair')
        if args.task: earlier['request'] = args.task
        if not args.yes and not confirm(f"Send the problems back to {decision.name(m['builder'])}? [y/N]"): emit(args, earlier | dict(network_calls=0), 'Nothing has been sent. Repeat with --yes'); return 0
        dispatch(store, root, caller, project, m, args, ids, send_job, earlier); return overview(args, store, root, caller, project, [m['id']], emit)
    if a == 'compare': return compare(args, store, root, caller, project, emit)
    if a == 'apply':
        if not args.yes and not confirm(f"Write {len(m.get('changes', []))} files into your project? [y/N]"): raise Refused('nothing was written. Add --yes to confirm')
        r = builds.integrate(store, root, caller, m, args.uninspected); emit(args, r, f"Wrote {len(r['written'])} files: {', '.join(r['written'])}\nMarked as {r['label']}. Nothing was staged or committed.\nNext  git add, then peerless status. To go back: {r['undo']}"); return 0
    if a == 'undo': r = builds.rollback(store, root, caller, m); emit(args, r, f"Restored {len(r['restored'])} files." + (f" Kept, because they were edited later: {', '.join(r['kept_because_edited_later'])}" if r['kept_because_edited_later'] else '')); return 0
    if a == 'drop':
        import shutil
        for i in args.ids: builds.meta(store, project, i); shutil.rmtree(builds.home(store, project, i), ignore_errors=True)
        emit(args, dict(deleted=args.ids), f"Deleted {len(args.ids)} private copies."); return 0


def dispatch(store, root, caller, project, m, args, ids, send_job, earlier=None):
    sub = builds.subject(store, project, m) | (dict(earlier=earlier) if earlier else {})
    q = store.start(root, caller, 'Build one change in a private copy' + (f" (repair {m['attempts']})" if earlier else '') + f" {m['id']}", '', 'build', m['builder'], mode='auto', participation='single', models=ids(args.model), efforts=ids(args.effort), label=m['run'], subject=sub, memory='none'); send_job(store, root, caller, q['job'])


def diff(store, project, m, c):
    import difflib
    p = builds.pair(None, c, builds.subject(store, project, m)); out = []
    for x in p.changes:
        a, b = (p.own.get((d.get(q) or ('', ''))[1], b'').decode(errors='replace').splitlines(keepends=True) for d, q in ((p.base, x.get('was', x['path'])), (p.now, x['path']))); out += difflib.unified_diff(a, b, 'a/' + x.get('was', x['path']), 'b/' + x['path'])
    return ''.join(l if l.endswith('\n') else l + '\n' for l in out)


def overview(args, store, root, caller, project, wanted, emit):
    data, text = [], []
    for i in wanted:
        m = builds.meta(store, project, i); d = builds.standing(store, root, caller, m); m = builds.meta(store, project, i); ready = d['decision'] == 'verified'; data.append(m | dict(standing=d))
        head = f"{m['id']}  built by {decision.join(decision.name(p) if p != 'host' else 'you' for p in m['authors'])}  {m['state']}" + (f", {d['headline'].lower()}" if m.get('changes') else '')
        text += [head] + [f"  {x['change']:9} {x['path']}" for x in m.get('changes', [])] + ([f"  {m['summary']}"] if m.get('summary') else []) + [f"  refused: {x['path']}, {x['why']}" for x in m.get('unexpected', [])] + [f"  differs from the request: {x}" for x in m.get('deviations', [])] + ([f"  note: {m['note']}"] if m.get('note') else []) + [show.wrap(r['text'], '    ', None, '  - ') for r in d['reasons'] if not r.get('informational')]
        text.append('  Next  ' + (f"peerless build apply {i}" if ready else f"peerless build repair {i}" if d['decision'] == 'changes_requested' or m['state'] in ('failed', 'no result', 'blocked') else f"peerless build check {i}, then: peerless build inspect {i}"))
    emit(args, data if len(data) > 1 else data[0], '\n'.join(text)); return 0


def compare(args, store, root, caller, project, emit):
    """Same checks on every alternative, from the same baseline. No vote and no winner by popularity."""
    wanted = args.ids or [m['id'] for m in builds.every(store, project) if m.get('twins') and m['twins'] == builds.every(store, project)[-1].get('twins')]; ms = [builds.meta(store, project, i) for i in wanted]
    if len(ms) < 2: raise Refused('name at least two builds')
    if len({m['baseline'] for m in ms}) > 1: raise Refused('these builds started from different files, so they cannot be compared fairly')
    commands = args.commands or list(dict.fromkeys(c for m in ms for c in m['checks'])); rows = []
    for m in ms:
        out = builds.check(store, root, caller, m, commands) if commands else []; rows.append(dict(build=m['id'], builder=m['builder'], files=[x['path'] for x in builds.meta(store, project, m['id']).get('changes', [])], checks=[dict(name=r['name'], command=r['command'], outcome=r['outcome'], tail=r['tail'][-400:]) for r in out]))
    shared = sorted(set.intersection(*[set(r['files']) for r in rows])); split = [n for n in commands if len({next(c['outcome'] for c in r['checks'] if c['command'] == n) for r in rows}) > 1]
    data = dict(alternatives=rows, same_files=shared, checks_that_tell_them_apart=split, baseline=ms[0]['baseline'])
    emit(args, data, '\n'.join([f"{r['build']}  {decision.name(r['builder']):7} " + (', '.join(f"{c['name']}: {c['outcome']}" for c in r['checks']) or 'no checks') + f"  {len(r['files'])} files" for r in rows] + ([f"Both change: {', '.join(shared)}. Apply one, or combine them yourself."] if shared else []) + [f"These checks tell them apart: {', '.join(next(c['name'] for c in rows[0]['checks'] if c['command'] == n) for n in split)}" if split else 'The checks do not tell them apart. Add a check for the case you care about.'])); return 0
