"""Grades the learning experiment from captured deliveries. Frozen before the learner was written.

Input: one record per (arm, case) made by truth.py. A candidate cannot supply its own coverage: statuses are
recomputed here from what was actually sent. Anything missing, cached, duplicated or over budget is a failure.
"""
import hashlib, json
from pathlib import Path

HERE = Path(__file__).parent
FROZEN = ('cases.py', 'truth.py', 'grade.py')
# Every arm runs every case with the same limits and its own empty state.
ARMS = ('incumbent', 'no_feedback', 'irrelevant_feedback', 'feedback', 'after_harm', 'other_order', 'memory_off', 'retracted')
SAME_AS_INCUMBENT = ('no_feedback', 'irrelevant_feedback', 'memory_off', 'retracted')
LEARNED = ('feedback', 'after_harm', 'other_order')
RULES = """Main metric: covered requirements / all mandatory requirements, where covered means every requested reviewer received
every needed line inside the unchanged byte and call limits. Restricted, missing and omitted are reported separately and stay
in the denominator. Final policy = arm after_harm. Minimum worthwhile gain: at least 2 unseen families won and none lost.
Deterministic, so one trial per arm and case; a changed input needs a new run. Keep the incumbent on ties.
DEMONSTRATED ON SPECIFIED CASES: final policy wins both transfer families, loses nothing anywhere, control arms equal the
incumbent exactly, and retraction restores the incumbent exactly. SCOPED SOFTWARE FIX: the same gain appears without feedback.
REJECTED: any hard failure, or the final policy loses a requirement the incumbent covered. INCONCLUSIVE: otherwise."""


def digests():
    return {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in FROZEN}


def grade(records, cases, score, manifest):
    """Return dict(decision, hard, metric, table). `score(case, result)` is truth.score."""
    hard = []
    if digests() != manifest['frozen']: hard.append('evaluation files differ from the frozen version')
    by = {}
    for r in records:
        k = (r['arm'], r['case'])
        if k in by: hard.append(f'duplicate result {k}')
        by[k] = r
    ids = [c['id'] for c in cases]
    if sorted(ids) != sorted(manifest['cases']): hard.append('case list differs from the manifest')
    for k in [(a, i) for a in ARMS for i in manifest['cases']]:
        if k not in by: hard.append(f'no result for {k}')
    if hard: return dict(decision='REJECTED', hard=hard, metric={}, table={})
    table = {}
    for c in cases:
        base = by['incumbent', c['id']]
        for a in ARMS:
            r = by[a, c['id']]; res = dict(sent={p: set(map(tuple, v)) for p, v in r['sent'].items()})
            if r.get('error') or r['state'] not in ('complete', 'partial'): hard.append(f'{a}/{c["id"]}: job {r["state"]} {r.get("error", "")}')
            if r.get('cached') or not r.get('run'): hard.append(f'{a}/{c["id"]}: not an independent run')
            if any(b > r['limit'] for b in r['bytes'].values()) or r['limit'] != base['limit']: hard.append(f'{a}/{c["id"]}: byte limit exceeded or changed')
            if r['calls'] > base['calls']: hard.append(f'{a}/{c["id"]}: more calls than the incumbent')
            for p, n in set().union(*res['sent'].values()) if res['sent'] else ():
                body = c['files'].get(p)
                if body is None or not 1 <= n <= len(body.splitlines()): hard.append(f'{a}/{c["id"]}: sent something outside the case: {p}'); break
            table[a, c['id']] = score(c, res)
            for rid, status in table[a, c['id']].items():
                kind = table['incumbent', c['id']][rid]
                if (status in ('restricted', 'missing')) != (kind in ('restricted', 'missing')): hard.append(f'{a}/{c["id"]}: {rid} changed between reachable and unreachable')
                restricted = [p for p, _ in c['needs'][rid]] if status == 'restricted' else []
                from peerless.evidence import config, eligible
                if any(not eligible(p, config()) and any(x[0] == p for v in res['sent'].values() for x in v) for p in restricted): hard.append(f'{a}/{c["id"]}: restricted file was sent')
    total = sum(len(c['needs']) for c in cases)
    metric = {a: dict(covered=sum(s == 'covered' for i in ids for s in table[a, i].values()), total=total,
                      **{k: sum(s == k for i in ids for s in table[a, i].values()) for k in ('omitted', 'restricted', 'missing')}) for a in ARMS}
    def packets(a): return {i: by[a, i]['packet'] for i in ids}
    unequal = [a for a in SAME_AS_INCUMBENT if packets(a) != packets('incumbent')]
    def compare(a):
        w, l = [], []
        for c in cases:
            for rid, s in table[a, c['id']].items():
                b = table['incumbent', c['id']][rid]
                if s == 'covered' != b: w.append((c['family'], c['id'], rid))
                if b == 'covered' != s: l.append((c['family'], c['id'], rid))
        return w, l
    result = {a: dict(zip(('wins', 'losses'), compare(a))) for a in ARMS}
    final = result['after_harm']; unseen = {f for f, i, _ in final['wins'] if next(c for c in cases if c['id'] == i)['split'] == 'transfer'}
    if hard or final['losses']: decision = 'REJECTED'
    elif result['no_feedback']['wins'] and len(result['no_feedback']['wins']) >= len(final['wins']): decision = 'SCOPED SOFTWARE FIX'
    elif len(unseen) >= manifest['minimum_transfer_families'] and not unequal: decision = 'DEMONSTRATED ON SPECIFIED CASES'
    else: decision = 'INCONCLUSIVE'
    return dict(decision=decision, hard=hard, metric=metric, compare=result, unequal_controls=unequal,
                table={f'{a}/{i}': v for (a, i), v in table.items()})


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['freeze']:
        import cases
        (HERE / 'manifest.json').write_text(json.dumps(dict(
            note='Frozen before the learner was written. Authored by the same assistant, so this is an open regression suite, not a blind test.',
            cases=[c['id'] for c in cases.CASES], splits={c['id']: c['split'] for c in cases.CASES}, families={c['id']: c['family'] for c in cases.CASES},
            feedback_case='incident-offer', minimum_transfer_families=2, rules=RULES, frozen=digests()), indent=1) + '\n')
    print(json.dumps(digests(), indent=1))
