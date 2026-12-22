"""What would a review cost in calls and cover in lines, before anything is spent. Local only."""
from . import brief, decision, meter, planner, staged, track
from .evidence import Refused, digest, pack, root_of, snapshot
from .journal import Journal

KINDS = ('two blind reviewers', 'one named reviewer', 'affected issues only', 'targeted debate', 'every page of a large change')


def packets(root, c, side, task, caller, seats, mode):
    """The real packets for these reviewers, and which changed lines each one would miss."""
    with staged.View(root, c, side=side) as v:
        if not v.scope.changes: raise Refused(staged.nothing(side, v.scope.omitted))
        from . import memory
        route = planner.classify(task, caller, mode, seats[0] if len(seats) == 1 else '', False, False, False, 'changes', 'both' if len(seats) > 1 else 'single'); route['peers'] = seats
        m, ev, texts = snapshot(v.folder, task, 'changes', v.settings); m['project'] = 'preview'; nodes = {k: memory.describe(k, t) for k, t in texts.items()}; target = meter.settings()['envelopes'][route['route']][0]
        packet = memory.packet(ev, m, texts, nodes, {k: set() for k in nodes}, set(), task, target, route['impact'] == 'critical'); compiled = brief.compile_packet(task, route, m, packet, caller, seats); out = {}
        for p in seats:
            e = brief.deliver(compiled, p, packet); e['evidence'] |= dict(also_changed=staged.unseen(v.scope)) if v.scope.notes else {}; j = {}; track.delivered(j, p, e); missing = track.coverage(v.lines, j['packets'][p], v.scope, m.get('removed'), texts); out[p] = dict(bytes=len(pack(e['evidence']).encode()), tokens=len(pack(e['evidence']).encode()) // 3 + 850, missing=missing, packet=digest(pack(e['evidence'])), files=sorted(j['packets'][p]['files']))
        return v.scope, out, meter.settings()['envelopes'][route['route']], m['batches'], v.describe()['omitted']


def seen_times(events):
    by = {}
    for e in events:
        if e['kind'] == 'call.finished' and e['data'].get('status') == 'ok' and e['data'].get('seconds'): by.setdefault(e['data']['reviewer'], []).append(e['data']['seconds'])
    return by


def options(store, root, caller, seats, side='staged', run='', max_calls=0, task=''):
    root = root_of(root); c = store.settings(root); log = Journal(store, root, caller); run = log.current(create=False, label=run); events = log.events(run) if run else []; d = track.standing(store, root, caller, side, run); task = task or 'Review this change. Decide whether it is correct and complete.'
    named = seats[:1]; both = seats[:2]; times = seen_times(events); answered = {r['reviewer'] for r in d['reviewers'] if r['state'] == 'current'}; left = max_calls or c['calls']; out = []
    scope, pair_, env2, pages, omitted = packets(root, c, side, task, caller, both, 'standard'); _, one, env1, _, _ = packets(root, c, side, task, caller, named, 'auto'); issues = [f for f in d['findings'] if f['blocking'] and f['state'] in ('open', 'needs a recheck')]
    def wait(ps, rounds=1):
        known = [t for p in ps for t in times.get(p, [])]
        return dict(seen=len(known), from_seconds=min(known) * 1, to_seconds=max(known) * rounds) if known else None
    def row(kind, ps, sent, least, most, unresolved, note=''):
        miss = sorted({m for p in ps for m in sent.get(p, {}).get('missing', [])}); short = least > left
        out.append(dict(option=kind, reviewers=ps, sends=sum(x['bytes'] for p, x in sent.items() if p in ps), tokens_about=sum(x['tokens'] for p, x in sent.items() if p in ps), covers_every_changed_line=not miss, misses=miss[:6], not_covered=[o.get('path') or f"{o.get('count')} files" for o in omitted], calls=[least, most], time=wait(ps, 2 if most > least else 1), leaves_open=unresolved, possible=not short, shortfall=f'needs at least {least} calls, the limit is {left}' if short else '', note=note))
    if len(both) > 1: row('two blind reviewers', both, pair_, 2, min(env2[2], left), ['whether earlier issues are closed'] if issues else [], 'Already answered for exactly this version: ' + decision.join(decision.name(p) for p in both if p in answered) if answered & set(both) else '')
    row('one named reviewer', named, one, 1, min(env1[2], left), ['a second independent view'] + (['whether earlier issues are closed'] if issues else []), f'{decision.name(named[0])} already answered for exactly this version. Ask again only if you want a fresh look' if named[0] in answered else '')
    if issues: row('affected issues only', named, one, 1, 1, ['anything outside ' + ', '.join(sorted({f['path'] for f in issues})[:4]), 'the whole change is not certified by this'], 'Checks: ' + ', '.join(f['id'] for f in issues))
    split = {r.get('disposition') for r in d['reviewers'] if r['state'] == 'current'} >= {'approve', 'changes'}
    if issues and split: row('targeted debate', both, pair_, 1, 1, ['a test could settle it without a call: peerless settle ' + issues[0]['id']], 'One outside check of the disputed claim')
    if pages > 1: row('every page of a large change', both, pair_, 2 * pages, 2 * pages, [], f'The change needs {pages} pages. The other options leave part of it out')
    missing_one = [p for p in both if p not in answered]; cheapest = None
    if answered and missing_one: cheapest = f"Only {decision.name(missing_one[0])} is missing. Continue with: peerless review --with {'gemini' if missing_one[0] == 'antigravity' else missing_one[0]}"
    return dict(version=d['version'], options=out, limit=left, price='unknown. These assistants use your own plan. The call limit is enforced, money is not tracked', cheapest_continuation=cheapest, model_calls=0, note='Sizes are what would be sent. They do not predict answers or savings.')


def text(o):
    from . import show
    w = show.width(); out = [f"Version {o['version']}. Limit: {o['limit']} calls. Price: {o['price']}.", '']
    for x in o['options']:
        out.append(f"{x['option']}: {decision.join(decision.name(p) for p in x['reviewers'])}"); out.append(f"  calls {x['calls'][0]} to {x['calls'][1]}, about {x['tokens_about']:,} tokens of input" + (f", {x['time']['from_seconds']:.0f} to {x['time']['to_seconds']:.0f} s seen before ({x['time']['seen']} calls)" if x['time'] else ', time unknown'))
        out.append('  covers every changed line' if x['covers_every_changed_line'] else show.wrap('misses ' + '; '.join(x['misses']), '    ', w, '  ')); out += [show.wrap('leaves open: ' + '; '.join(x['leaves_open']), '    ', w, '  ')] if x['leaves_open'] else []
        if x['shortfall']: out.append('  NOT POSSIBLE: ' + x['shortfall'])
        if x['note']: out.append(show.wrap(x['note'], '    ', w, '  '))
    return '\n'.join(out + ([''] + [show.wrap(o['cheapest_continuation'], w=w)] if o['cheapest_continuation'] else []) + ['', o['note'] + ' Nothing was sent.'])
