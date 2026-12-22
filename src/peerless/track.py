"""Connects reviews to the task journal and answers "where does this change stand?" without any model call."""
import re, time
from . import checks, decision, progress, staged
from .evidence import Refused, digest, pack, removed_lines, repository, root_of
from .journal import LEASE, Journal, finding_id, match_finding

SIDE = {'staged': 'staged', 'changes': 'working'}


def side_of(j): return (j.get('subject') or {}).get('name') if j['scope'] == 'candidate' else SIDE.get(j['scope'])


FAMILY = dict(codex='OpenAI', claude='Anthropic', antigravity='Google')
WITHHELD = ('[redacted]', '[withheld]')


def look(root, c, side='staged'):
    """(version on disk right now, in the shape the decision needs, and the scope itself). Local only."""
    try: s = staged.Scope(root, c, side=side)
    except Refused as e: return dict(state='unavailable', scope=side, reason=str(e), files={}, omitted=[]), None
    return seen(s), s


def observe(root, c, side='staged'): return look(root, c, side)[0]


def seen(s):
    return dict(state='ok' if s.changes else 'empty', scope=s.side, identity=s.identity, observed=s.at, omitted=s.omitted, changes=s.changes,
                files={x['path']: [(s.base.get(x.get('was', x['path'])) or [0, None])[1], (s.now.get(x['path']) or [0, None])[1]] for x in s.changes})


def version(root, c, scope, side, subject=None):
    if scope != 'candidate': return observe(root, c, side)
    from .builds import pair
    return seen(pair(root, c, subject))


def plan_opened(store, root, caller, j, label):
    log = Journal(store, root, caller, j['binding']['project']); run = log.current(label=label)
    log.append(run, 'review.requested', dict(review=j['job'], reviewers=j['seats'], identity=j['subject']['digest'], scope='plan', blind=True, task=j['task'][:300]), id='req-' + j['job']); return run


def plan_finished(log, run, j, phase):
    """Plan reviews are bound to the exact bytes of the plan."""
    latest = {}; sub = j['subject']; m = j.get('manifest') or {}
    for r in j['rounds']: latest.update({p: v for p, v in r.items() if v})
    file = (m.get('files') or {}).get(sub['path'], {}); exact = file.get('sha256') == sub['digest']
    for p in j['seats']:
        r = latest.get(p); calls = [a for a in j['calls'] if a['provider'] == p]
        if r and exact and phase != 'stale':
            strong = [f for f in r['findings'] if f['severity'] in decision.BLOCKING and f['kind'] != 'preference']; said = r.get('disposition', 'no_opinion'); got = expand(j.get('packets', {}).get(p, {}).get('files', {}).get(sub['path'], [])); gone = expand(j.get('packets', {}).get(p, {}).get('withheld', {}).get(sub['path'], []))
            missing = sorted(set(range(1, sub['lines'] + 1)) - got); conflict = said == 'approve' and bool(strong) or said == 'changes' and not r['findings'] or said == 'blocked' and not (r['uncertainty'] or r['requests'])
            log.append(run, 'plan.reviewed', dict(review=j['job'], reviewer=p, family=FAMILY.get(p, 'fixed rules' if p == 'local' else 'adapter'), path=sub['path'], digest=sub['digest'], revision=sub['revision'], disposition='changes' if strong else 'invalid' if conflict else said, conflict=conflict, coverage='partial' if missing or gone else 'full', missing=len(missing),
                findings=[{k: f[k] for k in ('path', 'line', 'severity', 'issue', 'evidence', 'fix')} for f in r['findings']], verdict=r['verdict'][:400], limits=r['uncertainty'][:300]), id=f"plan-{j['job']}-{p}")
        else: cause = (calls[-1].get('status') if calls else j.get('reason')) or unasked(j, p); log.append(run, 'review.failed', dict(review=j['job'], reviewer=p, scope='plan', identity=sub['digest'], cause='the plan changed during the review' if r else cause, certain=True, next=recovery(cause)), id=f"fail-{j['job']}-{p}")
    log.append(run, 'review.finished', dict(review=j['job'], state=phase), id='end-' + j['job'])


