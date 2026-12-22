"""The task as something people can follow: one timeline, private notes, and challenges with a one-time preview."""
import contextlib, re, time, uuid
from . import decision, progress, staged, track
from .evidence import PROVIDERS, Refused, digest, pack, root_of, scrub
from .journal import Journal, holder

EXPIRES = 300
PUBLIC = {'review.answered', 'challenge.answered', 'message', 'plan.reviewed'}


def timeline(events, private=True):
    """Readable items in order. Repeated or unknown events never break it."""
    out, rev = [], {}; n = decision.name
    live, late = decision.facts(events); rev = decision.revisions(live, {}); dropped = {e['id']: e['why'] for e in late}; running = {}
    for e in sorted({e['id']: e for e in reversed(events)}.values(), key=lambda e: e['seq']):
        d = e['data']; v = rev.get(d.get('identity')); k = e['kind']; item = dict(seq=e['seq'], id=e['id'], at=e['at'], kind=k, who='you', title='', text='', tone='', version=v, details={})
        if e['id'] in dropped: item.update(tone='muted', details=dict(not_used=dropped[e['id']]))
        if k == 'review.requested': item.update(title=f"Asked {decision.join(n(p) for p in d['reviewers'])}" + (f' about version {v}' if v else ''), text=question(d.get('task', '')), details=dict(blind=d.get('blind'), recheck=d.get('focus')))
        elif k == 'call.started': running[d['reviewer'], d['review'], d.get('round')] = item; item.update(who=d['reviewer'], title='Reading the evidence', tone='running', details=dict(round=d.get('round'), calls_left=d.get('left'), role=d.get('role')))
        elif k == 'call.finished':
            was = running.pop((d['reviewer'], d['review'], d.get('round')), None)
            if was: was.update(tone='done', title=f"Round {d.get('round')} " + ('answered' if d['status'] == 'ok' else 'without an answer') + f" after {d.get('seconds')} s")
            continue
        elif k == 'review.answered': item.update(who=d['reviewer'], title=dict(approve='No objection', changes='Asks for changes', blocked='Could not judge', no_opinion='Answer').get(d.get('disposition'), 'Answer'), text=d.get('verdict', ''), tone=dict(approve='good', changes='bad', blocked='warn').get(d.get('disposition'), ''),
            details=dict(findings=d.get('findings', []), closures=d.get('closures', []), coverage=d.get('coverage'), missing=d.get('missing', []), model=d.get('model'), model_confirmed=d.get('model_confirmed'), conflict=d.get('conflict'), simulated=d.get('simulated')))
        elif k in ('review.failed',): item.update(who=d['reviewer'], title='No answer', text=d.get('cause', ''), tone='warn', details=dict(next=d.get('next'), maybe_accepted=d.get('accepted') is None and not d.get('certain', True)))
        elif k == 'review.cancelled': item.update(title='Review stopped', tone='warn')
        elif k == 'check.finished': item.update(who='check', title=f"{d['name']} {dict(passed='passed', failed='failed').get(d['outcome'], 'did not run')}", text=f"on {d.get('target')} files" + (f', version {v}' if v else '') + f", {d.get('seconds')} s", tone=dict(passed='good', failed='bad').get(d['outcome'], 'warn'), details=dict(isolation=d.get('isolation'), mixed=d.get('mixed'), covers=d.get('covers')))
        elif k == 'finding.decided': item.update(title=f"{d['id']} {d['decision'].replace('_', ' ')}", text=d.get('reason', ''))
        elif k == 'check.set_aside': item.update(title=f"{d['name']} set aside", text=d.get('reason', ''), tone='warn')
        elif k == 'waived': item.update(title=f'Waived version {v}', text=d.get('reason', ''), tone='warn')
        elif k.startswith('plan.'): item.update(who=d.get('reviewer', 'you'), title={'plan.saved': 'Plan saved', 'plan.reviewed': f"Plan revision {d.get('revision')}: {d.get('disposition')}", 'plan.approved': f"Plan revision {d.get('revision')} approved" + ('' if d.get('reviewed') else ' without review'), 'plan.withdrawn': 'Plan approval withdrawn'}[k], text=d.get('verdict', d.get('path', '')), tone=dict(approve='good', changes='bad').get(d.get('disposition'), ''), details=dict(findings=d.get('findings', [])))
        elif k.startswith('build.'): item.update(who=d.get('builder', 'you'), title={'build.started': f"Build {d['build']} started in a private copy", 'build.produced': f"Build {d['build']}: {d.get('state')}", 'build.integrated': f"Build {d['build']} written to the project, {d.get('label')}", 'build.rolled_back': f"Build {d['build']} undone"}.get(k, k), text=d.get('summary') or d.get('cause') or d.get('reason') or '', details=dict(changes=d.get('changes') or d.get('changed'), unexpected=d.get('unexpected')))
        elif k == 'handoff.taken': item.update(who=d['by'], title='You coordinate this task now' if d['by'] == 'you' else f"{n(d['by'])} coordinates this task now", text='taken over while the other side was still active' if d.get('forced') else '')
        elif k == 'handoff.offered': item.update(who=d['by'], title=f"Offered to {n(d['to'])}")
        elif k == 'message': item.update(who=e['actor'] if d.get('host') else 'you', title=d.get('title', ''), text=d.get('text', ''))
        elif k == 'challenge.sent': item.update(title=f"Challenged {d['target']}", text=d.get('concern') or 'Is this claim right?', details=dict(reviewer=d['reviewer']))
        elif k == 'challenge.answered': item.update(who=d['reviewer'], title='Answers your question' if d.get('question') else {'supported': 'The claim holds', 'refuted': 'The claim does not hold', 'undecided': 'Cannot be settled from this evidence'}.get(d['result'], 'Answer'), text=d.get('verdict', ''), tone={'supported': 'good', 'refuted': 'bad'}.get(d['result'], 'warn'), details=dict(advisory=True, target=d['target'], evidence=d.get('evidence')))
        elif k in ('note.queued', 'note.collected', 'note.handled'):
            if not private: continue
            if k != 'note.queued':
                for x in out:
                    if x['id'] == d.get('target'): x['details']['state'] = k.split('.')[1]
                continue
            item.update(title='Private note', text=d['text'], tone='private', details=dict(state='queued'))
        elif k == 'run.labelled': item.update(title=f"Task renamed to {d['label']}", tone='muted')
        elif k == 'trace.declared': item.update(title=f"Requirement {d.get('requirement')} linked", text=d.get('path', ''), tone='muted')
        elif k == 'stop.requested': item.update(title='Stop after this round' if d.get('after_round') else 'Stop requested', tone='warn')
        else: continue
        out.append(item)
    # The line "still reading" has done its job once the same reviewer's answer is in the list.
    ended = {(e['data'].get('reviewer'), e['data'].get('review')) for e in live if e['kind'] in ('review.answered', 'review.failed', 'challenge.answered')} | {(e['data'].get('builder'), None) for e in live if e['kind'] == 'build.produced'}; origin = {e['id']: (e['data'].get('reviewer'), e['data'].get('review')) for e in events if e['kind'] == 'call.started'}
    return [i for i in out if not (i['kind'] == 'call.started' and (origin.get(i['id']) in ended or i['tone'] == 'done' and (origin.get(i['id'], ('',))[0], None) in ended))]


