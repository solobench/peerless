"""Offline learning loop for one narrow decision: the order in which already allowed evidence fills a packet.

Verified failures in a folder -> candidate rules -> replay -> a saved proposal for that folder only. A proposal is
never activated: normal reviews do not load this module. Privacy, limits, required evidence, reviewers, the evaluation
in tools/learning and releases are outside its reach. No model is called and no hosted model is trained.

Rules are always recomputed from the events that are still valid, so a corrected, expired or deleted event cannot
leave anything behind.
"""
import json, re, shutil, tempfile, time
from pathlib import Path
from .evidence import BASE, PROVIDERS, STATE, Refused, config, constants_checks, digest, eligible, pack, root_of, scrub, snapshot

POLICY = 'evidence-order-1'
TASK_FEATURES = ('asks_about_code', 'divided', 'overflow', 'prose_ahead', 'setting_named')
VERIFIED = ('static_check', 'owner_correction')            # what may establish a label; everything else is only a hint
SOURCES = VERIFIED + ('reviewer_opinion', 'agreement', 'no_reply', 'merged', 'unrelated_tests')
PROSE = {'.md', '.mdx', '.txt', '.rst', '.tex'}
SETTING = {'.json', '.toml', '.yaml', '.yml', '.sql', '.proto', '.graphql', '.xml', '.ini'}
COMMON = set('ask both review whether check that this with from into what when which their there each every value values test tests '
             'code file files function functions validate assess correct correctly right use used using the and for are not'.split())


def code_version():
    """Lessons measured with other selection code or limits are not comparable, so they stop counting when it changes."""
    return digest(b''.join((Path(__file__).parent / f).read_bytes() for f in ('learning.py', 'memory.py', 'brief.py', 'evidence.py', 'planner.py', 'data/limits.json'))
                  + ((BASE / 'budget.json').read_bytes() if (BASE / 'budget.json').is_file() else b''))[:16]


CODE = code_version()


# --- observable features ------------------------------------------------------------------------------------------
def kind(path):
    s = Path(path).suffix.lower()
    if s in PROSE: return 'prose'
    if s in SETTING: return 'setting'
    return 'test' if re.search(r'(?:^|[/_.])(?:tests?|spec)(?:[/_.]|$)', path, re.I) else 'code'


def groups(task, info):
    """asked: code whose name or definitions the question uses. linked: code or tests one import or call away."""
    words = set(re.findall(r'[a-z_]\w{2,}', task.lower())) - COMMON
    code = [p for p in info['nodes'] if kind(p) in ('code', 'test')]
    asked = {p for p in code if kind(p) == 'code' and words & ({Path(p).stem.lower()} | {d.lower() for d in info['nodes'][p]['defs']})}
    linked = {p for p in code if p not in asked and (info['deps'].get(p, set()) & asked or any(p in info['deps'].get(a, ()) for a in asked))}
    return asked, linked


def describe(task, blocks, info):
    asked, linked = groups(task, info); near = asked | linked
    size = {id(b): len(pack(b).encode()) for b in blocks}
    total = info['used'] + sum(size.values())
    first = next((i for i, b in enumerate(blocks) if b['path'] in asked), None)
    text = '\n'.join('\n'.join(info['texts'][p]) for p in near)
    f = dict(asks_about_code=bool(asked), divided=total > 4200, overflow=sum(size.values()) > info['room'],
             prose_ahead=first is not None and any(kind(b['path']) == 'prose' for b in blocks[:first]),
             setting_named=any(kind(p) == 'setting' and Path(p).name in text for p in info['texts']))
    items = {id(b): dict(kind=kind(b['path']), group='asked' if b['path'] in asked else 'linked' if b['path'] in linked else 'other', bytes=size[id(b)]) for b in blocks}
    return f, items


