"""How much a review sends, compared with sending every changed file whole. Local arithmetic, no call to anyone.

Both sides use the same rough estimate, one token for three bytes. Peerless's own instructions and every later round count
as sent, while the whole files are counted without any instructions. So the difference is stated low, never high.
"""
import json, time
from . import staged
from .evidence import Refused, root_of

SENT = ('ok',)          # calls that never started sent nothing


def tokens(text): return (len(text.encode()) + 2) // 3


def whole(root, c, side='staged'):
    """Tokens of the changed files as they are now, each sent once in full. None if it cannot be told."""
    try:
        s = staged.Scope(root, c, side='working' if side in ('working', 'changes') else 'staged'); names = [x['path'] for x in s.changes if x['path'] in s.now]
        if not names: return None
        data = s.blobs([s.now[n][1] for n in names]); return sum((len(data[s.now[n][1]]) + 2) // 3 for n in names)
    except (Refused, OSError, KeyError, ValueError): return None


def left(a): return a.get('status', '') not in ('started', 'reserved') and not str(a.get('status', '')).startswith(('blocked', 'not ')) and a.get('estimated_input')


def report(store, root, caller, days=30):
    days = max(1, days); root = root_of(root); since = time.time() - days * 86400; rows, old = {}, 0; sent = full = reviews = 0
    with store.db() as db:
        project = store.bind(db, root, caller)['project']; jobs = [json.loads(r[0]) for r in db.execute('SELECT data FROM jobs WHERE project=?', (project,))]
    for j in jobs:
        calls = [a for a in j.get('calls', []) if left(a)]
        if j.get('created', 0) < since or j.get('scope') not in ('staged', 'changes') or not calls: continue
        if not j.get('whole_tokens'): old += 1; continue          # an older record, or a change that only deletes files
        who = {a['provider'] for a in calls}; reviews += 1; full += j['whole_tokens'] * len(who); sent += sum(a['estimated_input'] for a in calls)
        for p in who:
            r = rows.setdefault(p, dict(provider=p, reviews=0, sent_tokens=0, reported_input=0, unreported=0)); r['reviews'] += 1
            from . import meter
            for a in calls:
                if a['provider'] != p: continue
                n = meter.tokens(p, a.get('usage') or {}).get('input_total'); r['sent_tokens'] += a['estimated_input']; r['reported_input'] += n or 0; r['unreported'] += not n
    return dict(days=days, reviews=reviews, not_comparable=old, estimate='3 bytes per token', sent_tokens=sent, whole_file_tokens=full, not_sent_tokens=max(0, full - sent), more_than_files=max(0, sent - full), percent_not_sent=round(100 * (full - sent) / full) if full > sent else 0, assistants=sorted(rows.values(), key=lambda r: -r['sent_tokens']))


def text(d, name, wrap):
    n = lambda x: f'{x:,}'; out = [f"Last {d['days']} days, {d['reviews']} review{'' if d['reviews'] == 1 else 's'} in this folder", '']
    if not d['reviews']: return '\n'.join([f"Last {d['days']} days: nothing to compare yet in this folder." + (f" {d['not_comparable']} earlier review{' was' if d['not_comparable'] == 1 else 's were'} recorded without the size of the files." if d['not_comparable'] else ''), '', 'Next  peerless review     shows what would be sent, and the size of the whole files'])
    out += [f"  Sent                 about {n(d['sent_tokens'])} tokens", f"  Whole changed files  about {n(d['whole_file_tokens'])} tokens, had each reviewer got each file in full"]
    out.append(f"  Not sent             about {n(d['not_sent_tokens'])} tokens, {d['percent_not_sent']}% of the whole files" if d['not_sent_tokens'] else f"  Not sent             nothing. The changed files are small, so the instructions weighed {n(d['more_than_files'])} tokens more")
    out += ['', f"  {'':8} {'reviews':>7} {'sent':>10}   input reported by the provider"]
    for r in d['assistants']: out.append(f"  {name(r['provider']):8} {r['reviews']:>7} {n(r['sent_tokens']):>10}   " + ('not reported' if not r['reported_input'] else n(r['reported_input']) + (f", {r['unreported']} call{'' if r['unreported'] == 1 else 's'} not reported" if r['unreported'] else '')))
    out += ['', wrap('Estimates, at three bytes per token. "Sent" includes the instructions and every later round, the whole files are counted without any. The provider\'s own number also includes what its program adds. Fewer tokens is not proof of an equally good review.')]
    if d['not_comparable']: out.append(f"{d['not_comparable']} earlier review{' is' if d['not_comparable'] == 1 else 's are'} not counted: recorded without the size of the files.")
    return '\n'.join(out)


def why(provider, item, route, name, solo=False, named=False, author=''):
    """One true sentence: why this assistant, and why this model. The model follows the wording of the request, not the size of the change."""
    who = 'the only assistant here, in a fresh session' if solo else 'you named it' if named else f'not {name(author)}, which wrote or runs this' if author else 'installed here'
    if not item.get('model'): return who
    level = {'reading': 'its small model, for reading', 'bounded': 'its everyday model, for an ordinary request', 'complex': 'its strongest model, because the request reads as high-impact'}.get(route.get('tier'), 'model chosen by you')
    if item.get('fallback'): level = 'a fallback model, because the first choice is not offered'
    effort = item.get('effort') or ''; low = effort and item.get('target_effort') and effort != item['target_effort']
    return f"{who}; {level}" + (f", {effort} effort" if effort else '') + (f" (planned: {item['target_effort']})" if low else '')