def question(text):
    """The standard question is noise when repeated. Show only what the user added."""
    from .commands import DEFAULT_TASK
    return (text.partition('Purpose of the change:')[2].strip() if 'Purpose of the change:' in text else '') if text.startswith(DEFAULT_TASK[:60]) else text


def window(items, after, limit):
    """The newest entries. A very long task stays readable, and the page can ask for the older ones."""
    return dict(items=[i for i in (items[-limit:] if limit else items) if i['seq'] > after], total=len(items))


def state(store, root, caller='claude', run='', after=0, side='staged', log=None, limit=0):
    log = log or Journal(store, root, caller); run = log.current(create=False, label=run); rows = [dict(id=r['id'], label=r['label'], updated=r['updated'], events=r['events'], closed=bool(r['closed'])) for r in log.runs()]
    if not run: return dict(folder=root_of(root).name, runs=rows, run=None, items=[], total=0, last=0, standing=track.standing(store, root, caller, side), activity=[])
    d = track.standing(store, root, caller, side, run); events = log.events(run, private=True); row = log.row(run); waiting = [e for e in events if e['kind'] == 'review.requested']; ended = {e['data'].get('review') for e in events if e['kind'] == 'review.finished'}; act = []
    for e in waiting:
        if e['data']['review'] in ended: continue
        mine = [x for x in events if x['data'].get('review') == e['data']['review']]; states = {p: 'waiting' for p in e['data']['reviewers']}; left = None
        for x in mine:
            p = x['data'].get('reviewer')
            if x['kind'] == 'call.started': states[p] = 'running'; left = x['data'].get('left')
            elif x['kind'] == 'call.finished': states[p] = 'received' if x['data']['status'] == 'ok' else 'no answer'
        act.append(dict(review=e['data']['review'], since=e['at'], reviewers=states, calls_left=left))
    return dict(folder=root_of(root).name, runs=rows, run=dict(id=run, label=row['label'], owner=holder(row['owner'] or '') if row['lease'] > time.time() else '', closed=bool(row['closed'])), **window(timeline(events), after, limit), last=events[-1]['seq'] if events else 0, standing=d, activity=act)


