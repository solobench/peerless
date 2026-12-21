"""What one review round changed compared with the rounds before it. A pure function over recorded events.

Nobody is asked and nothing is sent to work this out. An issue that nobody mentioned again is "not looked at",
never "solved": a missing comment can also mean a missing reviewer.
"""
from . import decision

ROUNDS = 5          # reviews of one task before a person should decide
TALKS = 3           # checks of one single claim
WORDS = dict(new='new', persisting='still there', reopened='came back', disputed='reviewers disagree', closed='closed', author_only='closed only by its own author', unassessed='not looked at')


def rounds(events, side='staged'):
    """Every review that got at least one usable answer, oldest first, with what each issue did in it."""
    live, _ = decision.facts(events); alias = {e['data']['id']: e['data']['same_as'] for e in live if e['kind'] == 'finding.linked'}

    def real(i):
        for _ in range(20):
            if i not in alias: return i
            i = alias[i]
        return i
    asked, order = {}, []
    for e in live:
        d = e['data']
        if d.get('scope', 'staged') != side: continue
        if e['kind'] == 'review.requested': asked[d['review']] = dict(review=d['review'], identity=d['identity'], wanted=list(d['reviewers']), focus=[real(x) for x in d.get('focus') or []], answers=[], missing=[]); order.append(d['review'])
        elif e['kind'] == 'review.answered' and d['review'] in asked: asked[d['review']]['answers'].append(d)
        elif e['kind'] == 'review.failed' and d['review'] in asked: asked[d['review']]['missing'].append(d['reviewer'])
    version = decision.revisions(events, {}); state, back, out = {}, {}, []
    for r in (asked[x] for x in order):
        if not r['answers']: continue
        says, gone = set(), {}
        other = [a for a in r['answers'] if a.get('identity') != r['identity']]; r['answers'] = [a for a in r['answers'] if a.get('identity') == r['identity']]          # an answer about another version says nothing about this one
        if not r['answers']: continue
        for a in r['answers']:
            says |= {real(f['id']) for f in a.get('findings', [])} | {real(c['id']) for c in a.get('closures', []) if c['status'] == 'persists'}
            for c in a.get('closures', []):
                if c['status'] == 'resolved': gone.setdefault(real(c['id']), []).append(a['reviewer'] not in a.get('authors', []))
        row = {k: [] for k in WORDS}
        for i in sorted(says | set(gone) | set(state)):
            was = state.get(i)
            if i in says and i in gone: kind, state[i] = 'disputed', 'open'
            elif i in says: kind = 'new' if was is None else 'persisting' if was == 'open' else 'reopened'; state[i] = 'open'
            elif i in gone: kind = 'closed' if any(gone[i]) else 'author_only'; state[i] = 'closed' if any(gone[i]) else 'open'
            elif was == 'open': kind = 'unassessed'
            else: continue
            if kind == 'reopened': back[i] = back.get(i, 0) + 1
            row[kind].append(i)
        gaps = [f"{decision.name(p)} did not answer" for p in r['missing'] if p not in {a['reviewer'] for a in r['answers']}] + [f"{decision.name(a['reviewer'])} saw only part of it" for a in r['answers'] if a.get('coverage', 'full') != 'full']
        gaps += [f"{decision.name(a['reviewer'])} saw another version" for a in other]
        if r['focus']: gaps.append('only ' + decision.join(r['focus']) + ' was asked about')
        elif out:
            before = {a['reviewer'] for a in asked[out[-1]['review']]['answers']} if not asked[out[-1]['review']]['focus'] else set()
            gaps += [f"{decision.name(p)} took part before and was not asked" for p in sorted(before - {a['reviewer'] for a in r['answers']} - set(r['missing']))]
        out.append(dict(round=len(out) + 1, review=r['review'], version=version.get(r['identity']), identity=r['identity'], reviewers=[a['reviewer'] for a in r['answers']], focus=r['focus'], comparable=not gaps, gaps=gaps, omitted=sorted({m for a in r['answers'] for m in a.get('missing', [])}), **row))
    return out, back


def stop(rows, back, d, limit=ROUNDS):
    """Why one more round would not help, and what would. None when another round can still change something."""
    if not rows or d['decision'] in ('verified', 'waived', 'nothing_staged', 'unavailable'): return None
    last = rows[-1]; open_ = [k for k in d['findings'] if k['blocking'] and k['state'] != 'set aside by you' and not k['state'].startswith('closed by')]; top = open_[0]['id'] if open_ else ''
    settle = f'peerless settle {top}     turn it into one test that decides' if top else 'peerless findings'
    flips = [i for i, n in sorted(back.items()) if n >= 2 and any(k['id'] == i for k in open_)]
    fresh = any(last[k] for k in ('new', 'reopened', 'closed', 'author_only'))          # the last round did bring something
    if flips: return dict(code='back_and_forth', text=f"{decision.join(flips)} was closed and came back {max(back[i] for i in flips)} times. Another opinion will not settle it.", next=f'peerless settle {flips[0]}     turn it into one test that decides')
    same = [r for r in rows if r['identity'] == last['identity']]
    if d['identity'] == last['identity']:
        if last['disputed']: return dict(code='disputed', text=f"Reviewers disagree about {decision.join(last['disputed'])} on this version.", next=f"peerless settle {last['disputed'][0]}     a test first. If none can decide: peerless challenge {last['disputed'][0]}")
        if last['omitted'] and not fresh and len(same) > 1 and same[-2]['omitted'] == last['omitted']: return dict(code='missing_evidence', text='The same evidence was missing twice: ' + '; '.join(last['omitted'][:2]) + '. Asking again will not change that.', next='peerless limits     see which rule withheld it')
        if len(same) > 1 and not fresh and same[-2]['omitted'] == last['omitted'] and set(last['reviewers']) <= {p for r in same[:-1] for p in r['reviewers']}: return dict(code='repeating', text='The last round repeated earlier answers about the same version.', next=settle if top else 'Decide yourself: peerless waive --reason "why", or change the code')
    since = next((n for n, r in enumerate(rows) if {k['id'] for k in open_} & {*r['new'], *r['reopened'], *r['persisting']}), len(rows)); used = len(rows) - since          # finished work does not count against the next change
    if used >= limit: return dict(code='round_limit', text=f'{used} rounds did not settle {top}. A person should decide what happens next.', next=settle if top else 'peerless findings')
    return None


def progress(events, d, limit=ROUNDS):
    rows, back = rounds(events, d['scope'] if d['scope'] in ('staged', 'working') else 'staged')
    return dict(schema=1, rounds=rows, stop=stop(rows, back, d, limit))


def line(p):
    """One sentence about the last round, or nothing while there is only one."""
    if len(p['rounds']) < 2: return ''
    r = p['rounds'][-1]; said = [f"{len(r[k])} {w}" for k, w in WORDS.items() if r[k]]
    return f"Round {r['round']}, version {r['version']}: {', '.join(said) or 'nothing new'}." + (f" Not fully comparable with the round before: {'; '.join(r['gaps'])}." if r['gaps'] else '')


def enough(p, d, chosen):
    """Text of the reason to ask a person before paying for another round. Someone new is always a reason to go on, and so is new code,
    except when the same issue already went back and forth or took all rounds."""
    s = p['stop']
    if not s: return ''
    if s['code'] in ('repeating', 'missing_evidence', 'disputed') and set(chosen) - {x for r in p['rounds'] if r['identity'] == d['identity'] for x in r['reviewers']}: return ''
    return s['text'] + ' Instead: ' + ' '.join(s['next'].split()) + '. To ask anyway, add --anyway'