def opened(store, root, caller, j, label=''):
    """A review was requested. Remember for which version, before anything is sent."""
    side = side_of(j); kind = (j.get('subject') or {}).get('kind')
    if kind == 'challenge' or j['scope'] == 'build': return Journal(store, root, caller, j['binding']['project']).current(label=label)
    if not side and kind == 'plan': return plan_opened(store, root, caller, j, label)
    if not side or j['scope'] != 'candidate' and not repository(root): return
    c = store.settings(root); now = version(root, c, j['scope'], side, j.get('subject'))
    if now['state'] != 'ok': return
    log = Journal(store, root, caller, j['binding']['project']); run = log.current(label=label)
    log.append(run, 'scope.seen', dict(identity=now['identity'], scope=side, files=now['files'], omitted=now['omitted']), id=f"seen-{side}-{now['identity']}")
    log.append(run, 'review.requested', dict(review=j['job'], reviewers=j['seats'], identity=now['identity'], scope=side, focus=j.get('focus') or [], blind=not j.get('open_issues'), task=j['task'][:300], solo=bool(j.get('solo'))), id='req-' + j['job'])
    return run


def open_issues(store, root, caller, project, scope, only=(), run='', subject=None):
    """Issues from earlier versions that nobody independent has closed on this one. Authors are not named."""
    side = side_of(dict(scope=scope, subject=subject))
    if not side or scope != 'candidate' and not repository(root): return []
    log = Journal(store, root, caller, project); run = log.current(create=False, label=run)
    if not run: return []
    d = decision.decide(log.events(run), version(root, store.settings(root), scope, side, subject))
    return [dict(id=k['id'], path=k['path'], line=k['line'], severity=k['severity'], issue=k['issue'], test=k['test']) for k in d['findings']
            if (k['id'] in only if only else k['blocking'] and k['state'] in ('open', 'needs a recheck', 'recheck by its own author only'))][:12]


def delivered(j, provider, payload):
    """Keep which lines a reviewer was sent, as ranges, and how many were withheld. Not the lines themselves."""
    ev = payload.get('evidence') or {}; row = j.setdefault('packets', {}).setdefault(provider, dict(files={}, withheld={}, removed={}, packets=[]))
    if ev.get('also_changed'): row['notes'] = sorted(set(row.get('notes') or []) | {x['path'] for x in ev['also_changed']})
    for b in ev.get('excerpts') or ev.get('sources') or []:
        got, gone = set(), set(); cut = removed_lines(b.get('changes') or '')
        if cut: row.setdefault('removed', {}).setdefault(b['path'], {})[digest(b['changes'])[:16]] = [len(cut), sum(any(w in l for w in WITHHELD) for l in cut)]          # by piece, because a later round sends the same one again
        for n, l in enumerate(b.get('lines', [])):
            if 'first' in b: no, text = b['first'] + n, l
            else:
                head, _, text = l.partition(' ')
                if not head.isdigit(): continue
                no = int(head)
            (gone if any(w in text for w in WITHHELD) else got).add(no)
        row['files'][b['path']] = spans(expand(row['files'].get(b['path'], [])) | got)
        if gone: row['withheld'][b['path']] = spans(expand(row['withheld'].get(b['path'], [])) | gone)
    row['packets'] = (row['packets'] + [digest(pack(ev))])[-8:]


def expand(r): return {n for a, b in r for n in range(a, b + 1)}
def spans(s):
    out = []
    for n in sorted(s):
        if out and out[-1][1] + 1 == n: out[-1][1] = n
        else: out.append([n, n])
    return out


def seat(store, root, caller, project, label=''):
    """Only the coordinator of a task may send something for it. Nobody is thrown out while still active."""
    log = Journal(store, root, caller, project); run = log.current(create=False, label=label)
    who = f"{caller}:{'person' if store.person else (store.connection or 'terminal').split(':')[-1]}"
    if run: log.take(run, who)
    if run and store.person: store.seats.add((run, who))


def call(store, root, caller, j, provider, number, role, attempt, status='', seconds=None):
    """Progress for people who watch. Says when something left the machine and how it ended."""
    if not j.get('run'): return
    log = Journal(store, root, caller, j['binding']['project']); key = f"{j['job']}-{provider}-{number}-{role}-{attempt}-{len(j['calls'])}"
    data = dict(review=j['job'], reviewer=provider, round=number, role=role, left=j['budget'] - len(j['calls']))
    with store.db() as db: db.execute('UPDATE runs SET lease=? WHERE id=? AND owner LIKE ?', (time.time() + LEASE, j['run'], caller + ':%'))
    try: log.append(j['run'], 'call.finished' if status else 'call.started', data | (dict(status=status, seconds=seconds) if status else {}), id=('end-' if status else 'go-') + key)
    except Refused: pass                                  # the task was deleted meanwhile: the review goes on, nothing is recorded