# --- private notes: from the user to the coordinating assistant only
def note(store, root, text, caller='claude', run=''):
    text = text.strip()
    if not text or len(text) > 4000: raise Refused('a note has 1 to 4000 characters')
    log = Journal(store, root, caller); run = log.current(label=run); key = 'N-' + uuid.uuid4().hex[:8]; log.append(run, 'note.queued', dict(text=text), id=key); return key


def notes(store, root, caller='claude', run='', collect=False):
    log = Journal(store, root, caller); run = log.current(create=False, label=run); events = log.events(run, private=True) if run else []; states = {}
    for e in events:
        if e['kind'] in ('note.collected', 'note.handled'): states[e['data']['target']] = e['kind'].split('.')[1]
    rows = [dict(id=e['id'], text=e['data']['text'], at=e['at'], state=states.get(e['id'], 'queued')) for e in events if e['kind'] == 'note.queued']
    if collect:
        rows = [r for r in rows if r['state'] == 'queued']
        for r in rows: log.append(run, 'note.collected', dict(target=r['id'], by=caller), id='got-' + r['id'])
    return rows


def handled(store, root, key, caller='claude', run=''):
    if key not in {r['id'] for r in notes(store, root, caller, run)}: raise Refused('unknown note')
    log = Journal(store, root, caller); log.append(log.current(create=False, label=run), 'note.handled', dict(target=key, by=caller), id='done-' + key)


def say(store, root, text, caller='claude', title='', run='', host=True):
    """A public summary from the coordinator. Reviewers never receive it."""
    if scrub(text)[1]: raise Refused('the message looks like it contains private data')
    log = Journal(store, root, caller); log.append(log.current(label=run), 'message', dict(text=text[:4000], title=title[:100], host=host))


def stop(store, root, caller='claude', after_round=False, run=''):
    """Cancel what has not been sent. A call the provider already accepted cannot be taken back."""
    log = Journal(store, root, caller); run = log.current(create=False, label=run)
    with store.db() as db:
        jobs = [r['id'] for r in db.execute('SELECT id FROM jobs WHERE project=? AND lease>?', (log.project, time.time()))]
        for j in jobs: db.execute('UPDATE jobs SET cancel=? WHERE id=?', (2 if after_round else 1, j))
    left = [e['data']['reviewer'] for e in log.events(run) if e['kind'] == 'call.started' and e['data']['review'] in jobs] if run else []; done = [e['data']['reviewer'] for e in log.events(run) if e['kind'] == 'call.finished' and e['data']['review'] in jobs] if run else []
    for p in done:
        if p in left: left.remove(p)
    if run and jobs: log.append(run, 'stop.requested', dict(after_round=after_round, jobs=jobs))
    return dict(stopped=len(jobs), already_sent_to=sorted(set(left)), note='These calls had already left this computer and may still be counted.' if left and not after_round else '')