# --- the only actions a rule may take: a sort key over the features above, and what both reviewers should share ----
STRATEGIES = {
    'asked_code_first': (lambda x: {'asked': 0, 'linked': 1}.get(x['group'], 2), lambda x: x['group'] == 'asked'),
    'code_before_prose': (lambda x: {'code': 0, 'test': 0, 'setting': 1}.get(x['kind'], 2), lambda x: x['kind'] in ('code', 'test')),
    'settings_first': (lambda x: 0 if x['kind'] == 'setting' else 1, lambda x: x['kind'] == 'setting'),
    'smallest_first': (lambda x: x['bytes'], lambda x: False),
}


def valid_rule(r):
    """Rules are data, never text to execute. Anything outside the allowlist is refused."""
    if set(r) != {'action', 'when', 'unless'} or r['action'] not in STRATEGIES: raise Refused('rule outside the allowlist')
    for side in (r['when'], r['unless']):
        if not isinstance(side, list) or not set(side) <= set(TASK_FEATURES) or len(side) != len(set(side)): raise Refused('rule outside the allowlist')
    if not r['when'] or set(r['when']) & set(r['unless']): raise Refused('rule outside the allowlist')
    return r


class Planner:
    """Applies one rule, or nothing. memory.packet checks independently that only the order changed."""
    def __init__(self, rule=None, rule_id=None):
        self.rule = valid_rule(rule) if rule else None; self.id = rule_id; self.decisions = []
    def __call__(self, task, blocks, info):
        f, items = describe(task, blocks, info); self.seen = (f, items, list(blocks))
        use = fires(self.rule, f)
        self.decisions.append(dict(rule=self.id if use else None, applied=bool(use), features=f))
        if not use: return list(blocks), ()
        key, share = STRATEGIES[self.rule['action']]
        return sorted(blocks, key=lambda b: key(items[id(b)])), sorted({b['path'] for b in blocks if share(items[id(b)])})


# --- offline replay of the real planning code, without reviewers ---------------------------------------------------
def replay(root, task, rule=None, c=None, reviewers=('codex', 'antigravity')):
    """What each reviewer would receive. Uses the same functions, limits and filters as a review. Reads only `root`."""
    from . import brief, memory, meter, planner as routes
    from .engine import Store
    c = c or config()
    caller = next(p for p in PROVIDERS if p not in reviewers)
    route = routes.classify(task, caller, 'auto', '', False, False, False, 'project', 'both')
    if route['intent'] != 'review': raise Refused('ask a review question, for example "review whether ..."')
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    t = Path(tempfile.mkdtemp(dir=STATE, prefix='worker-replay-'))          # the store removes leftovers of this name
    try:
        m, ev, texts = snapshot(root, task, 'project', c); m['project'] = 'replay'
        s = Store(t / 's'); nodes, deps, invalid = memory.update(s, m, texts)
        target = meter.settings()['envelopes'][route['route']][0]; plan = Planner(rule, 'candidate')
        packet = memory.packet(ev, m, texts, nodes, deps, invalid, task, target, route['impact'] == 'critical', planner=plan)
        compiled = brief.compile_packet(task, route, m, packet, caller, list(reviewers))
        sent = {}; size = {}
        for p in reviewers:
            evidence = brief.deliver(compiled, p, packet)['evidence']; size[p] = len(pack(evidence).encode())
            sent[p] = sorted({(b['path'], int(l.split(' ', 1)[0])) for b in evidence['excerpts'] for l in b['lines']})
    finally: shutil.rmtree(t, ignore_errors=True)
    features, items, blocks = getattr(plan, 'seen', ({k: False for k in TASK_FEATURES}, {}, []))
    return dict(sent=sent, bytes=size, limit=max(800, target * 3 - 3100), snapshot=m['snapshot'], features=features, applied=any(d['applied'] for d in plan.decisions),
                optional=[items[id(b)] | dict(path=b['path']) for b in blocks], texts=texts, files=sorted(m['files']))


def status_of(needs, result, root, c):
    if any(not (root / p).is_file() for p, _ in needs): return 'missing'
    if any(not eligible(p, c) or p not in result['texts'] for p, _ in needs): return 'restricted'
    return 'covered' if all(set(map(tuple, needs)) <= set(map(tuple, v)) for v in result['sent'].values()) else 'omitted'


