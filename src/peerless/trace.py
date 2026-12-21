"""Which proof does each requirement have for this exact version? Links say how they are known, similarity is not proof."""
import re
from pathlib import Path
from . import decision, staged, track
from .evidence import Refused, root_of, scrub
from .journal import Journal

DYNAMIC = re.compile(r"""\b(?:getattr\(|importlib\b|__import__\(|eval\(|exec\(|globals\(\)|require\([^'"]|import\([^'"]|Reflect\.|dlsym\(|method_missing\b)""")


def declare(store, root, caller, requirement, path='', symbol='', check='', text='', run=''):
    """The user links a requirement to a file, a symbol or a check."""
    if not re.fullmatch(r'R\d{1,4}', requirement): raise Refused('requirements are named R1, R2 and so on')
    if path and (path.startswith('/') or '..' in Path(path).parts): raise Refused('name a path inside this folder')
    if scrub(text)[1]: raise Refused('the text looks like it contains private data')
    log = Journal(store, root, caller); run = log.current(label=run)
    if text: log.append(run, 'requirement.added', dict(requirement=requirement, text=text[:400]))
    if path or symbol or check: log.append(run, 'trace.declared', dict(requirement=requirement, path=path, symbol=symbol, covers=check))


def symbols(text):
    """name -> (first line, last line) for common languages. Good enough to locate, never used as proof."""
    out = {}; lines = text.splitlines(); starts = []
    for n, l in enumerate(lines, 1):
        m = re.match(r'^(\s*)(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:pub(?:\([\w:]+\))?\s+)?(?:def|class|function|func|fn|interface|struct|enum|trait|type|const)\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)', l)
        if m: starts.append((n, len(m[1].expandtabs(4)), m[2]))
    for i, (n, indent, name) in enumerate(starts):
        end = next((s - 1 for s, d, _ in starts[i + 1:] if d <= indent), len(lines))
        while end > n and not lines[end - 1].strip(): end -= 1
        out.setdefault(name, (n, end))
    return out


def graph(view):
    """Files that use a file, from imports and calls that can be read in the source. Dynamic use is reported, not guessed."""
    from . import memory
    texts = {}
    for p in view.scope.now:
        f = view.folder / p
        if f.is_file():
            try: texts[p] = f.read_text().splitlines()
            except UnicodeDecodeError: continue
    nodes = {p: memory.describe(p, t) for p, t in texts.items()}; deps = {p: set() for p in texts}; stems = {}
    for p in texts: stems.setdefault(Path(p).stem, []).append(p)
    names = {p: symbols('\n'.join(t)) for p, t in texts.items()}; defined = {}
    for p, s in names.items():
        for x in s: defined.setdefault(x, []).append(p)
    unsure = set()
    for p, t in texts.items():
        body = '\n'.join(t)
        for l in t:
            if not re.search(r'^\s*(?:import|from|use|using|#include|@import)\b|\brequire\s*\(|\bimport\s*\(|^\s*(?:export|\}).*\bfrom\b', l): continue
            for w in re.findall(r'[A-Za-z_][\w-]*', l):
                for q in stems.get(w, []):
                    if q != p: deps[p].add(q)
        if DYNAMIC.search(body): unsure.add(p)
        for x in set(re.findall(r'\b([A-Za-z_]\w{3,})\s*\(', body)):
            if len(defined.get(x, [])) == 1 and defined[x][0] != p: deps[p].add(defined[x][0])
    return dict(texts=texts, deps=deps, names=names, unsure=unsure, nodes=nodes)


def reach(deps, start, depth=3):
    """Everything that uses `start`, directly or through others."""
    seen, level = set(start), set(start); users = {}
    for p, ds in deps.items():
        for d in ds: users.setdefault(d, set()).add(p)
    for _ in range(depth): level = {u for p in level for u in users.get(p, ())} - seen; seen |= level
    return seen