# --- challenge one statement
def claim(events, target):
    for e in events:
        if e['kind'] in ('review.answered', 'plan.reviewed'):
            for f in e['data'].get('findings', []):
                if f.get('id') == target: return e, f"{f['issue']} ({f['path']}:{f['line']}, {f['severity']})", f
        if e['id'] == target or str(e['seq']) == target:
            if e['kind'] not in PUBLIC: raise Refused('only a finished public answer can be challenged')
            return e, e['data'].get('verdict') or e['data'].get('text') or '', None
    raise Refused('nothing to challenge with that ID. See: peerless findings')


def spoken(x):
    """What reviewers may hear again: finished answers and your own questions. Never a summary by the coordinator."""
    return x['kind'] in PUBLIC and (x['kind'] != 'message' or bool(x['data'].get('question')))


def preview(store, root, caller, target, concern='', reviewer='', side='staged', run=''):
    """Everything the challenged reviewer would get. It contains nothing that came later, no names and no private notes."""
    root = root_of(root); log = Journal(store, root, caller); run = log.current(create=False, label=run); concern = concern.strip()
    if not run: raise Refused('there is no task in this folder yet')
    if len(concern) > 1000 or scrub(concern)[1]: raise Refused('the concern must be short and free of private data')
    events = log.events(run); e, text, f = claim(events, target); speaker = e['data'].get('reviewer', e['actor']); c = store.settings(root); now = track.observe(root, c, side); rev = decision.revisions(events, now)
    if now['state'] != 'ok': raise Refused(NOTHING)
    talks = sum(x['kind'] == 'challenge.answered' and x['data'].get('target') == (f['id'] if f else e['id']) and x['data'].get('result') != 'undecided' for x in events)
    if talks >= progress.TALKS: raise Refused(f'this claim was already checked {talks} times. A test decides more than another opinion: peerless settle ' + (f['id'] if f else 'ID'))
    others = [p for p in PROVIDERS if p not in (speaker, caller)]; used = {x['data'].get('reviewer') for x in events if x['kind'] == 'review.answered'}
    if reviewer and reviewer == speaker: raise Refused(f'{decision.name(reviewer)} made this claim, so someone else has to check it')
    if reviewer == caller: raise Refused(f'{decision.name(reviewer)} coordinates this task, choose another reviewer')
    from . import peers
    ready = peers.available(c); order = [reviewer] if reviewer else sorted(others, key=lambda p: (ready.get(p) is not None, p in used)); pick = order[0] if order else ''
    if not pick or ready.get(pick): raise Refused('no other reviewer is available' + (f': {decision.name(pick)} {ready[pick]}' if pick else ''))
    names = re.compile(r'(?i)\b(?:codex|openai|gpt[\w.-]*|claude|anthropic|opus|sonnet|haiku|gemini|google|antigravity)\b'); letters = {}; context = []; size = 0
    for x in [x for x in events if spoken(x) and x['kind'] != 'challenge.answered' and x['seq'] < e['seq']][-10:]:
        who = letters.setdefault(x['data'].get('reviewer', x['actor']), chr(65 + len(letters))); t = names.sub('[name]', x['data'].get('verdict') or x['data'].get('text') or '')[:1200]
        if size + len(t) > 6000: continue
        size += len(t); context.append(dict(speaker=who, said=t))
    question = next((x['data']['task'] for x in reversed(events) if x['kind'] == 'review.requested' and x['seq'] < e['seq']), ''); evidence = []
    if f and now['state'] == 'ok':
        with staged.View(root, c, side=side) as v:
            file = v.folder / f['path']
            if file.is_file(): lines = file.read_text(errors='replace').splitlines(); a = max(1, f['line'] - 15); evidence = [dict(path=f['path'], first=a, lines=[scrub(l)[0] for l in lines[a - 1:f['line'] + 15]])]
    sent = dict(claim=names.sub('[name]', text)[:4000], concern=names.sub('[name]', concern), question=names.sub('[name]', question), earlier=context, evidence=evidence, version=now.get('identity'))
    data = dict(target=f['id'] if f else e['id'], reviewer=pick, scope=side, sent=sent, claim_version=rev.get(e['data'].get('identity')), current_version=rev.get(now.get('identity')), outdated=bool(e['data'].get('identity') and e['data']['identity'] != now.get('identity')), excluded=['later messages', 'names of the assistants', 'private notes', 'tool details'], kind='tie-break' if len({x['data'].get('disposition') for x in events if x['kind'] == 'review.answered' and x['data'].get('identity') == e['data'].get('identity')} & {'approve', 'changes'}) == 2 else 'claim check')
    key = 'P-' + uuid.uuid4().hex[:10]; print_ = digest(pack([data['target'], pick, sent]))
    log.append(run, 'challenge.previewed', dict(preview=key, digest=print_, target=data['target'], reviewer=pick, concern=concern, scope=side, expires=time.time() + EXPIRES), id='pre-' + key)
    return data | dict(preview=key, expires_in=EXPIRES, family=track.FAMILY[pick], task=run)