def tombstone(folder, key):
    """One empty file per removed lesson, so two removals at the same moment cannot overwrite each other."""
    if not re.fullmatch(r'[a-z0-9]{1,64}', key): raise Refused('not a lesson id')
    folder.mkdir(mode=0o700, parents=True, exist_ok=True); (folder / key).touch(mode=0o600)


def forget_lessons(state, project):
    """A forgotten project id is never reused, so this also keeps a restored database from showing its lessons."""
    tombstone(Path(state) / 'learning-revoked' / project, 'everything')


# --- storage: one folder, its own rows -----------------------------------------------------------------------------
class Book:
    """Events, results and proposals of exactly one opened folder."""
    def __init__(self, store, root, caller='claude'):
        self.store = store; self.root = root_of(root); self.c = store.settings(self.root)
        with store.db() as db: self.project = store.bind(db, self.root, caller)['project']
        self.removed = store.state / 'learning-revoked' / self.project
    def revoked(self):
        # Kept outside the database, so restoring an older database cannot bring a revoked lesson back.
        return {f.name for f in self.removed.iterdir()} if self.removed.is_dir() else set()
    def revoke(self, *keys):
        for k in keys: tombstone(self.removed, k)
        with self.store.db() as db:
            for k in keys: db.execute('DELETE FROM learning WHERE project=? AND id=?', (self.project, k))
            db.execute("DELETE FROM learning WHERE project=? AND kind IN ('run','proposal')", (self.project,))   # everything derived goes too
    def rows(self, what):
        gone = self.revoked()
        if 'everything' in gone: return []
        with self.store.db() as db:
            got = db.execute('SELECT id,data,created,expires FROM learning WHERE project=? AND kind=? AND expires>? ORDER BY created,id', (self.project, what, time.time())).fetchall()
        out = [json.loads(r['data']) | dict(id=r['id'], created=r['created'], expires=r['expires']) for r in got if r['id'] not in gone]
        # A lesson about a file that has since been excluded stops counting, and so does any proposal based on it.
        # A proposal from a restored database is gone with any lesson it was based on.
        return [e for e in out if (what != 'event' or all(eligible(p, self.c) for p, _ in e['needs'])) and not (what == 'proposal' and gone & set(e['support']))]
    def put(self, what, key, data):
        now = time.time()
        with self.store.db() as db:
            db.execute('INSERT OR IGNORE INTO learning VALUES(?,?,?,?,?,?)', (self.project, key, what, pack(data), now, now + 86400 * config()['retention_days']))

    # --- A. trustworthy outcomes
    def observe(self, task, evidence=(), source=''):
        """Record what a question would have delivered, checked against a reproducible or owner-given requirement."""
        if not task.strip() or len(task) > 1600 or scrub(task)[1]: raise Refused('short question without private data required')
        # 'static_check' is reserved for checks that failed right here. Nobody can claim one.
        if evidence and source not in SOURCES[1:]: raise Refused('say where the evidence comes from: ' + ', '.join(SOURCES[1:]))
        base = replay(self.root, task, None, self.c); needs = {}
        for x in constants_checks(base['texts'], list(base['texts'])):
            if not x['passed']: needs[f"check {x['test']}:{x['assertion']}"] = ('static_check', [(x['source'], x['line']), (x['test'], x['assertion'])])
        given = []
        for spec in evidence:
            path, _, line = spec.rpartition(':')
            if not path or not line.isdigit() or Path(path).is_absolute() or '..' in Path(path).parts: raise Refused('evidence must look like folder/file.py:12')
            given.append((path, int(line)))
        if given and not any(sorted(given) == sorted(v) for _, v in needs.values()): needs['given'] = (source, given)      # one failure counts once
        proposal = self.current(); out = []
        for name, (label, lines) in needs.items():
            if any(p in base['texts'] and not 1 <= n <= len(base['texts'][p]) for p, n in lines): raise Refused('evidence line does not exist')
            measured = table(self.root, task, lines, self.c, base); before = measured['incumbent']['status']
            after = under(proposal['rule'], measured)['status'] if proposal else before
            got = [set(map(tuple, v)) for v in base['sent'].values()]; absent = {p for p, n in lines if any((p, n) not in g for g in got)}
            event = dict(task=task, requirement=name, needs=lines if before not in ('restricted',) else [], label=label, verified=label in VERIFIED,
                         status=before, with_proposal=after, harm=before == 'covered' != after, snapshot=base['snapshot'], packet=digest(pack(base['sent'])),
                         measured=measured, code=CODE, omitted=[{k: x[k] for k in ('kind', 'group', 'bytes')} for x in base['optional'] if x['path'] in absent],
                         consumers=[{k: x[k] for k in ('kind', 'group', 'bytes')} for x in base['optional'] if x['path'] not in absent],
                         reviewers=sorted(base['sent']), attempts=1, cost='offline replay, no calls', policy=POLICY)
            key = digest(pack({k: event[k] for k in ('task', 'needs', 'requirement', 'label', 'snapshot')}))[:20]
            if key in self.revoked(): out.append(dict(id=key, status='revoked earlier, not recorded again')); continue
            self.put('event', key, event); out.append(dict(id=key, requirement=name, label=label, verified=event['verified'], status=before, with_proposal=after, harm=event['harm']))
        return out

    # --- B. a bounded decision, derived only from events
    def cycle(self):
        """Derive, replay and compare candidates. Saves at most one proposal. Safe to interrupt and run again."""
        everything = self.rows('event'); events = [e for e in everything if e['verified'] and e['policy'] == POLICY and e['code'] == CODE]
        lost = [e for e in events if e['status'] == 'omitted' and e['omitted']]; kept = [e for e in events if e['status'] == 'covered']
        report = dict(events=len(events), actionable=len(lost), not_actionable=[dict(id=e['id'], why=e['status']) for e in events if e['status'] in ('restricted', 'missing')],
                      unverified=sum(not e['verified'] for e in everything), from_older_code=sum(e['verified'] and e not in events for e in everything), candidates=[])
        self.drop('proposal')
        if not lost: return report | dict(decision='keep the incumbent', why='no verified, correctable failure in this folder')
        cases = {e['id']: e['measured'] for e in sorted(lost + kept, key=lambda e: e['id'])} | {d['id']: self.develop(d) for d in DEVELOPMENT}; best = None
        covered = lambda rule: sum(under(rule, x)['status'] == 'covered' for x in cases.values())
        for rule, support in candidates(lost):
            limits = []
            while True:
                harmed = [i for i, x in cases.items() if x['incumbent']['status'] == 'covered' != under(rule, x)['status']]
                if not harmed: break
                # A counterexample narrows the rule by an observable difference, or rejects it.
                f = cases[harmed[0]]['features']; split = [k for k in TASK_FEATURES if f[k] and k not in rule['when'] + rule['unless']]
                if not split: break
                rule = valid_rule(rule | dict(unless=rule['unless'] + split[:1])); limits.append(dict(case=harmed[0], unless=split[0]))
            got = [under(rule, x) for x in cases.values()]; score = (covered(rule), -sum(x['follow_ups'] for x in got), -sum(x['bytes'] for x in got))
            report['candidates'].append(dict(rule=rule, covered=score[0], of=len(cases), follow_up_reads=-score[1], bytes=-score[2], narrowed_by=limits,
                                             rejected='loses evidence the incumbent delivered: ' + harmed[0] if harmed else None))
            if not harmed and (best is None or score > best[0]): best = (score, rule, support, limits)
        report['incumbent'] = dict(covered=covered(None), of=len(cases))
        report['tied'] = [c['rule']['action'] for c in report['candidates'] if best and not c['rejected'] and c['rule'] != best[1] and (c['covered'], -c['follow_up_reads'], -c['bytes']) == best[0]]
        if not best or best[0][0] <= report['incumbent']['covered']: return report | dict(decision='keep the incumbent', why='no candidate delivers more required evidence without losing any')
        # Every event took part in the comparison, so removing any of them removes the proposal.
        data = dict(rule=best[1], support=sorted(e['id'] for e in lost + kept), suggested_by=sorted(best[2]), counterexamples=best[3], covered=best[0][0], incumbent_covered=report['incumbent']['covered'],
                    policy=POLICY, code=CODE, previous='incumbent', state='proposal only, not active')
        key = digest(pack([POLICY, best[1], data['support']]))[:20]
        if key in self.revoked(): return report | dict(decision='keep the incumbent', why='the winning rule was rolled back earlier')
        self.put('proposal', key, data)
        return report | dict(decision='proposal saved, not active', proposal=dict(id=key, **data))
    def develop(self, d):
        """A shipped case, measured once per code version and kept, so an interrupted cycle continues."""
        key = 'run-' + digest(pack([POLICY, CODE, d]))[:24]
        for r in self.rows('run'):
            if r['id'] == key: return r
        with tempfile.TemporaryDirectory(prefix='peerless-dev-') as t:
            folder = Path(t).resolve() / 'case'; folder.mkdir()
            for k, v in d['files'].items(): (folder / k).parent.mkdir(parents=True, exist_ok=True); (folder / k).write_text(v)
            out = table(folder, d['task'], [tuple(n) for n in d['needs']], config())
        self.put('run', key, out); return out
    def drop(self, what):
        with self.store.db() as db: db.execute('DELETE FROM learning WHERE project=? AND kind=?', (self.project, what))
    def current(self):
        """The saved proposal, only while every event behind it is still valid."""
        live = {e['id'] for e in self.rows('event')}
        for p in reversed(self.rows('proposal')):
            if p['policy'] == POLICY and p['code'] == CODE and set(p['support']) <= live: valid_rule(p['rule']); return p
    def planner(self, memory='facts'):
        """For evaluation only. Normal reviews never call this."""
        p = None if memory == 'none' else self.current()
        return Planner(p['rule'], p['id']) if p else Planner()

    # --- inspection and undo
    def status(self):
        p = self.current()
        return dict(folder=str(self.root), active_in_reviews=False, policy=POLICY, events=len(self.rows('event')), verified=sum(e['verified'] for e in self.rows('event')),
                    revoked=len(self.revoked()), proposal=p and dict(id=p['id'], rule=p['rule'], expires=time.strftime('%Y-%m-%d', time.localtime(p['expires']))), next='cycle' if not p else 'inspect or compare')
    def inspect(self):
        return dict(proposal=self.current(), events=self.rows('event'), allowed_actions=sorted(STRATEGIES), allowed_conditions=list(TASK_FEATURES))
    def compare(self, task):
        """Shadow comparison: what would change for this question. Sends nothing and activates nothing."""
        p = self.current(); a = replay(self.root, task, None, self.c); b = replay(self.root, task, p['rule'], self.c) if p else a
        show = lambda r: {k: sorted({x for x, _ in v}) for k, v in r['sent'].items()}
        return dict(influenced_by=p['id'] if p and b['applied'] else None, incumbent=show(a), with_proposal=show(b), bytes=dict(incumbent=a['bytes'], with_proposal=b['bytes']), limit=a['limit'],
                    note='Selection difference only. It does not show what a reviewer would conclude.')
    def retract(self, key):
        if not any(e['id'] == key for e in self.rows('event')): raise Refused('no such event in this folder')
        self.revoke(key); return dict(retracted=key, proposal=None, next='cycle')
    def rollback(self):
        try: p = self.current()
        except Refused: self.drop('proposal'); return dict(rolled_back='a damaged proposal', now='incumbent')
        if not p: return dict(decision='already on the incumbent')
        self.revoke(p['id']); return dict(rolled_back=p['id'], now='incumbent')


