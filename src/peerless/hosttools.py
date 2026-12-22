"""What the assistants can call. The same functions as the terminal, with compact answers and previews before anything leaves."""
from . import builds, checks, decision, experiments, handover, options, plans, receipt, room, show, trace, track
from .evidence import PROVIDERS, Refused, root_of
from .journal import Journal


def compact(d):
    """Enough to act on, small enough for a chat."""
    return dict(decision=d['decision'], headline=d['headline'], scope=d['scope'], version=d['version'], reasons=[r['text'] for r in d['reasons']][:12], reviewers=[{k: r.get(k) for k in ('reviewer', 'state', 'version', 'disposition', 'failed') if r.get(k)} for r in d['reviewers']], checks=[dict(name=c['name'], state=c['state']) for c in d['checks']],
                findings=[dict(id=f['id'], severity=f['severity'], at=f"{f['path']}:{f['line']}", issue=f['issue'], state=f['state'], reproduces=f['reproduces'], test=f['test'], confirmed={'test': 'its check fails', 'two': 'reported separately by two companies', 'done': 'closed'}.get(f['proof'], 'not yet')) for i, f in enumerate(sorted((f for f in d['findings'] if f['state'] != 'set aside by you'), key=lambda f: {'test': 0, 'two': 1}.get(f['proof'], 2))) if i < 12 or f['severity'] in ('critical', 'high')], changed_files=[x['path'] for x in d['changes']][:40], changed_since_review=d['changed'][:20], **({'staged_and_working_differ': [x['path'] for x in d['working_differs']][:10]} if d.get('working_differs') else {}), **({'simulated': True} if d.get('simulated') else {}), next=show.next_step(d), calls=0)


def change_status(store, root, caller, scope='staged', detail=False):
    if scope not in ('staged', 'working'): raise Refused('scope is staged or working')
    d = track.standing(store, root_of(root), caller, scope); return d if detail else compact(d)


def mine(store, root, caller, connection):
    """Sending and writing need the coordinator seat. A free or expired one is taken quietly, an active one is respected."""
    log = Journal(store, root, caller); run = log.current(); log.take(run, f'{caller}:{connection}'); return log, run


def task(store, root, caller, action, id='', text='', to='', scope='staged', connection='host0'):
    root = root_of(root)
    if action == 'check':
        known = checks.saved(store, root, caller)
        if not known: raise Refused('the user has not saved a check for this folder. They can do it once with: peerless test "command" --save NAME')
        if id and id not in known: raise Refused(f"unknown check. Saved: {', '.join(known)}")
        out = [checks.record(store, root, known[n]['command'], caller, n, scope, extra=known[n]['extra'], required=known[n]['required']) for n in ([id] if id else known)]; return dict(results=[{k: r[k] for k in ('name', 'outcome', 'seconds', 'why', 'isolation', 'mixed')} | dict(tail='' if r['outcome'] == 'passed' else r['tail'][-1200:] if not r['secrets'] else 'Not shown here, because files made for credentials are staged. The user can run it in Terminal.') for r in out], status=change_status(store, root, caller, scope))
    if action == 'notes': return dict(private_notes=room.notes(store, root, caller, collect=True), rule='For you only. Do not pass them to a reviewer. Mark one as done with action=note_done.')
    if action == 'note_done': room.handled(store, root, id, caller); return dict(handled=id)
    if action == 'say': room.say(store, root, text, caller); return dict(posted=True)
    if action == 'handoff': return handover.offer(store, root, caller, to, scope)
    if action == 'resume': return handover.resume(store, root, caller, id, connection, scope)
    if action == 'stop': return room.stop(store, root, caller, text == 'after this round')
    if action == 'challenge': mine(store, root, caller, connection); p = room.preview(store, root, caller, id, text, to, scope); return p | dict(next='Show this to the user. If they agree: task(action="confirm", id=preview)')
    if action == 'confirm': mine(store, root, caller, connection); q = room.confirm(store, root, caller, id); return q | dict(next='review_status, then change_status')
    if action == 'trace':
        if text: trace.declare(store, root, caller, id, to, '', '', text)
        return trace.trace(store, root, caller, scope, select='' if text else id)
    if action == 'options': return options.options(store, root, caller, [to] if to else [p for p in PROVIDERS if p != caller], scope)
    if action == 'receipt': return receipt.export(store, root, caller, scope)
    raise Refused('actions: check, notes, note_done, say, handoff, resume, stop, challenge, confirm, trace, options, receipt')


def brief(m, d=None):
    return {k: m.get(k) for k in ('id', 'builder', 'authors', 'state', 'summary', 'deviations', 'unexpected', 'note', 'boundaries') if m.get(k)} | dict(files=[f"{x['change']} {x['path']}" for x in m.get('changes', [])], **(dict(decision=d['decision'], reasons=[r['text'] for r in d['reasons']][:8]) if d else {}))