def confirm(store, root, caller, key, run='', launch=True):
    """One confirmation, one dispatch. A changed file or message needs a new preview."""
    root = root_of(root); log = Journal(store, root, caller); run = log.current(create=False, label=run); p = next((e['data'] for e in log.events(run) if e['kind'] == 'challenge.previewed' and e['data']['preview'] == key), None) if run else None
    if not p: raise Refused('unknown preview')
    if time.time() > p['expires']: raise Refused('this preview has expired. Open a new one')
    fresh = preview(store, root, caller, p['target'], p['concern'], p['reviewer'], p['scope'], run)
    if digest(pack([fresh['target'], fresh['reviewer'], fresh['sent']])) != p['digest']: raise Refused('something changed since the preview. Look at the new one first')
    if any(e['id'] == 'sent-' + key for e in log.events(run)): raise Refused('this preview was already used')
    sent = fresh['sent']; task = 'Check one claim from an earlier review, alone and without assuming it is right. The claim and its context are in <round_context> under "challenge". In closures answer the id CLAIM: "persists" if the shown lines prove the claim, "resolved" if they disprove it, "cannot_tell" otherwise. Say in verdict what would settle it.'
    q = store.start(root, caller, task, '', {'staged': 'staged', 'working': 'changes'}[p['scope']], p['reviewer'], mode='quick', participation='single', label=run, memory='none', blind=True, launch=False, expect=dict(identity=sent['version']), subject=dict(kind='challenge', preview=key, target=p['target'], challenge=sent))
    if q.get('reused'): raise Refused('this preview was already used')
    with held(store, q):
        if not log.append(run, 'challenge.sent', dict(preview=key, target=p['target'], reviewer=p['reviewer'], concern=p['concern'], review=q['job']), id='sent-' + key): raise Refused('this preview was already used')          # someone else was faster
    if launch: off(store, root, caller, log, run, q, key, p['target'], [p['reviewer']])
    return q


NOTHING = 'there is no change to show with it. Stage a change first, or name files in a terminal: peerless ask . --path FILE --task "…"'
QUESTION = 'Answer one question from the person who wrote this change. It is in <round_context> under "challenge" as "claim". Use only the shown lines. Say in verdict the short answer and what would settle it. This is a conversation, not a review: do not approve anything.'


def ask_preview(store, root, caller, text, reviewers, side='staged', run=''):
    """A free question. Each reviewer gets the same text and earlier public messages, and none of them sees another answer."""
    root = root_of(root); text = ' '.join(text.split())
    if not text or len(text) > 1500: raise Refused('a question has 1 to 1,500 characters')
    if scrub(text)[1]: raise Refused('the question looks like it contains private data')
    log = Journal(store, root, caller); run = log.current(create=False, label=run); names = re.compile(r'(?i)\b(?:codex|openai|gpt[\w.-]*|claude|anthropic|opus|sonnet|haiku|gemini|google|antigravity)\b'); context = []; size = 0
    for x in [x for x in (log.events(run) if run else []) if spoken(x)][-6:]:
        t = names.sub('[name]', x['data'].get('verdict') or x['data'].get('text') or '')[:800]
        if t and size + len(t) < 3000: size += len(t); context.append(dict(said=t))
    from . import peers
    c = store.settings(root); ready = peers.available(c); now = track.observe(root, c, side); bad = [p for p in reviewers if ready.get(p)]
    if bad: raise Refused('not available: ' + ', '.join(f'{decision.name(p)} {ready[p]}' for p in bad))
    if now['state'] != 'ok': raise Refused(NOTHING)          # without a change, files would have to be picked that nobody was shown
    return dict(text=text, reviewers=[dict(reviewer=p, family=track.FAMILY[p]) for p in reviewers], calls=len(reviewers), scope=side, earlier=context, version=now['identity'], files=now['changes'], counts_as_review=False, excluded=['private notes', 'names of the assistants', 'other folders'])