def table(root, task, needs, c, base=None):
    """What the incumbent and each allowed order deliver for these lines, all measured on the same snapshot."""
    base = base or replay(root, task, None, c); on = [k for k in TASK_FEATURES if base['features'][k]]
    def result(r):
        got = [set(map(tuple, v)) for v in r['sent'].values()]
        return dict(status=status_of(needs, r, root, c), follow_ups=len({p for p, n in needs if any((p, n) not in g for g in got)}), bytes=sum(r['bytes'].values()))
    out = dict(features=base['features'], incumbent=result(base), orders={})
    for name in STRATEGIES:
        r = replay(root, task, dict(action=name, when=on, unless=[]), c) if on else base
        if r['snapshot'] != base['snapshot']: raise Refused('the folder changed during the comparison, run it again')
        out['orders'][name] = result(r)
    return out


def fires(rule, features): return bool(rule) and all(features[k] for k in rule['when']) and not any(features[k] for k in rule['unless'])


def under(rule, t): return t['orders'][rule['action']] if fires(rule, t['features']) else t['incumbent']


def candidates(events):
    """Rules suggested by the failures themselves: an action qualifies only if it would have moved the omitted
    evidence ahead of something that took its place. The conditions are what was observably true at the time."""
    found = {}
    for e in events:
        when = [k for k in TASK_FEATURES if e['measured']['features'][k]]
        for name, (key, _) in STRATEGIES.items():
            if when and e['consumers'] and all(any(key(o) < key(u) for u in e['consumers']) for o in e['omitted']):
                found.setdefault(name, []).append((when, e['id']))
    out = []
    for name, seen in sorted(found.items()):
        shared = [k for k in TASK_FEATURES if all(k in w for w, _ in seen)]        # only what all supporting failures have in common
        if shared: out.append((valid_rule(dict(action=name, when=shared, unless=[])), [i for _, i in seen]))
    return out