def trace(store, root, caller='claude', side='staged', run='', select=''):
    """Requirements -> plan, files, symbols, reviewers, checks, candidate. `select` narrows to one symbol or path."""
    root = root_of(root); c = store.settings(root); log = Journal(store, root, caller); run = log.current(create=False, label=run); events = log.events(run) if run else []; d = track.standing(store, root, caller, side, run); live, _ = decision.facts(events); need = {}
    plan = next((e['data'] for e in reversed(live) if e['kind'] == 'plan.approved'), None)
    for r in (plan or {}).get('requirements', []): need[r['id']] = dict(id=r['id'], text=r['text'], links=[dict(kind='plan', target=f"{plan['path']} revision {plan['revision']}", basis='declared')], files=set(), symbols=set(), checks=set())
    for e in live:
        x = e['data']
        if e['kind'] == 'requirement.added': need.setdefault(x['requirement'], dict(id=x['requirement'], links=[], files=set(), symbols=set(), checks=set()))['text'] = x['text']
        elif e['kind'] == 'trace.declared':
            n = need.setdefault(x['requirement'], dict(id=x['requirement'], text='', links=[], files=set(), symbols=set(), checks=set()))
            for k, name in (('path', 'files'), ('symbol', 'symbols'), ('covers', 'checks')):
                if x.get(k) and x[k] not in n[name]: n[name].add(x[k]); n['links'].append(dict(kind={'path': 'file', 'symbol': 'symbol', 'covers': 'check'}[k], target=x[k], basis='declared'))
    for k in d['checks']:
        for r in k['covers']:
            if r in need and k['name'] not in need[r]['checks']: need[r]['checks'].add(k['name']); need[r]['links'].append(dict(kind='check', target=f"{k['name']}: {k['state']}", basis='observed'))
    changed = {x['path'] for x in d['changes']}; g = dict(texts={}, deps={}, names={}, unsure=set()); removed = []
    if d['decision'] != 'unavailable':
        with staged.View(root, c, side=side) as v: g = graph(v); removed = [x['path'] for x in v.scope.changes if x['change'] == 'deleted']
    hit = reach(g['deps'], changed) if changed else set(); symbols_at = {}
    for p, s in g['names'].items():
        for n in s: symbols_at.setdefault(n, []).append(p)
    answered = {}
    for e in live:
        if e['kind'] == 'review.answered': answered.setdefault(e['data'].get('identity'), {})[e['data']['reviewer']] = e
    proofs = [e['data'] for e in live if e['kind'] == 'check.finished']; out = []
    for n in need.values():
        where = set(n['files'])
        for s in n['symbols']:
            found = symbols_at.get(s, [])
            if len(found) == 1: where.add(found[0]); n['links'].append(dict(kind='file', target=f"{found[0]}:{g['names'][found[0]][s][0]}", basis='inferred from the definition of ' + s))
            else: n['links'].append(dict(kind='symbol', target=f"{s} is {'defined in several files' if found else 'no longer defined'}", basis='unknown'))
        inside = {p for p in g['texts'] if any(p == w or p.startswith(w.rstrip('/') + '/') for w in where)}; gone = [w for w in where if w in removed or not any(p == w or p.startswith(w.rstrip('/') + '/') for p in g['texts'])]
        touched = sorted(inside & changed); indirect = sorted((inside & hit) - changed); unsure = sorted(inside & g['unsure'])
        for p in indirect: n['links'].append(dict(kind='affected', target=f"{p} uses {', '.join(sorted(g['deps'].get(p, set()) & hit))[:120]}", basis='inferred from imports and calls'))
        for p in unsure: n['links'].append(dict(kind='affected', target=f'{p} loads code dynamically', basis='unknown'))
        now = [k for k in d['checks'] if k['name'] in n['checks'] or n['id'] in k['covers']]; passing = [k for k in now if k['state'] == 'passed']; failing = [k for k in now if k['state'] == 'failed']
        for p, e in answered.get(d['identity'], {}).items(): n['links'].append(dict(kind='reviewer', target=f"{decision.name(p)}: {e['data'].get('disposition')}, version {d['version']}", basis='observed'))
        was = [x for x in proofs if (n['id'] in x.get('covers', []) or x['name'] in n['checks']) and x['outcome'] == 'passed' and x.get('identity') != d['identity']]
        # An earlier proof still counts only when nothing this requirement depends on can have changed since.
        unaffected = bool(was) and bool(where) and not gone and not unsure and not touched and not indirect; missing = []
        if gone: missing.append('linked file is gone: ' + ', '.join(gone))
        if not where: missing.append('not linked to code')
        if not n['checks'] and not now: missing.append('no check')
        elif failing: missing.append('its check fails')
        elif not passing and not unaffected: missing.append('its check has not passed on this version' + (f", an earlier pass no longer counts because {', '.join(touched + indirect)[:160]} changed" if was and (touched or indirect) else ', and dynamic loading makes the effect unclear' if was and unsure else ''))
        if not answered.get(d['identity']): missing.append('no reviewer saw this version')
        state = 'broken' if failing or gone else 'proven' if passing else 'still proven' if unaffected else 'reopened' if was else 'open'
        text = {'broken': 'Broken: ' + '; '.join(missing), 'proven': 'Proven by a check on this version', 'still proven': 'An earlier check still counts: nothing it depends on changed', 'reopened': 'Needs a new check', 'open': 'Open'}[state]
        out.append(dict(id=n['id'], text=n.get('text', ''), state=state, state_text=text, links=n['links'], missing=missing, files=sorted(inside), affected_by=touched + indirect))
    if select:
        targets = {select} if select in g['texts'] else set(symbols_at.get(select, [])); area = reach(g['deps'], targets); out = [r for r in out if set(r['files']) & area or r['id'] == select]
        return dict(selected=select, found_in=sorted(targets), used_by=sorted(area - targets), requirements=out, reviewers=[r['reviewer'] for r in d['reviewers'] if r['state'] == 'current'], dynamic=sorted(area & g['unsure']), version=d['version'])
    linked = {p for r in out for p in r['files']}; return dict(requirements=sorted(out, key=lambda r: int(r['id'][1:])), version=d['version'], unlinked_changes=sorted(changed - linked), widen=sorted(hit - changed), dynamic=sorted(g['unsure'] & hit), plan=(plan or {}).get('path'))


def text(t):
    from . import show
    w = show.width(); out = []
    if 'selected' in t: out.append(show.wrap(f"{t['selected']} is in {', '.join(t['found_in']) or 'no reviewed file'}" + (f", used by {', '.join(t['used_by'][:8])}" if t['used_by'] else ''), w=w))
    for r in t['requirements']:
        out.append(f"{r['id']}  {r['state'].upper()}  {r['text'][:w - 22]}"); out += [show.wrap(f"{l['basis']:9} {l['kind']}: {l['target']}", '        ', w, '    ') for l in r['links']]; out += [show.wrap('missing: ' + m, '        ', w, '    ') for m in r['missing']]
    if not t['requirements']: out.append('No requirements yet. Add one: peerless trace add R1 "what must be true" --path src/file.py')
    if t.get('unlinked_changes'): out.append(show.wrap('Changed but linked to no requirement: ' + ', '.join(t['unlinked_changes'][:8]), '  ', w, ''))
    if t.get('widen'): out.append(show.wrap('Not changed, but they use what changed. Include them in a review: ' + ', '.join(t['widen'][:8]), '  ', w, ''))
    if t.get('dynamic'): out.append(show.wrap('Loads code dynamically, so the effect cannot be bounded: ' + ', '.join(t['dynamic'][:5]), '  ', w, ''))
    return '\n'.join(out)