def delegate(store, root, caller, action, id='', text='', to='', files=(), confirmed=False, connection='host0'):
    root = root_of(root); log = Journal(store, root, caller); project = log.project; builds.recover(store, root, caller); ask = lambda what, **kw: dict(needs_confirmation=True, nothing_sent_or_written=True, would=what, next='Ask the user. If they agree, repeat with confirmed=true') | kw
    if action == 'plan_status': return plans.status(store, root, id or 'PLAN.md', caller)
    if action == 'plan_review':
        s = plans.status(store, root, id or 'PLAN.md', caller); who = [to] if to else [p for p in PROVIDERS if p != caller]
        if s['problems']: raise Refused('the plan is not ready: ' + '; '.join(s['problems']))
        if not confirmed: return ask(f"send {s['path']} revision {s['revision']} to {decision.join(decision.name(p) for p in who)}")
        raw, body = plans.read(root, s['path']); q = store.start(root, caller, plans.question(s['path'], text), '', 'project', who[0] if len(who) == 1 else '', memory='none', mode='standard' if len(who) > 1 else 'auto', participation='both' if len(who) > 1 else 'single', paths=[s['path'], *[f for f in s['files'] if (root / f).is_file()][:8]], subject=plans.subject(s, body)); return q | dict(next='review_status, then delegate(action="plan_status"). Only the user approves a plan: peerless plan approve')
    if action == 'build':
        if to not in PROVIDERS or to == caller: raise Refused('name another assistant as builder in "to"')
        plan = plans.require(store, root, id, caller) if id else None; request = (f"Implement this approved plan, revision {plan['revision']}:\n\n{plans.read(root, id)[1]}" if plan else '') + ('\n\n' + text if plan and text else text); allowed = list(files) or (plan or {}).get('files', [])
        if not confirmed: return ask(f'send the request and excerpts of your current files to {decision.name(to)}, which returns edits for a private copy', may_change=allowed or 'any reviewable file in this folder')
        m = builds.create(store, root, caller, request, [to], allowed, 'working', (plan or {}).get('commands', []), plan and {k: plan[k] for k in ('path', 'digest', 'revision', 'reviewed')})[0]; q = store.start(root, caller, f"Build one change in a private copy {m['id']}", '', 'build', to, mode='auto', participation='single', label=m['run'], subject=builds.subject(store, project, m), memory='none'); return dict(build=m['id'], job=q['job'], next='review_status, then delegate(action="build_status", id=build)')
    if action == 'compare':
        pair = id.replace(',', ' ').split(); return experiments.compare(store, root, caller, pair, [text] if text and text in checks.saved(store, root, caller) else [])
    m = builds.meta(store, project, id) if id else next(iter(reversed(builds.every(store, project))), None)
    if not m: raise Refused('no builds yet')
    if action == 'build_status': return brief(m, builds.standing(store, root, caller, m))
    if action == 'build_check':
        known = checks.saved(store, root, caller); names = [c for c in m['checks'] if c in known] or list(known)
        if not names: raise Refused('only commands the user saved can run from here: peerless test "command" --save NAME')
        out = builds.check(store, root, caller, m, names); return dict(results=[dict(name=r['name'], outcome=r['outcome'], tail=r['tail'][-800:]) for r in out]) | brief(m, builds.standing(store, root, caller, m))
    if action == 'inspect':
        free = [p for p in builds.inspector(m, PROVIDERS, caller) if p != caller]; p = to or (free[0] if free else '')
        if not p or p in m['authors'] or p == caller: raise Refused('the inspector must be another assistant that did not write any part of this build')
        if m['inspections'] >= builds.INSPECTIONS: raise Refused('both inspection rounds for this build are used')
        if not confirmed: return ask(f"send {m['id']} to {decision.name(p)} for inspection")
        q = store.start(root, caller, 'Inspect this change. Decide whether it does exactly what was asked, nothing else, and whether it is safe to use. Request: ' + builds.request(m), '', 'candidate', p, memory='none', mode='auto', participation='single', label=m['run'], authors=m['authors'], subject=builds.subject(store, project, m)); m['inspections'] += 1; builds.save(store, project, m); return q | dict(next='review_status, then build_status')
    if action == 'repair':
        if m['attempts'] > builds.REPAIRS: raise Refused('both repairs are used')
        d = builds.standing(store, root, caller, m); problems = [r['text'] for r in d['reasons'] if r['code'] in ('finding_open', 'check_failed', 'reviewer_asks_for_changes')] + ([text] if text else [])
        if not problems: raise Refused('nothing to repair')
        if not confirmed: return ask(f"send {len(problems)} problems back to {decision.name(m['builder'])}", problems=problems)
        return store.start(root, caller, f"Build one change in a private copy (repair {m['attempts']}) {m['id']}", '', 'build', m['builder'], mode='auto', participation='single', label=m['run'], subject=builds.subject(store, project, m) | dict(earlier=dict(problems=problems)), memory='none') | dict(next='review_status, then build_status')
    if action == 'apply':
        d = builds.standing(store, root, caller, m)
        if not confirmed: return ask(f"write {len(m.get('changes', []))} files into the project", files=[x['path'] for x in m.get('changes', [])], decision=d['decision'], reasons=[r['text'] for r in d['reasons']][:6])
        return builds.integrate(store, root, caller, m)
    if action == 'undo':
        if not confirmed: return ask(f"restore the files that {m['id']} changed")
        return builds.rollback(store, root, caller, m)
    raise Refused('actions: plan_status, plan_review, build, build_status, build_check, inspect, repair, compare, apply, undo')
