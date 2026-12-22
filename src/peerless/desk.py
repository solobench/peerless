"""What the local page can show and do, on top of the same functions as the terminal.

Everything that sends, writes or runs a command shows first what it would do. That preview has a key which works once,
for a minute, and only while the files, the task and the build are still the same. The page can never confirm for the user.
"""
import re, threading, time, uuid
from . import adapters, builds, checks, commands, decision, experiments, handover, options, pixels, plans, ready, receipt, room, staged, trace, track
from .evidence import PROVIDERS, Refused, digest, pack, preferences, root_of, scrub

ASKS = ('review', 'recheck', 'question', 'challenge', 'plan_approve', 'plan_new', 'plan_save', 'handoff', 'resume', 'new', 'forget', 'prefer', 'decide', 'requirement')          # actions that never use the files on disk
EXPIRES = 60


def lines(d):
    """A diff in the order the page prints it: what went, what came, a little around it."""
    out = []
    for a, old, b, new, kind in d['rows']:
        if kind == 'gap': out.append(dict(kind='gap', text=old))
        elif not kind: out.append(dict(n=b, text=new))
        else: out += ([dict(kind='minus', n=a, text=old)] if a else []) + ([dict(kind='plus', n=b, text=new)] if b else [])
    return dict(path=d['path'], change=d['change'], was=d.get('was'), lines=out[:2000], cut=d['cut'] or len(out) > 2000)


