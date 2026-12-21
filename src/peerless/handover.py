"""Pass a task to another assistant without passing the chat. The next one gets facts, open issues and limits."""
import time
from . import decision, room, track
from .evidence import PROVIDERS, Refused, preferences, root_of
from .journal import Journal, holder


def brief(store, root, caller, role='coordinator', side='staged', label=''):
    """Exactly what the next assistant receives. A blind reviewer gets the question and the version, no conclusions."""
    root = root_of(root); log = Journal(store, root, caller); run = log.current(create=False, label=label)
    if not run: raise Refused('there is no task in this folder yet')
    row = log.row(run); events = log.events(run); d = track.standing(store, root, caller, side, run); asked = [room.question(e['data']['task']) or 'Is this change correct and complete?' for e in events if e['kind'] == 'review.requested' and e['data'].get('task') and e['data'].get('scope') == side]
    plan = next((e['data'] for e in reversed(events) if e['kind'] == 'plan.approved'), None); calls = [e for e in events if e['kind'] == 'call.started']
    out = dict(schema=1, task=run, label=row['label'], role=role, scope=side, version=d['version'], identity=d['identity'], question=asked[-1] if asked else '', changed=[x['path'] for x in d['changes']], requirements=(plan or {}).get('requirements', []))
    if role == 'blind reviewer': return out | dict(note='No earlier answers, names or decisions are included.')
    unsure = [dict(reviewer=e['data']['reviewer'], review=e['data']['review']) for e in events if e['kind'] == 'review.failed' and e['data'].get('accepted') is None and not e['data'].get('certain', True)]
    return out | dict(decision=d['decision'], reasons=[r['text'] for r in d['reasons']], findings=[{k: f.get(k) for k in ('id', 'path', 'line', 'severity', 'issue', 'state', 'reproduces', 'decided')} for f in d['findings']], reviewers=[{k: r.get(k) for k in ('reviewer', 'state', 'version', 'disposition', 'failed')} for r in d['reviewers']], checks=d['checks'],
                      builds=[e['data'] for e in events if e['kind'] == 'build.produced'][-6:], plan=plan and {k: plan[k] for k in ('path', 'digest', 'revision', 'reviewed')}, calls_used=len(calls), waiting=[r['reviewer'] for r in d['reviewers'] if r['state'] == 'waiting'],
                      uncertain=unsure, owner=holder(row['owner'] or '') or None, owner_until=row['lease'] if row['owner'] else None, not_included=['private notes', 'prompts and full answers', 'provider sessions and sign-ins', 'anything outside this folder'])


def offer(store, root, caller, to, side='staged', label='', anchor=None):
    if to not in PROVIDERS: raise Refused('unknown assistant')
    if not preferences()['keep_history']: raise Refused('history is off, so nothing survives this command that another assistant could continue. Turn it on with: peerless setup --history on')
    log = Journal(store, root, caller); b = brief(store, root, caller, side=side, label=label); log.append(b['task'], 'handoff.offered', dict(by=caller, to=to, identity=b['identity'], decision=b['decision'], **(dict(anchor=anchor) if anchor else {})))
    with store.db() as db: db.execute("UPDATE runs SET owner='',lease=0 WHERE id=? AND owner LIKE ?", (b['task'], caller + ':%'))          # whoever offers a task lets go of it
    return b | dict(handle=b['task'], next=f"Open this folder in {decision.name(to)} and say: continue the Peerless task. Or run: peerless resume {b['task']}")


def resume(store, root, caller, handle='', connection='', side='staged', force=False):
    """Continue here. Files and permissions are read again, and only one assistant coordinates at a time."""
    root = root_of(root); log = Journal(store, root, caller); run = log.current(create=False, label=handle)
    if handle and not run: raise Refused('this handle belongs to another folder, or the task was deleted')
    if not run: raise Refused('there is no task in this folder yet')
    who = f"{caller}:{connection or ('person' if store.person else 'terminal')}"; epoch = log.take(run, who, force); store.person and store.seats.add((run, who)); b = brief(store, root, caller, side=side, label=run); given = next((e['data'] for e in reversed(log.events(run)) if e['kind'] == 'handoff.offered'), {}); seen = given.get('identity')
    return b | dict(owner=caller, epoch=epoch, anchor=given.get('anchor') or {}, writer=who, changed_since_handoff=bool(seen and seen != b['identity']), warning='A call to ' + ', '.join(sorted({decision.name(x['reviewer']) for x in b['uncertain']})) + ' may have been accepted before it stopped. It is not repeated automatically.' if b['uncertain'] else '')


def text(b):
    from . import show
    w = show.width(); out = [f"Task {b['label']} ({b['task']}), version {b['version']}", show.wrap('Question: ' + (b['question'] or 'none yet'), w=w)]
    if b.get('decision'): out.append(f"State: {b['decision'].replace('_', ' ')}"); out += [show.wrap(r, '    ', w, '  - ') for r in b['reasons'][:8]]
    for f in b.get('findings', []): out.append(show.wrap(f"{f['id']} {f['severity']} {f['path']}:{f['line']} {f['issue']} [{f['state']}]", '    ', w, '  '))
    if b.get('owner'): out.append(f"Coordinated by {decision.name(b['owner'])}" + (f" until {time.strftime('%H:%M:%S', time.localtime(b['owner_until']))}" if b.get('owner_until') else ''))
    if b.get('warning'): out.append(show.wrap(b['warning'], w=w))
    if b.get('not_included'): out.append(show.wrap('Not included: ' + ', '.join(b['not_included']), w=w))
    return '\n'.join(out + ([f"Next  {b['next']}"] if b.get('next') else []))