def coverage(need, packet, scope, removed=None, texts=None):
    """What of the change a reviewer did not receive. Receiving is not understanding, but not receiving is certain."""
    if not scope: return []
    if packet is None: return ['nothing was delivered']
    missing = []; unread, marked = getattr(scope, 'unread', {}), getattr(scope, 'marked', {}); removed = getattr(scope, 'removed', {}) | (removed or {})
    for x in scope.changes:
        path = x['path']
        if path in unread: missing.append(f'{path}: not sent, {unread[path]}'); continue
        if removed.get(path):
            sent = (packet.get('removed') or {}).get(path, {}).values(); short = removed[path] - sum(n for n, _ in sent); hidden = sum(n for _, n in sent) - getattr(scope, 'marked_removed', {}).get(path, 0)
            if short > 0: missing.append(f'{path}: {short} removed lines not sent')
            if hidden > 0: missing.append(f'{path}: {hidden} removed lines withheld by privacy rules')
        if path in getattr(scope, 'notes', {}) and path not in (packet.get('notes') or []): missing.append(f'{path}: a change of permissions or line endings was not sent')
        if x['change'] == 'deleted': continue
        if path not in need: missing.append(f'{path}: not sent'); continue
        want = expand(need[path]); got = expand(packet['files'].get(path, [])); gone = expand(packet['withheld'].get(path, []))
        own = {n for n, l in marked.get(path, {}).items() if n in gone and (texts or {}).get(path, [])[n - 1:n] == [l]}; gone -= own; got |= own          # the file itself says so, nothing was hidden
        if want & gone: missing.append(f'{path}: {len(want & gone)} changed lines withheld by privacy rules')
        rest = want - got - gone
        if rest: missing.append(f"{path}: changed lines {', '.join(f'{a}-{b}' if a != b else str(a) for a, b in spans(rest)[:3])} not sent")
    return missing