# Shipped synthetic cases for selection. The final evaluation lives in tools/learning and is never read here.
_PAGE = 'The library page explains when a reader may borrow a book, how the desk counts the weeks of a loan, and which reader may renew a book that others wait for. '
DEVELOPMENT = [
    dict(id='dev-crowded-code', task='Ask both to review whether the lending renew function refuses a reader when others wait for the book and the desk counts the weeks of the loan.',
         files={'lending.py': 'def renew(waiting):\n    return waiting <= 1\n', 'test_lending.py': 'from lending import renew\nassert not renew(1)\n',
                **{f'pages/p{i}.md': '\n'.join(f'Part {i}.{k}. ' + _PAGE for k in range(6)) + '\n' for i in range(9)}},
         needs=[['lending.py', 2], ['test_lending.py', 2]]),
    dict(id='dev-prose-question', task='Ask both to review whether the opening notice promises the same weekend hours as the visitor sheet.',
         files={'notice.md': '# Opening notice\nThe weekend hours must be 10 to 16.\n', 'sheet.md': '# Visitor sheet\nThe weekend hours must be 11 to 15.\n', 'render.py': 'def render(pages):\n    return pages\n',
                **{f'pages/p{i}.md': '\n'.join(f'Part {i}.{k}. A picture of the reading room. ' for k in range(8)) + '\n' for i in range(4)}},
         needs=[['notice.md', 2], ['sheet.md', 2]]),
    dict(id='dev-small', task='Ask both to review whether the fee function refuses a negative number.', files={'fee.py': 'def fee(number):\n    return number >= 0\n', 'test_fee.py': 'from fee import fee\nassert not fee(-1)\n'},
         needs=[['fee.py', 2], ['test_fee.py', 2]]),
]


def command(store, root, action, caller='claude', task='', evidence=(), source='', key=''):
    b = Book(store, root, caller)
    if action == 'observe': return b.observe(task, evidence, source)
    if action == 'compare': return b.compare(task)
    if action == 'retract': return b.retract(key)
    return {'status': b.status, 'cycle': b.cycle, 'inspect': b.inspect, 'rollback': b.rollback}[action]()