def ask(store, root, caller, p, run='', launch=True):
    root = root_of(root); log = Journal(store, root, caller); run = log.current(label=run); key = 'M-' + uuid.uuid4().hex[:8]; one = p['reviewers'][0]['reviewer'] if len(p['reviewers']) == 1 else ''
    q = store.start(root, caller, QUESTION, '', {'staged': 'staged', 'working': 'changes'}[p['scope']], one, mode='quick', participation='single' if one else 'both', label=run, memory='none', blind=True, launch=False, expect=dict(identity=p['version']),
                    subject=dict(kind='challenge', preview=key, target=key, question=True, challenge=dict(claim=p['text'], concern='', question='', earlier=p['earlier'], evidence=[], version=p['version'])))
    if q.get('reused'): raise Refused('the same question is already on its way')
    with held(store, q):          # only now: a question that was refused was never asked
        if not log.append(run, 'message', dict(text=p['text'], by='you', question=True, review=q['job'], asked=[x['reviewer'] for x in p['reviewers']]), id=key): raise Refused('the question could not be recorded. Nothing was sent')
    if launch: off(store, root, caller, log, run, q, key, key, [x['reviewer'] for x in p['reviewers']], question=True)
    return dict(message=key, job=q['job'])


@contextlib.contextmanager
def held(store, q):
    """A job that exists but was not started yet is taken back when anything fails. Otherwise it would block the folder, or go out unrecorded."""
    try: yield
    except BaseException:
        with contextlib.suppress(Exception), store.db() as db: db.execute("UPDATE jobs SET phase='cancelled',lease=0 WHERE id=? AND phase='queued'", (q['job'],))
        raise


def off(store, root, caller, log, run, q, preview, target, reviewers, question=False):
    """Start the worker. If that fails, the conversation says so instead of waiting for ever."""
    try: store.spawn(root, caller, q['job'], q['owner'])
    except Refused: silent(log, run, q['job'], preview, target, reviewers, 'not sent, the helper program could not be started', question); raise


def silent(log, run, job, preview, target, reviewers, cause, question=False, many=False):
    many = many or len(reviewers) > 1
    for p in reviewers: log.append(run, 'challenge.answered', dict(review=job, preview=preview, target=target, reviewer=p, result='undecided', evidence='', verdict='No answer: ' + cause + '. ' + track.recovery(cause), **(dict(question=True) if question else {})), id='chal-' + preview + (f'-{p}' if many else ''))


def answered(log, run, j, phase):
    """Advice only: a challenge never approves, closes or reopens anything."""
    own = lambda p: 'chal-' + j['subject']['preview'] + (f'-{p}' if len(j['seats']) > 1 else '')          # two answers to one question are two entries
    sub = j['subject']; latest = {}; asked = dict(question=True) if sub.get('question') else {}
    for r in j['rounds']: latest.update({p: v for p, v in r.items() if v})
    for p in j['seats']:
        r = latest.get(p); calls = [a for a in j['calls'] if a['provider'] == p]
        if r: c = next((c for c in r.get('closures', []) if c['id'] == 'CLAIM'), None); log.append(run, 'challenge.answered', dict(review=j['job'], preview=sub['preview'], target=sub['target'], reviewer=p, result={'persists': 'supported', 'resolved': 'refuted'}.get((c or {}).get('status'), 'undecided'), evidence=(c or {}).get('evidence', '')[:400], verdict=r['verdict'][:500], **asked), id=own(p))
        else: cause = (calls[-1].get('status') if calls else j.get('reason')) or 'not sent'; log.append(run, 'challenge.answered', dict(review=j['job'], preview=sub['preview'], target=sub['target'], reviewer=p, result='undecided', evidence='', verdict='No answer: ' + cause + '. ' + track.recovery(cause), **asked), id=own(p))