def finished(store, root, caller, j, phase, scope=None, need=None, texts=None):
    """Record every requested reviewer: an answer for an exact version, or why there is none."""
    side = side_of(j); log = Journal(store, root, caller, j['binding']['project']); run = j.get('run')
    if run and (j.get('subject') or {}).get('kind') == 'challenge':
        from .room import answered
        return answered(log, run, j, phase)
    if run and not side and (j.get('subject') or {}).get('kind') == 'plan': return plan_finished(log, run, j, phase)
    if not run or not side: return
    identity = scope.identity if scope else (j.get('manifest') or {}).get('staged', {}).get('identity'); latest = {}
    for r in j['rounds']: latest.update({p: v for p, v in r.items() if v})
    known = decision.decide(log.events(run), dict(state='ok', identity=identity, scope=side, files={}, omitted=[]))['findings'] if identity else []
    renamed = {x['was']: x['path'] for x in (scope.changes if scope else []) if 'was' in x}; now = scope.now if scope else {}
    def line(path, n):
        rows = (texts or {}).get(path, []); return re.sub(r'\s+', ' ', rows[n - 1]).strip() if 1 <= n <= len(rows) else ''
    if scope: log.append(run, 'scope.seen', dict(identity=identity, scope=side, files=seen(scope)['files'], omitted=scope.omitted), id=f'seen-{side}-{identity}')
    fresh = []
    for p in j['seats']:
        r = latest.get(p); calls = [a for a in j['calls'] if a['provider'] == p and a.get('role', 'peer') in ('peer', 'self')]
        if r and identity:
            findings = []; told = {x['id'] for x in j.get('open_issues') or []}; own = {(x['path'], x['line']) for x in ((j['rounds'][0] if j['rounds'] else {}).get(p) or {}).get('findings', [])}
            used = set()
            for f in sorted(r['findings'], key=lambda f: not any(k['path'] == f['path'] and k['issue'] == f['issue'] for k in known)):          # an unchanged issue keeps its number first
                anchor = digest(line(f['path'], f['line']))[:16] if line(f['path'], f['line']) else ''
                item = dict(path=f['path'], line=f['line'], severity=f['severity'] if f['kind'] != 'preference' else 'low', issue=f['issue'], test=f['test'], anchor=anchor, content=(now.get(f['path']) or [0, None])[1], kind=f['kind'])
                same, unclear = match_finding(item, [k for k in known if k['id'] not in used], renamed, fresh); item['id'] = same or finding_id(f['path'], anchor, f['issue'])
                if item['id'] in used: item['id'] = finding_id(f['path'], f"{anchor}:{f['line']}", f['issue'])          # the same words about another line are another finding
                used.add(item['id']); item['alone'] = not j.get('parent') and (f['path'], f['line']) in own and item['id'] not in told
                if unclear: item['unclear'] = unclear
                findings.append(item); known.append(item); fresh.append(item)
            missing = coverage(need or {}, j.get('packets', {}).get(p), scope, (j.get('manifest') or {}).get('removed'), texts)
            strong = any(f['severity'] in decision.BLOCKING for f in findings); said = r.get('disposition', 'no_opinion')
            closures = [dict(id=c['id'], status=c['status'], evidence=c['evidence'][:300], content=(now.get(next((k['path'] for k in known if k['id'] == c['id']), '')) or [0, None])[1]) for c in r.get('closures', []) if any(k['id'] == c['id'] for k in known)]
            persists = any(c['status'] == 'persists' for c in closures)
            conflict = said == 'approve' and (strong or persists) or said == 'changes' and not findings and not persists
            log.append(run, 'review.answered', dict(review=j['job'], reviewer=p, family=FAMILY.get(p, 'fixed rules' if p == 'local' else 'adapter'), model=next((a['actual_model'] if a.get('actual_model') not in (None, 'unverified') else a.get('requested_model') for a in reversed(calls)), None), model_confirmed=any(a.get('actual_model') not in (None, 'unverified') for a in calls), simulated=any(a.get('simulated') for a in calls),
                identity=identity, scope=side, coverage='partial' if missing else 'full', missing=missing, left_out=[x for k in ('left_out', 'unused') for x in ((j.get('manifest') or {}).get('selection') or {}).get(k) or []][:12], packet=j.get('packets', {}).get(p, {}).get('packets', [])[-1:], focus=j.get('focus') or [], authors=j.get('authors', []),
                solo=bool(j.get('solo')), disposition='changes' if conflict and (strong or persists) else 'blocked' if conflict else said, conflict=conflict, verdict=r['verdict'][:400], findings=findings, closures=closures), id=f"ans-{j['job']}-{p}")
        else:
            last = calls[-1] if calls else {}; cause = last.get('status') or j.get('reason') or unasked(j, p); unsure = bool(re.search('uncertain|timeout|aborted', cause))
            log.append(run, 'review.failed', dict(review=j['job'], reviewer=p, scope=side, identity=identity, cause=cause if cause != 'ok' else 'answer could not be used', certain=not unsure, accepted=None if unsure else bool(last) and cause == 'ok', next=recovery(cause)), id=f"fail-{j['job']}-{p}")
    # Last, so that answers which arrived before the stop still count.
    if phase == 'cancelled': log.append(run, 'review.cancelled', dict(review=j['job']), id='cancel-' + j['job'])
    log.append(run, 'review.finished', dict(review=j['job'], state=phase), id='end-' + j['job'])