class Desk:
    def __init__(self, store, root, caller, side, log): self.store, self.root, self.caller, self.side, self.log = store, root_of(root), caller, side, log; self.keys, self.jobs, self.lock = {}, {}, threading.Lock()

    # --- what can be read. Nothing here sends anything.
    def read(self, part, q):
        s, r, c, side = self.store, self.root, self.caller, self.side; run = q.get('run', ''); f = getattr(self, 'show_' + part, None)
        if not f: raise Refused('unknown part')
        return f(s, r, c, side, run, q)

    def show_diff(self, s, r, c, side, run, q):
        from .viewer import diff
        which = q.get('copy') if q.get('copy') in ('staged', 'working') else side; path = q.get('path', '')
        try: return lines(diff(s, r, path, which)) | dict(copy=which, same=False)
        except Refused as e:
            if 'not part of' not in str(e): raise
            diff(s, r, path, 'staged' if which == 'working' else 'working')          # only a file that changed in one of the two copies may be named here
            return dict(path=path, copy=which, lines=[], same=True, change='unchanged', cut=False)

    def show_reviews(self, s, r, c, side, run, q):
        out = []
        for x in self.log.runs()[:40]:
            d = track.standing(s, r, c, side, x['id']); out.append(dict(id=x['id'], name=x['label'], decision=d['decision'], headline=d['headline'], version=d['version'], updated=x['updated'], closed=bool(x['closed'])))
        return dict(rooms=out)

    def show_moment(self, s, r, c, side, run, q):
        """The decision as it was after one event. Later answers are absent, and nothing can be sent from there."""
        at = int(q.get('seq', 0)); key = self.log.current(create=False, label=run); events = [e for e in self.log.events(key) if e['seq'] <= at] if key else []; seen = next((e for e in reversed(events) if e['kind'] == 'scope.seen' and e['data'].get('scope') == side), None)
        if not seen: return dict(seq=at, history=True, decision=None, headline='Nothing was reviewed or checked yet', reviewers=[], checks=[], findings=[], reasons=[], files=[], calls=0)
        x = seen['data']; d = decision.decide(events, dict(state='ok', scope=side, identity=x['identity'], observed=seen['at'], files=x.get('files', {}), omitted=x.get('omitted', [])), checks.required(s, r, c))
        return {k: d[k] for k in ('decision', 'headline', 'version', 'reviewers', 'checks', 'findings', 'reasons')} | dict(seq=at, history=True, at=seen['at'], files=sorted(x.get('files', {})), calls=sum(e['kind'] == 'call.started' for e in events), note='The status as Peerless would have shown it then, by the rules of today')

    def show_trace(self, s, r, c, side, run, q): return trace.trace(s, r, c, side, run, q.get('select', '')) if q.get('select') else trace.trace(s, r, c, side, run)
    def show_claim(self, s, r, c, side, run, q):
        """Everything known about one issue: the line as it was, who said what about which version, and what would settle it."""
        d = track.standing(s, r, c, side, run); key = q.get('id', ''); f = next((f for f in d['findings'] if f['id'] == key), None)
        if not f: raise Refused('unknown finding')
        events = self.log.events(self.log.current(create=False, label=run)); story = []
        for e in events:
            x = e['data']; v = decision.revisions(events, {}).get(x.get('identity'))
            if e['kind'] == 'review.answered':
                for g in x.get('findings', []):
                    if g['id'] == key: story.append(dict(at=e['at'], seq=e['seq'], who=x['reviewer'], version=v, says='reported', path=g['path'], line=g['line'], text=g['issue']))
                for g in x.get('closures', []):
                    if g['id'] == key: story.append(dict(at=e['at'], seq=e['seq'], who=x['reviewer'], version=v, says={'resolved': 'says it is solved', 'persists': 'still sees it', 'cannot_tell': 'could not tell'}[g['status']], text=g.get('evidence', '')))
            elif e['kind'] == 'challenge.answered' and x.get('target') == key: story.append(dict(at=e['at'], seq=e['seq'], who=x['reviewer'], version=None, says={'supported': 'confirms the claim', 'refuted': 'disagrees with the claim'}.get(x['result'], 'could not settle it'), text=x.get('verdict', '')))
            elif e['kind'] == 'finding.decided' and x['id'] == key: story.append(dict(at=e['at'], seq=e['seq'], who='you', version=None, says=x['decision'].replace('_', ' '), text=x.get('reason', '')))
            elif e['kind'] == 'check.finished' and key in x.get('covers', []): story.append(dict(at=e['at'], seq=e['seq'], who='check', version=v, says=f"{x['name']} {x['outcome']}", text=''))
        now = staged.Scope(r, s.settings(r), side=side); shown = f['path'] in now.now; here = shown and now.now[f['path']][1] == f.get('content')
        moved = None if shown else next((x['path'] for x in now.changes if x.get('was') == f['path']), None) or next((p for p, v in now.now.items() if v[1] == f.get('content')), None)          # only identical content counts, never a similar name
        return dict(finding=f, story=story, version=d['version'], anchor='same' if here else 'changed' if shown else 'gone', moved_to=moved, requirements=[x for x in trace.trace(s, r, c, side, run).get('requirements', []) if f['path'] in x.get('files', [])][:5])

    def show_builds(self, s, r, c, side, run, q):
        project = self.log.project; plan = None          # reading never writes, so an interrupted integration is only shown here
        for path in dict.fromkeys([q.get('plan') or 'PLAN.md']):
            if (r / path).is_file(): p = plans.status(s, r, path, c); plan = dict(p, text=plans.read(r, path)[1])
        out = []
        for m in reversed(builds.every(s, project)[-12:]):
            if m['state'] == 'integrating' and builds.busy(s, project): m['state'] = 'writing'
            d = builds.standing(s, r, c, m) if m.get('changes') else None; out.append({k: m.get(k) for k in ('id', 'name', 'builder', 'authors', 'state', 'summary', 'deviations', 'unexpected', 'note', 'boundaries', 'checks', 'changes', 'parts', 'baseline', 'task')} | dict(decision=d and d['decision'], headline=d and d['headline'], reasons=[x['text'] for x in d['reasons']][:6] if d else [], results=[{k: x.get(k) for k in ('name', 'state')} for x in d['checks']] if d else []))
        return dict(plan=plan, builds=out)

    def show_build(self, s, r, c, side, run, q):
        """The change of one build, or the same file in several builds next to each other, with what is common and what is not."""
        out, text = [], {}
        for key in (q.get('id') or '').split(',')[:4]:
            m = builds.meta(s, self.log.project, key); p = builds.pair(None, s.settings(r), builds.subject(s, self.log.project, m)); data = p.blobs([v[1] for x in (p.base, p.now) for v in x.values()]); files = []
            for x in p.changes[:60]:
                a, b = (data[y[w][1]].decode(errors='replace').splitlines() if w in y else [] for y, w in ((p.base, x.get('was', x['path'])), (p.now, x['path']))); import difflib
                rows = [dict(kind={'-': 'minus', '+': 'plus'}.get(l[0], ''), text=scrub(l[1:])[0][:400]) for l in list(difflib.unified_diff(a, b, lineterm='', n=2))[2:] if not l.startswith('@@')]; files.append(dict(path=x['path'], change=x['change'], lines=rows[:600])); text.setdefault(x['path'], []).append({(l['kind'], l['text']) for l in rows if l['kind']})
            out.append(dict(id=key, name=m.get('name') or decision.name(m['builder']), files=files, baseline=m['baseline']))
        common = {k: sorted(t for _, t in set.intersection(*v)) for k, v in text.items() if len(v) == len(out) > 1}; return dict(builds=out, common=common, fair=len({b['baseline'] for b in out}) < 2)

    def show_providers(self, s, r, c, side, run, q):
        d = track.standing(s, r, c, side, run); state = {x['reviewer']: x for x in d['reviewers']}; own = preferences()['author'] or (c if not s.person else '')
        return dict(assistants=[dict(x, role='Coordinator' if x['assistant'] == own else 'Reviewer') | dict(now=state.get(x['assistant'], {}).get('state'), model=state.get(x['assistant'], {}).get('model')) for x in ready.look(s)], limits=ready.limits(s, r), adapters=[adapters.describe(n) for n in [*adapters.BUILT_IN, *adapters.registry()]], preferences=preferences(), checks=checks.saved(s, r, c))

    def show_options(self, s, r, c, side, run, q): return options.options(s, r, c, commands.who(q['with']) if q.get('with') else [p for p in PROVIDERS if p != c], side, run)
    def show_notes(self, s, r, c, side, run, q): return dict(notes=room.notes(s, r, c, run))
    def show_handoff(self, s, r, c, side, run, q): return handover.brief(s, r, c, side=side, label=run)
    def show_fixes(self, s, r, c, side, run, q): return experiments.queue(s, r, c, side, run)
    def show_pictures(self, s, r, c, side, run, q): return dict(claims=pixels.standing(s, r, c, run))
    def show_receipt(self, s, r, c, side, run, q):
        x = receipt.export(s, r, c, side, run); return dict(receipt=x, markdown=receipt.markdown(x))
    def show_learning(self, s, r, c, side, run, q):
        from . import learning
        return learning.command(s, r, 'status', c)
    def show_predictions(self, s, r, c, side, run, q): return experiments.predictions(s, r, c, q.get('id', ''), side, run)
    def show_compare(self, s, r, c, side, run, q): return dict(alternatives=[{k: m.get(k) for k in ('id', 'name', 'builder', 'state', 'baseline', 'task', 'note')} | dict(files=[x['path'] for x in m.get('changes', [])]) for m in reversed(builds.every(s, self.log.project)) if m.get('changes')][:12])
    def show_impact(self, s, r, c, side, run, q):
        """What a change of one file would reach. Unknown connections make the list longer, never shorter. Nothing is changed or sent."""
        path = q.get('path', ''); t = trace.trace(s, r, c, side, run, path); d = track.standing(s, r, c, side, run); reach = {path, *t.get('used_by', [])}; names = [x['name'] for x in d['checks']]; open_ = [k['id'] for k in d['findings'] if k['path'] in reach]
        sure = not t.get('dynamic'); who = [x['reviewer'] for x in d['reviewers'] if x['state'] == 'current']; limit = s.settings(r)['calls']
        return dict(path=path, version=d['version'], used_by=t.get('used_by', []), requirements=t.get('requirements', []), unsure=t.get('dynamic', []), complete=sure, expires=dict(checks=names, reviews=who), keeps=dict(code='the staged and working files stay as they are'), findings=open_, recheck=dict(checks=names, reviewers=who or ['one reviewer'], calls=[len(who) or 1, limit], why='every check runs on exact content, so each one is due again' if names else 'no check is saved'), note='' if sure else 'Some files load others while running, so the list cannot be complete. Treat everything as affected')
    def show_picture(self, s, r, c, side, run, q):
        import base64
        x = pixels.picture(r, s.settings(r), q.get('path', '')); return dict(path=q.get('path', ''), width=x['width'], height=x['height'], sha=x['sha'], data='data:image/png;base64,' + base64.b64encode(pixels.marked(x, [])).decode())
    def show_pixels(self, s, r, c, side, run, q):
        a, b = (pixels.picture(r, s.settings(r), q.get(k, '')) for k in ('a', 'b')); why = pixels.incomparable(a, b); return dict({} if why else pixels.differences(a, b), incomparable=why, frames=min(a['frames'] or 0, b['frames'] or 0), a=dict(width=a['width'], height=a['height']), b=dict(width=b['width'], height=b['height']), note='Pixels show where something differs, never why')
    def show_jobs(self, s, r, c, side, run, q):
        with self.lock: return dict(jobs=[dict(id=k, **v) for k, v in self.jobs.items()][-8:])

    def extras(self, key):
        """Small facts for the frame of the page."""
        from .evidence import git
        s, r = self.store, self.root; events = self.log.events(key) if key else []; calls = [e for e in events if e['kind'] == 'call.started']; last = next((e['data'].get('review') for e in reversed(events) if e['kind'] == 'review.requested'), None)
        try: branch = git(r, 'symbolic-ref', '-q', '--short', 'HEAD', ok=(0, 1, 128)).strip() or 'no branch'
        except Refused: branch = 'no branch'
        here = ready.peers.available(s.settings(r)); last_ = {p: ready.exercised(s, p) for p in PROVIDERS}
        return dict(branch=branch, budget=dict(used=sum(e['data'].get('review') == last for e in calls) if last else 0, limit=s.settings(r)['calls'], task=len(calls)), look=preferences()['look'], jobs=self.show_jobs(s, r, self.caller, self.side, '', {})['jobs'], author=preferences()['author'],
                    people={p: dict(problem=here.get(p), answered=bool(last_[p][0]), quota=bool(last_[p][1])) for p in PROVIDERS}, checks=sorted(checks.saved(s, r, self.caller)))

    # --- what can be asked for. ask() describes it, do() carries it out once.
    def stamp(self, run, what=''):
        """Changes when the files, the plan, the task or its records change. A stale preview can then no longer be confirmed."""
        key = self.log.current(create=False, label=run); s = self.store; c = s.settings(self.root); now = track.observe(self.root, c, self.side)
        disk = '' if what in ASKS and self.side == 'staged' else self.disk()          # a review of the staged version does not care what you type meanwhile
        try: plan = digest(staged.plain(self.root, 'PLAN.md'))
        except (OSError, Refused): plan = ''
        with s.db() as db: n = db.execute("SELECT COALESCE(MAX(seq),0) FROM events WHERE run=? AND kind NOT LIKE 'note.%' AND kind!='scope.seen'", (key,)).fetchone()[0] if key else 0
        return digest(pack([key, n, now.get('identity'), now['state'], disk, plan]))
    def disk(self): return track.observe(self.root, self.store.settings(self.root), 'working').get('identity')

    def ask(self, what, a, run):
        f = getattr(self, 'may_' + what, None)
        if not f: raise Refused('unknown action')
        task = self.log.current(create=False, label=run)          # from here on this one task is meant, also when another becomes the newest
        if run and not task: raise Refused('this task no longer exists')
        show, go = f(a, task); key = uuid.uuid4().hex
        with self.lock:
            now = time.time(); self.keys = {k: v for k, v in self.keys.items() if v['until'] > now}; self.keys[key] = dict(what=what, run=task, go=go, until=now + EXPIRES, stamp=self.stamp(task, what))
        return show | dict(what=what, key=key, seconds=EXPIRES)

    def do(self, key):
        with self.lock: x = self.keys.pop(key, None)                          # used up, also when it fails
        if not x: raise Refused('this preview was already used or has expired. Open it again')
        if x['until'] < time.time(): raise Refused('this preview has expired. Open it again')
        if x['stamp'] != self.stamp(x['run'], x['what']): raise Refused('something changed since this preview. Nothing was sent or written. Open it again')
        return x['go']() or {}

    def later(self, title, f):
        """Local work that takes a while. The page keeps working, and a failure is shown instead of lost."""
        key = uuid.uuid4().hex[:8]
        def go():
            try: f(); end = dict(state='done', text='')
            except Refused as e: end = dict(state='failed', text=str(e))
            except Exception as e: end = dict(state='failed', text='Peerless stopped: ' + type(e).__name__)
            with self.lock: self.jobs[key].update(end, ended=time.time())
        with self.lock: self.jobs[key] = dict(title=title, state='running', text='', since=time.time())
        threading.Thread(target=go, daemon=True).start(); return dict(job=key, started=title)

    def people(self, a, default=True):
        chosen = [p for p in a.get('with') or [] if p in PROVIDERS] or preferences()['reviewers']; own = '' if self.store.person else self.caller
        if own in chosen: raise Refused(f'{decision.name(own)} coordinates this task, so it cannot be the independent reviewer')
        if len(chosen) > 2: raise Refused('choose one or two reviewers. The third assistant coordinates')
        caller = own or next((p for p in PROVIDERS if p not in chosen), self.caller); return caller, chosen or [p for p in PROVIDERS if p != caller]

    def may_review(self, a, run, focus=()):
        s, r = self.store, self.root; caller, chosen = self.people(a); about = ' '.join(str(a.get('about', '')).split())[:600]
        if scrub(about)[1]: raise Refused('the description looks like it contains private data')
        task = 'Recheck only the listed open_issues against the version you are shown. For each one say in closures whether the shown lines prove it is resolved. Report a new finding only if the fix itself introduces it.' if focus else commands.DEFAULT_TASK + (f' Purpose of the change: {about}' if about else '')
        p = commands.plan_review(s, r, caller, chosen, self.side, task, {}, {}, focus, run); ready_ = [x['reviewer'] for x in p['reviewers'] if not x['problem']]
        if not ready_: raise Refused('no reviewer is available: ' + '; '.join(f"{decision.name(x['reviewer'])} {x['problem']}" for x in p['reviewers']))
        solo = chosen == [caller]; scope = {'staged': 'staged', 'working': 'changes'}[self.side]; both = len(chosen) > 1; d = track.standing(s, r, caller, self.side, run)
        from . import progress
        return p | dict(sends=True, advice=progress.enough(d['progress'], d, chosen).replace('. To ask anyway, add --anyway', '')), lambda: s.start(r, caller, task, '', scope, chosen[0] if not both and not solo else '', memory='none', mode='standard' if both else 'quick' if focus else 'auto', participation='both' if both else 'single', focus=list(focus), label=run, expect=dict(identity=p['identity']))

    def may_recheck(self, a, run):
        d = track.standing(self.store, self.root, self.caller, self.side, run); ids = [k['id'] for k in d['findings'] if (k['id'] in a['ids'] if a.get('ids') else k['blocking'] and k['state'] in ('open', 'needs a recheck', 'recheck by its own author only'))]
        if not ids: raise Refused('no earlier finding is waiting for a recheck')
        if not a.get('with'):
            caller, chosen = self.people(a); first = {p for k in d['findings'] if k['id'] in ids for p in k['by']}; a = a | {'with': sorted(chosen, key=lambda p: p in first)[:1]}
        show, go = self.may_review(a, run, ids); return show | dict(recheck=ids), go

    def may_question(self, a, run):
        caller, chosen = self.people(a); chosen = chosen if a.get('debate') else chosen[:1]; p = room.ask_preview(self.store, self.root, caller, str(a.get('text', '')), chosen, self.side, run)
        return p | dict(sends=True), lambda: room.ask(self.store, self.root, caller, p, run)

    def may_challenge(self, a, run):
        p = room.preview(self.store, self.root, self.caller, str(a.get('target', '')), str(a.get('concern', '')), str(a.get('reviewer', '')), self.side, run); return p | dict(sends=True, calls=1, reviewers=[dict(reviewer=p['reviewer'])], counts_as_review=False), lambda: room.confirm(self.store, self.root, self.caller, p['preview'], run)

    def may_check(self, a, run):
        s, r, c = self.store, self.root, self.caller; known = checks.saved(s, r, c); command = str(a.get('command', '')).strip(); name = str(a.get('name', '')).strip(); copy = a.get('copy') if a.get('copy') in ('staged', 'working') else self.side
        if command:
            if not name: raise Refused('give this check a short name')
            return dict(runs=command, name=name, where=copy, isolation='a private copy without network', saves=True), lambda: (checks.save(s, r, name, command, (), True, c), self.later(f'Running {name}', lambda: checks.record(s, r, command, c, name, copy, label=run)))[1]
        todo = [name] if name in known else [n for n in known if not name]
        if not todo: raise Refused('no check is saved for this folder yet')
        def go():
            for n in todo: checks.record(s, r, known[n]['command'], c, n, copy, extra=known[n]['extra'], required=known[n]['required'], label=run)
        return dict(runs='\n'.join(f"{n}: {known[n]['command']}" for n in todo), names=todo, where=copy, isolation='a private copy without network'), lambda: self.later('Running ' + ', '.join(todo), go)

    def may_decide(self, a, run):
        what = a.get('decision'); why = str(a.get('reason', '')).strip()
        if what not in ('rejected', 'accepted_risk', 'reopened') or not why and what != 'reopened': raise Refused('say why')
        return dict(records=what), lambda: self.log.append(self.log.current(create=False, label=run), 'finding.decided', dict(id=str(a.get('id', '')), decision=what, reason=why[:500]))

    def may_plan_new(self, a, run):
        title, goal = str(a.get('title', '')).strip()[:80], str(a.get('goal', '')).strip()[:2000]
        if not goal: raise Refused('say what should be true afterwards')
        return dict(writes=['PLAN.md'], text=goal), lambda: dict(path=str(plans.write(self.root, 'plan', title or 'Plan', goal, 'local only', 'PLAN.md')))
    def may_plan_save(self, a, run):
        f = self.root / 'PLAN.md'; text = str(a.get('text', '')); old = plans.read(self.root, 'PLAN.md')[0]
        if not text.strip() or len(text) > 60_000: raise Refused('the plan is empty or too long')
        def go():
            if plans.read(self.root, 'PLAN.md')[0] != old: raise Refused('the plan was edited meanwhile. Open it again')
            builds.put(self.root, 'PLAN.md', text.encode(), digest(old)); return dict(saved='PLAN.md')
        return dict(writes=['PLAN.md'], withdraws_approval=bool(plans.status(self.store, self.root, 'PLAN.md', self.caller).get('approved'))), go
    def may_plan_approve(self, a, run):
        s = plans.status(self.store, self.root, 'PLAN.md', self.caller); raw, body = plans.read(self.root, 'PLAN.md'); return dict(records='approval of exactly this text', reviewed=bool(s.get('reviewed')), problems=s['problems'], revision=s['revision'], plan=self.readable(body)), lambda: self.same_plan(raw) or plans.approve(self.store, self.root, 'PLAN.md', self.caller, unreviewed=not s.get('reviewed'))
    def readable(self, body):
        if len(body) > 60_000: raise Refused('this plan is too long to show here. Read it and approve it in a terminal: peerless plan approve')
        return scrub(body)[0]
    def same_plan(self, raw):
        if plans.read(self.root, 'PLAN.md')[0] != raw: raise Refused('the plan changed since this preview. Nothing was recorded or sent. Open it again')
    def may_plan_review(self, a, run):
        caller, chosen = self.people(a); s = plans.status(self.store, self.root, 'PLAN.md', caller)
        if s['problems']: raise Refused('the plan is not ready: ' + '; '.join(s['problems']))
        raw, body = plans.read(self.root, 'PLAN.md'); both = len(chosen) > 1; task = plans.question('PLAN.md', str(a.get('about', ''))); files = ['PLAN.md', *[f for f in s['files'] if (self.root / f).is_file()][:8]]; shown = {f: digest(staged.plain(self.root, f)) for f in files}
        return dict(sends=True, files=[dict(path=f, change='sent as it is') for f in files], reviewers=[dict(reviewer=p) for p in chosen], calls=len(chosen), limit=self.store.settings(self.root)['calls']), lambda: self.same_plan(raw) or self.store.start(self.root, caller, task, '', 'project', '' if both else chosen[0], memory='none', mode='standard' if both else 'auto', participation='both' if both else 'single', paths=files, label=run, subject=plans.subject(s, body), expect=dict(files=shown))

    def may_build(self, a, run):
        s, r = self.store, self.root; who = [p for p in a.get('builders') or [] if p in PROVIDERS]; own = '' if s.person else self.caller
        if not who or own in who: raise Refused('name another assistant as builder')
        caller = own or next((p for p in PROVIDERS if p not in who), self.caller); plan = plans.require(s, r, 'PLAN.md', caller, bool(a.get('unreviewed'))) if a.get('plan') else None; text = str(a.get('task', '')).strip()
        request = (f"Implement this approved plan, revision {plan['revision']}:\n\n{plans.read(r, 'PLAN.md')[1]}" if plan else '') + ('\n\n' + text if plan and text else text)
        if not request: raise Refused('say what should be built')
        files = [str(f).strip() for f in a.get('files') or [] if str(f).strip()] or (plan or {}).get('files', []); todo = [str(x) for x in a.get('checks') or []] or (plan or {}).get('commands', [])
        seen = self.disk()
        def go():
            made = builds.create(s, r, caller, request, who, files, 'working', todo, plan and {k: plan[k] for k in ('path', 'digest', 'revision', 'reviewed')}, label=run) if run else builds.create(s, r, caller, request, who, files, 'working', todo, plan and {k: plan[k] for k in ('path', 'digest', 'revision', 'reviewed')})
            if any(m['baseline'] != seen for m in made):
                for m in made: m.update(state='failed', note='the files changed between the preview and the start. Nothing was sent'); builds.save(s, self.log.project, m)
                raise Refused('the files changed between the preview and the start. Nothing was sent')
            self.queue('The next build', [lambda m=m: self.construct(m) for m in made]); return dict(builds=[m['id'] for m in made])
        differs = [x['path'] for x in track.standing(s, r, caller, self.side, run).get('working_differs', [])] if self.side == 'staged' else []
        return dict(starts_from='your files on disk, with everything uncommitted', already_differs=[x for x in differs if not files or builds.inside(x, files)], sends=True, reviewers=[dict(reviewer=p) for p in who], calls=len(who), may_change=files or ['any reviewable file in this folder'], checks=todo, writes_project=False), go

    def construct(self, m): return self.store.start(self.root, m['caller'], f"Build one change in a private copy {m['id']}", '', 'build', m['builder'], mode='auto', participation='single', label=m['run'], subject=builds.subject(self.store, self.log.project, m), memory='none') | dict(caller=m['caller'])
    def queue(self, title, starts):
        """Only one job runs in a folder at a time. The first starts now, the others follow by themselves."""
        from .engine import FINAL
        first = starts[0]()
        def rest(now):
            for f in starts[1:]:
                while self.store.view(self.root, now['caller'], now['job'], wait=2)['state'] not in FINAL: time.sleep(0.05)
                now = f()
        if len(starts) > 1: self.later(title, lambda: rest(first))
        return first
    def may_construct(self, a, run):
        m = self.one(a)
        if m['state'] != 'prepared': raise Refused('this build was already started')
        return dict(sends=True, reviewers=[dict(reviewer=m['builder'])], calls=1, may_change=m['boundaries'] or ['any reviewable file in this folder'], writes_project=False), lambda: self.construct(m)

    def one(self, a): return builds.meta(self.store, self.log.project, str(a.get('id', '')))
    def may_build_check(self, a, run):
        m = self.one(a); known = checks.saved(self.store, self.root, self.caller); todo = [*m['checks'], *[k for k, v in known.items() if v['required']]]
        if not todo: raise Refused('no check is agreed for this build, and none is saved for this folder')
        return dict(runs='\n'.join(f"{x}: {known[x]['command']}" if x in known else x for x in todo), isolation='a private copy without network'), lambda: self.later(f"Checking {m['id']}", lambda: builds.check(self.store, self.root, self.caller, m))
    def may_inspect(self, a, run):
        s, r = self.store, self.root; m = self.one(a); own = '' if s.person else self.caller; free = [p for p in builds.inspector(m, PROVIDERS, own) if p != own]; p = a.get('by') or (free[0] if free else '')
        if p not in free: raise Refused('the inspector must be another assistant that did not write any part of this build')
        if m['inspections'] >= builds.INSPECTIONS: raise Refused('both inspection rounds for this build are used')
        caller = own or next(x for x in PROVIDERS if x != p)
        def go():
            m = self.one(a)
            if m['inspections'] >= builds.INSPECTIONS: raise Refused('both inspection rounds for this build are used. Nothing was sent')
            q = s.start(r, caller, 'Inspect this change. Decide whether it does exactly what was asked, nothing else, and whether it is safe to use. Request: ' + builds.request(m), '', 'candidate', p, memory='none', mode='auto', participation='single', label=m['run'], authors=m['authors'], subject=builds.subject(s, self.log.project, m), expect=dict(identity=m['identity'])); m['inspections'] += 1; builds.save(s, self.log.project, m); return q
        return dict(sends=True, reviewers=[dict(reviewer=p)], calls=1, files=[dict(path=x['path'], change=x['change']) for x in m.get('changes', [])]), go
    def may_apply(self, a, run):
        m = self.one(a); d = builds.standing(self.store, self.root, self.caller, m); bad = builds.collisions(self.store, self.root, self.log.project, m); anyway = a.get('anyway') is True
        if not m.get('changes'): raise Refused('this build changed nothing')
        if bad: raise Refused('; '.join(f"{x['path']} was {x['why']}" for x in bad))
        return dict(writes=[x['path'] for x in m['changes']], decision=d['decision'], headline=d['headline'], reasons=[x['text'] for x in d['reasons']][:6], stages=False, blocked=d['decision'] != 'verified' and not anyway, anyway=anyway), lambda: builds.integrate(self.store, self.root, self.caller, m, anyway)
    def may_undo(self, a, run): m = self.one(a); return dict(writes=[x['path'] for x in m.get('steps', [])], restores=True), lambda: builds.rollback(self.store, self.root, self.caller, m)
    def may_combine(self, a, run):
        ids = [str(x) for x in a.get('ids') or []]; return dict(local=True, parts=ids, writes_project=False), lambda: experiments.combine(self.store, self.root, self.caller, ids, [])
    def may_compare(self, a, run):
        ids = [str(x) for x in a.get('ids') or []]; return dict(local=True, parts=ids, isolation='the same private copies and checks for each'), lambda: experiments.compare(self.store, self.root, self.caller, ids, [str(x) for x in a.get('checks') or []])
    def may_settle(self, a, run):
        command = str(a.get('command', '')).strip()
        if not command: raise Refused('name the command that decides')
        command = checks.saved(self.store, self.root, self.caller).get(command, {}).get('command', command)          # the short name of a saved check is enough
        return dict(runs=command, isolation='a private copy without network', against=a.get('against') or []), lambda: experiments.settle(self.store, self.root, self.caller, str(a.get('id', '')), command, '', tuple(a.get('against') or ()), self.side, run)
    def may_requirement(self, a, run): return dict(records='a requirement'), lambda: trace.declare(self.store, self.root, self.caller, str(a.get('id', '')), '', str(a.get('path', '')), str(a.get('check', '')), str(a.get('text', '')))
    def may_handoff(self, a, run):
        to = a.get('to')
        if to not in PROVIDERS: raise Refused('choose an assistant')
        anchor = {k: v for k, v in dict(a.get('anchor') or {}).items() if k == 'tab' and v in (0, 1, 2, 3) or k == 'file' and isinstance(v, str) and 0 < len(v) <= 300 or k == 'claim' and isinstance(v, str) and re.fullmatch(r'F-[0-9a-f]{4,12}', v)}
        b = handover.brief(self.store, self.root, self.caller, side=self.side, label=run); return dict(records='the offer', to=to, includes=dict(findings=len(b['findings']), checks=len(b['checks']), builds=len(b['builds']), version=b.get('version')), not_included=b['not_included']), lambda: handover.offer(self.store, self.root, self.caller, to, self.side, run, anchor)
    def may_resume(self, a, run):
        """Continue a task here. Looking again is free: it reads the files, takes the lead and asks nobody."""
        b = handover.brief(self.store, self.root, self.caller, side=self.side, label=run); key = self.log.current(create=False, label=run); row = self.log.row(key); from .journal import holder
        held = holder(row['owner']) if row['owner'] and row['lease'] > time.time() and not (self.store.person and row['owner'].endswith(':person')) else ''
        return dict(records='who coordinates', held_by=held, seconds_left=int(row['lease'] - time.time()) if held else 0, includes=dict(findings=len(b['findings']), checks=len(b['checks']), version=b.get('version')), not_included=b['not_included'], uncertain=[x['reviewer'] for x in b['uncertain']], calls=0), lambda: handover.resume(self.store, self.root, self.caller, key, '', self.side, bool(a.get('force')))
    def may_learn(self, a, run):
        from . import learning
        return dict(local=True, records='at most one proposal, which changes no review', note='The same cases are replayed under today\'s rule and under each candidate. Measured are the needed lines that arrive, follow-up reads and bytes. Missed findings, time and price are not measured.'), lambda: learning.command(self.store, self.root, 'cycle', self.caller)
    def may_unlearn(self, a, run):
        from . import learning
        return dict(local=True, records='the end of the proposal'), lambda: learning.command(self.store, self.root, 'rollback', self.caller)
    def may_new(self, a, run): label = str(a.get('name', '')).strip()[:60]; return dict(records='a new task'), lambda: self.begin(label)
    def begin(self, label):
        if not label: raise Refused('give the task a name')
        if any(x['label'] == label for x in self.log.runs()): raise Refused('a task with this name exists already')
        run = self.log.current(label=label); self.log.append(run, 'message', dict(text='task started')); return dict(run=run)
    def may_forget(self, a, run):
        if not run: raise Refused('there is no open task to delete')          # an empty name would mean every task
        return dict(deletes=self.log.forget(run, dry=True) | dict(name=self.log.row(run)['label'])), lambda: dict(deleted=self.log.forget(run))
    def may_prefer(self, a, run):
        ok = {k: v for k, v in a.items() if k == 'keep_history' and type(v) == bool or k == 'reviewers' and isinstance(v, list) and set(v) <= set(PROVIDERS) or k == 'wait' and type(v) == int and (v == 0 or 30 <= v <= 900) or k == 'look' and isinstance(v, dict) and all(type(x) in (bool, str) and len(str(x)) < 12 for x in v.values()) and len(v) < 12}
        if not ok: raise Refused('unknown setting')
        return dict(records='your preference'), lambda: preferences(**ok)
    def may_alternative(self, a, run):
        name, path, old, new = (str(a.get(k, '')) for k in ('name', 'path', 'old', 'new'))
        if not name.strip() or not path.strip() or not old: raise Refused('give a name, a file, the text now and the text instead')
        def go():
            m = experiments.branch(self.store, self.root, self.caller, name.strip()[:40], self.side, note=str(a.get('note', ''))[:300], run=run); builds.apply(self.store, self.log.project, m, self.store.settings(self.root), dict(edits=[dict(path=path, action='replace', old=old, new=new)])); builds.refresh(self.store, self.log.project, m, self.store.settings(self.root), self.caller); return dict(id=m['id'])
        return dict(local=True, may_change=[path], writes_project=False), go
    def may_verify_receipt(self, a, run):
        import json, tempfile
        from pathlib import Path
        text = str(a.get('text', ''))
        if not text.strip() or len(text) > 35_000: raise Refused('choose a receipt file')
        def go():
            with tempfile.TemporaryDirectory() as t: f = Path(t) / 'receipt.json'; f.write_text(text); return receipt.verify(self.root, str(f), store=self.store, caller=self.caller)
        try: json.loads(text)
        except ValueError: raise Refused('this is not a receipt') from None
        return dict(local=True, note='The receipt is read as data. It can never approve anything here.'), go
    def may_local(self, a, run): return dict(local=True, note='Fixed rules on this computer. They help, and they never count as an independent review.'), lambda: self.later('Checking with local rules', lambda: adapters.review(self.store, self.root, self.caller, 'local', self.side, '', run))