def settle(store, log, run):
    """Close reviews whose worker is gone, so nobody waits for an answer that cannot come."""
    events = log.events(run); ended = {e['data'].get('review') for e in events if e['kind'] == 'review.finished'}
    for e in events:
        d = e['data']
        if e['kind'] != 'review.requested' or d['review'] in ended: continue
        with store.db() as db: r = db.execute('SELECT phase,lease FROM jobs WHERE id=?', (d['review'],)).fetchone()
        if r and r['lease'] > time.time(): continue
        done = {x['data']['reviewer'] for x in events if x['kind'] in ('review.answered', 'review.failed') and x['data'].get('review') == d['review']}
        for p in d['reviewers']:
            if p in done: continue
            sent = [x for x in events if x['kind'] == 'call.started' and x['data'].get('review') == d['review'] and x['data']['reviewer'] == p]
            log.append(run, 'review.failed', dict(review=d['review'], reviewer=p, scope=d['scope'], identity=d['identity'], cause='stopped before an answer arrived' + (', uncertain completion' if sent else ''), certain=not sent, accepted=None if sent else False,
                next=recovery('uncertain' if sent else 'interrupted')), id=f"fail-{d['review']}-{p}")
        log.append(run, 'review.finished', dict(review=d['review'], state=r['phase'] if r and r['phase'] in ('cancelled', 'failed', 'blocked') else 'interrupted'), id='end-' + d['review'])

    heard = {(x['data'].get('review'), x['data']['reviewer']) for x in events if x['kind'] == 'challenge.answered'}
    for e in events:
        d = e['data']; who = [d['reviewer']] if e['kind'] == 'challenge.sent' else d.get('asked', []) if e['kind'] == 'message' else []; left = [p for p in who if (d.get('review'), p) not in heard]
        if not left or not d.get('review'): continue
        with store.db() as db: r = db.execute('SELECT phase,lease FROM jobs WHERE id=?', (d['review'],)).fetchone()
        if r and r['lease'] > time.time(): continue
        sent = {x['data']['reviewer'] for x in events if x['kind'] == 'call.started' and x['data'].get('review') == d['review']}; from . import room
        for p in left: room.silent(log, run, d['review'], d.get('preview') or e['id'], d.get('target') or e['id'], [p], 'stopped before an answer arrived' + (', uncertain completion' if p in sent else ''), e['kind'] == 'message', len(who) > 1)


def asked(log, job, run=''):
    """The assistants that really got a request in this review."""
    run = log.current(create=False, label=run)
    return list(dict.fromkeys(e['data']['reviewer'] for e in log.events(run) if e['kind'] == 'call.started' and e['data'].get('review') == job)) if run else []


def unasked(j, p):
    """Why a reviewer was never asked. Knowing it and saying only "not asked" would leave the person guessing."""
    if any(m.startswith(p + ' essential evidence exceeds context') for m in j.get('missing', [])): return 'not asked, the change is too large for one request'
    return 'not asked'


def recovery(cause):
    """The smallest safe next step for one failure. Never a blind retry of a call that may already have been billed."""
    table = [('too large for one request', 'Nothing was sent. Stage a smaller part of the change, or leave files out, and ask again.'), ('uncertain|timeout|aborted', 'The provider may have accepted this call. Ask again only if you accept a possible second charge.'), ('quota|rate limit', 'Wait for the quota to reset, or ask another reviewer.'), ('sign-in', 'Sign in with that assistant\'s own app, then run peerless setup.'),
             ('absent|not installed|missing', 'Install that assistant, or continue with the other reviewer.'), ('model', 'Run peerless models --refresh, or choose a model with --model.'), ('effort', 'Choose another effort with --effort.'), ('evidence changed|stale', 'The files changed while the review ran. Ask for a review of the new version.'),
             ('disabled', 'You turned this provider off in config.json.'), ('malformed|nonce|rejected', 'The answer did not follow the format and was not used. Ask again if you want a new call.'), ('not connected|host', 'Check the network connection. Nothing was accepted.'), ('cancel', 'Nothing else will be sent.')]
    return next((text for rx, text in table if re.search(rx, cause or '', re.I)), 'See peerless result for details before asking again.')


def standing(store, root, caller='claude', side='staged', run=''):
    """The current decision for this folder. Reads Git and the journal, never the network."""
    root = root_of(root); c = store.settings(root); now, scope = look(root, c, side); log = Journal(store, root, caller); run = log.current(create=False, label=run)
    if run: settle(store, log, run)
    events = log.events(run) if run else []; d = decision.decide(events, now, checks.required(store, root, caller))
    d.update(task=run, label=log.row(run)['label'] if run else '', changes=now.get('changes', []), progress=progress.progress(events, d))
    if now['state'] == 'ok' and side == 'staged':
        d['working_differs'] = scope.divergent()
    elif now['state'] == 'empty' and side == 'staged':
        if now.get('omitted'): d['unreadable'] = True; d['headline'] = 'What is staged here is not text a reviewer can read'; d['reasons'] = [dict(code='nothing_staged', text=staged.nothing(side, now['omitted']))]
        other = observe(root, c, 'working'); d['unstaged'] = len(other.get('changes', []))
    return d
