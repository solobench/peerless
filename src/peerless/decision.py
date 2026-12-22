"""One decision from recorded facts. Pure functions: the same events and the same content always give the same answer.

Three things are kept apart and never merged into a score: who answered for which version, whether that evidence is
current, and what the checks showed. Every surface (terminal, assistants, viewer, reports) prints this result.
"""
VERSION = 1
EXIT = dict(verified=0, unavailable=1, stale=3, incomplete=4, changes_requested=5, waived=6, nothing_staged=8)     # 2 is a usage error
BLOCKING = ('critical', 'high', 'medium')
HEADLINE = dict(verified='Reviewed, for exactly this version. No test was run', unavailable='Cannot read this version', stale='Latest change needs review', incomplete='Review is not finished',
                changes_requested='Changes requested', waived='Not fully reviewed, waived by you', nothing_staged='Nothing is staged in this folder')
TESTED = 'Reviewed and checked, for exactly this version'          # only when a test passed on it
UNASKED = 'Your tests pass on exactly this version. No review yet'
NAMES = dict(codex='Codex', claude='Claude', antigravity='Gemini', local='Local rules')


def name(p): return NAMES.get(p, p)
def join(xs): xs = list(xs); return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1] if xs else ''


def facts(events):
    """Order by sequence, drop repeats, and set aside what arrived after a cancellation or was revoked."""
    seen, out = set(), []
    for e in sorted(events, key=lambda e: e['seq']):
        if e['id'] not in seen: seen.add(e['id']); out.append(e)
    revoked = {e['data'].get('target') for e in out if e['kind'] == 'revoked'}
    stopped = {}
    for e in out:
        if e['kind'] == 'review.cancelled': stopped.setdefault(e['data'].get('review'), e['seq'])
    live, late = [], []
    for e in out:
        r = e['data'].get('review')
        if e['id'] in revoked or (r and r in revoked):
            late.append(dict(e, why='it was withdrawn'))
            if e['kind'] == 'review.answered': live.append(dict(e, kind='review.failed', data=dict(review=r, reviewer=e['data']['reviewer'], scope=e['data'].get('scope', 'staged'), identity=e['data'].get('identity'), cause='its answer was withdrawn')))
            elif e['kind'] == 'review.requested': live.append(e)
            continue
        if r in stopped and e['seq'] > stopped[r] and e['kind'].startswith('review.') and e['kind'] != 'review.cancelled': late.append(dict(e, why='arrived after it was cancelled')); continue
        live.append(e)
    return live, late


def revisions(events, scope):
    """A, B, C ... in the order versions were first seen, so people can talk about them."""
    order = []
    for e in events:
        i = e['data'].get('identity')
        if i and i not in order: order.append(i)
    if scope.get('identity') and scope['identity'] not in order: order.append(scope['identity'])
    def letter(n):
        s = ''
        while True:
            s = chr(65 + n % 26) + s; n = n // 26 - 1
            if n < 0: return s
    return {i: letter(n) for n, i in enumerate(order)}


def intact(snaps, broken, fixed, files):
    """Is everything that changed between the version with the issue and the version without it still as it was then?"""
    a, b = snaps.get(broken), snaps.get(fixed)
    if a is None or b is None: return False
    now = lambda f, p: ('as committed',) if p not in f else ('here', f[p][1] if f[p] else None)          # a deleted file is not the same as an unchanged one
    return all(now(files, p) == now(b, p) for p in set(a) | set(b) if now(a, p) != now(b, p))


def decide(events, scope, requirements=None):
    """scope: dict(state 'ok'|'empty'|'unavailable', scope, identity, files {path: [old, new]}, omitted [...], reason)"""
    live, late = facts(events); now = scope.get('identity'); rev = revisions(live, scope); side = scope.get('scope', 'staged')
    reasons = []; R = lambda code, text, **kw: reasons.append(dict(code=code, text=text, **kw))
    # --- reviewers: the latest full request names who must answer. A recheck of one finding never shortens that list.
    wanted, request, main, status, extras = [], None, None, {}, set()
    for e in live:
        d = e['data']
        if e['kind'] == 'review.requested' and d.get('scope', 'staged') == side:
            extra = d.get('extra') or set(d['reviewers']) <= {'local'}          # fixed rules and own programs come on top, they never replace an assistant
            if not d.get('focus'):
                # More reviewers for the same version are added. Only a request for a newer version starts a new list.
                if not extra and (not main or main['data'].get('identity') != d.get('identity')): wanted = list(dict.fromkeys([p for p in wanted if p in extras] + list(d['reviewers'])))
                extras.update(d['reviewers'] if extra else {'local'} & set(d['reviewers']))
                if not extra: main = e
                if set(d['reviewers']) - {'local'}: request = e
            for p in d['reviewers']:
                prior = status.get(p, {}); status[p] = dict(prior, pending=d['review'], pending_identity=d.get('identity'))
                if p not in wanted: wanted.append(p)
        elif e['kind'] == 'review.answered' and d.get('scope', 'staged') == side:
            s = status.setdefault(d['reviewer'], {})
            s.pop('pending', None); s.pop('failed', None); s['answer'] = e
            if not d.get('focus'): s['full'] = e
        elif e['kind'] == 'review.failed' and d.get('scope', 'staged') == side:
            s = status.setdefault(d['reviewer'], {}); s.pop('pending', None); s['failed'] = d
        elif e['kind'] in ('review.cancelled', 'review.finished'):
            for s in status.values():
                if s.get('pending') == d.get('review'): s.pop('pending'); s['failed'] = dict(cause='cancelled' if e['kind'].endswith('cancelled') else 'no answer', certain=True)
    reviewers = []
    for p in wanted:
        s = status.get(p, {}); full = s.get('full'); row = dict(reviewer=p, family=None, version=None, state='not asked', identity=None)
        if full:
            d = full['data']; current = d.get('identity') == now
            row.update(identity=d.get('identity'), version=rev.get(d.get('identity')), family=d.get('family'), model=d.get('model'), solo=bool(d.get('solo')), simulated=bool(d.get('simulated')), disposition=d.get('disposition'), at=full['at'],
                       state=('partial' if d.get('coverage') != 'full' else 'current') if current else 'older version', missing=d.get('missing', []), left_out=d.get('left_out', []))
        if row['state'] != 'current':
            if s.get('pending'): row.update(state='waiting', since=s.get('pending_identity'))
            elif s.get('failed') and (not full or full['data'].get('identity') != now): row.update(failed=s['failed'].get('cause'), accepted=s['failed'].get('accepted'), state='failed' if not full else row['state'])
        elif s.get('pending') and s.get('pending_identity') == now: row['again'] = True          # asked once more about this version, and the answer is still open
        reviewers.append(row)
    # --- checks: only a run on these exact bytes counts
    checks, runs, aside = [], {}, {}
    for e in live:
        if e['kind'] == 'check.finished': runs.setdefault(e['data']['check'], []).append(e); aside.pop(e['data']['check'], None)
        elif e['kind'] == 'check.set_aside' and runs.pop(e['data']['check'], None): aside[e['data']['check']] = e['data']          # by the user, with a reason, and always shown. A new run counts again
    for key, es in runs.items():
        last = es[-1]['data']; here = [e['data'] for e in es if e['data'].get('identity') == now]; outcomes = [d['outcome'] for d in here]
        row = dict(check=key, name=last.get('name', key), required=any(e['data'].get('required') for e in es), attempts=len(here), covers=sorted({c for e in es for c in e['data'].get('covers', [])}), absent=(here[-1] if here else last).get('absent', 0), environment=(here[-1] if here else last).get('environment'))
        if not here: row.update(state='not run on this version', last=last['outcome'], on=last.get('target'), version=rev.get(last.get('identity')))
        elif 'passed' in outcomes and 'failed' in outcomes: row.update(state='flaky')
        elif 'failed' in outcomes: row.update(state='failed')          # a later run that could not finish proves nothing
        elif outcomes[-1] == 'passed' and here[-1].get('environment') == 'mixed': row.update(state='passed with other files mixed in')
        else: row.update(state=outcomes[-1])
        checks.append(row)
    for need in requirements or []:                                        # a required check that never ran leaves no event, and an optional earlier run does not make it optional
        for row in checks:
            if row['check'] == need['check']: row.update(required=True, saved=True)
        if need['check'] not in runs: checks.append(dict(check=need['check'], name=need['name'], required=True, saved=True, attempts=0, covers=[], environment=None, state='not run on this version'))
    # --- findings: an issue stays until someone independent closes it on this content, or the user decides
    issues, alias = {}, {}
    for e in live:
        d = e['data']
        if e['kind'] == 'finding.linked': alias[d['id']] = d['same_as']
    def real(i):
        for _ in range(20):
            if i not in alias: return i
            i = alias[i]
        return i
    files = scope.get('files', {}); snaps = {e['data']['identity']: e['data'].get('files', {}) for e in live if e['kind'] == 'scope.seen'}; said = {}
    for e in live:
        d = e['data']
        if e['kind'] == 'review.answered' and d.get('scope', 'staged') == side:
            for f in d.get('findings', []):
                k = issues.setdefault(real(f['id']), dict(id=real(f['id']), path=f['path'], line=f['line'], severity=f['severity'], issue=f['issue'], test=f.get('test', ''), first=d.get('identity'), by=[], alone=[], closed=None, decided=None, reopened=False))
                if k['closed']: k['reopened'] = True
                said[(k['id'], d.get('identity'), d['reviewer'])] = 'open'
                k.update(path=f['path'], line=f['line'], last=d.get('identity'), content=f.get('content'), closed=None, severity=min(k['severity'], f['severity'], key=('critical', 'high', 'medium', 'low').index))
                if d['reviewer'] not in k['by']: k['by'].append(d['reviewer'])
                fam = d.get('family')          # said in the first round, before seeing anyone else's answer, about exactly this version
                if f.get('alone') and d.get('identity') == now and fam in ('OpenAI', 'Anthropic', 'Google') and fam not in k['alone']: k['alone'].append(fam)
                if f.get('unclear'): k['possibly_same_as'] = [real(x) for x in f['unclear']]
            for c in d.get('closures', []):
                k = issues.get(real(c['id']))
                if not k or c['status'] not in ('resolved', 'persists'): continue
                said[(k['id'], d.get('identity'), d['reviewer'])] = 'closed' if c['status'] == 'resolved' else 'open'
                if c['status'] == 'resolved' and any(v == 'open' and (i, at) == (k['id'], d.get('identity')) for (i, at, _), v in said.items()): k.update(last=d.get('identity'), disputed=d.get('identity'), closed=None)          # another reviewer still sees it on this version. The last word does not win
                elif c['status'] == 'resolved': k['closed'] = dict(was=k.get('last') or k['first'], by=d['reviewer'], identity=d.get('identity'), content=c.get('content'), independent=d['reviewer'] not in d.get('authors', []), solo=bool(d.get('solo')))
                else: k.update(last=d.get('identity'), closed=None, content=c.get('content'))
        elif e['kind'] == 'finding.decided' and real(d['id']) in issues: issues[real(d['id'])]['decided'] = dict(decision=d['decision'], reason=d.get('reason', ''), by=e['actor'])
    covering = {}
    for c in checks:
        for i in c['covers']: covering.setdefault(real(i), []).append(c)
    for k in issues.values():
        here = files.get(k['path'], [None, None])[1] if files else None
        same = lambda who: who and (who.get('identity') == now or who.get('content') and who.get('content') == here and intact(snaps, who.get('was'), who.get('identity'), files))
        tests = [c['state'] for c in covering.get(k['id'], [])]
        k['reproduces'] = 'no, its check passes' if tests and all(x == 'passed' for x in tests) else 'yes, its check fails' if 'failed' in tests else 'its check has not run on this version' if tests else 'no check is linked to it'
        if k['decided'] and k['decided']['decision'] in ('rejected', 'accepted_risk'): k['state'] = 'set aside by you'
        elif same(k['closed']): k['state'] = 'closed by ' + name(k['closed']['by']) + (', fresh session' if k['closed'].get('solo') else '') if k['closed']['independent'] else 'recheck by its own author only'
        elif k.get('last') == now: k['state'] = 'open'
        else: k['state'] = 'needs a recheck'
        k['blocking'] = k['severity'] in BLOCKING; shown = k['reproduces'].startswith('yes'); gone = k['reproduces'].startswith('no,')
        k['proof'] = 'done' if k['state'] == 'set aside by you' else 'test' if shown else 'done' if k['state'].startswith('closed by') else 'two' if len(k['alone']) > 1 and not gone else 'one'
    findings = sorted(issues.values(), key=lambda k: (('critical', 'high', 'medium', 'low').index(k['severity']), k['id']))
    # --- the decision
    current = [r for r in reviewers if r['state'] == 'current']; older = [r for r in reviewers if r['state'] == 'older version']
    opened = [k for k in findings if k['blocking'] and k['state'] == 'open']; pending = [k for k in findings if k['blocking'] and k['state'] in ('needs a recheck', 'recheck by its own author only')]
    failed = [c for c in checks if c['state'] == 'failed']; unproven = [c for c in checks if c['state'] == 'flaky' or c['required'] and c['state'] not in ('passed', 'failed')]
    asked = [r for r in current if r.get('disposition') in ('changes', 'blocked')]
    for k in opened: R('finding_open', f"{k['id']}: {k['issue']} ({k['path']}:{k['line']})", finding=k['id'])
    for c in failed: R('check_failed', f"{c['name']} fails on version {rev.get(now)}", check=c['check'])
    for r in asked:
        if r['disposition'] == 'changes' and not opened: R('reviewer_asks_for_changes', f"{name(r['reviewer'])} asks for changes", reviewer=r['reviewer'])
        if r['disposition'] == 'blocked': R('reviewer_could_not_judge', f"{name(r['reviewer'])} could not judge this version", reviewer=r['reviewer'])
    for r in current:
        if r.get('disposition') not in ('approve', 'changes', 'blocked') and r['reviewer'] not in extras: R('reviewer_gave_no_opinion', f"{name(r['reviewer'])} gave no opinion on this version", reviewer=r['reviewer'])
    for r in older: R('reviewed_older_version', f"{name(r['reviewer'])} saw version {r['version']}, not {rev.get(now)}" + (f". The new request ended with: {r['failed']}" if r.get('failed') else ''), reviewer=r['reviewer'])
    for r in reviewers:
        if r['state'] == 'partial': R('partial_evidence', f"{name(r['reviewer'])} did not receive everything: {join(str(x) for x in r['missing'][:3]) or 'some lines'}", reviewer=r['reviewer'])
        if r['state'] == 'waiting' or r.get('again'): R('waiting', f"waiting for {name(r['reviewer'])}", reviewer=r['reviewer'])
        if r['state'] in ('failed', 'not asked'): R('reviewer_missing', f"no answer from {name(r['reviewer'])}" + (f": {r['failed']}" if r.get('failed') else ''), reviewer=r['reviewer'])
    if not request and now: R('never_reviewed', 'no independent review was asked for')
    for k in pending: R('recheck_pending', f"{k['id']} was reported earlier and nobody independent has closed it. Still happens? {k['reproduces']}", finding=k['id'])
    for c in unproven:
        R('check_missing', f"{c['name']}: {c['state']}" + (f", last result was '{c['last']}' on {'the working files' if c.get('on') == 'working' else 'version ' + str(c.get('version'))}" if c.get('last') else ''), check=c['check'])
    for o in scope.get('omitted', []): R('not_covered', f"{o.get('path') or str(o.get('count')) + ' files'}: {o['reason']}")
    for c in checks:          # said, but no reason to refuse: many projects have a submodule that no test needs
        if c['state'] == 'passed' and c['absent']: reasons.append(dict(code='ran_without', text=f"{c['name']} ran without {c['absent']} file{'s' if c['absent'] > 1 else ''} or folder{'s' if c['absent'] > 1 else ''} that could not be copied, such as a submodule or a link that leads elsewhere. Tests alone are not enough then", informational=True))
    waiver = next((e for e in reversed(live) if e['kind'] == 'waived' and e['data'].get('identity') == now and now), None)
    codes = {r['code'] for r in reasons if not r.get('informational')}
    if scope.get('state') == 'unavailable': out = 'unavailable'; reasons = [dict(code='unavailable', text=scope.get('reason', 'unknown'))]
    elif scope.get('state') == 'empty': out = 'nothing_staged'; reasons = [dict(code='nothing_staged', text={'staged': 'the index has no changes in this folder', 'working': 'no working file differs from the last commit'}.get(side, 'this version changes nothing'))]
    elif codes & {'finding_open', 'check_failed', 'reviewer_asks_for_changes'}: out = 'changes_requested'
    elif older and not [r for r in current if r['reviewer'] != 'local']: out = 'stale'
    elif codes: out = 'incomplete'
    else: out = 'verified'
    proved = (out == 'incomplete' or out == 'nothing_staged' and bool(scope.get('omitted')) and not codes & {'check_missing', 'check_failed'}) and codes - {'not_covered'} == {'never_reviewed'} and any(c['state'] == 'passed' and not c['absent'] for c in checks)          # nobody was asked, and the tests pass
    underlying = out
    if waiver and out in ('changes_requested', 'stale', 'incomplete'): out = 'waived'
    if any(r.get('solo') and r['state'] == 'current' for r in reviewers): reasons.append(dict(code='same_assistant', text='the review came from a fresh session of the same assistant. A different assistant would be a stronger second opinion', informational=True))
    if out not in ('nothing_staged', 'unavailable'):
        for text in dict.fromkeys(f"{d['name']} was set aside by you: {d['reason']}" for d in aside.values()): reasons.append(dict(code='check_set_aside', text=text, informational=True))
    for e in late: reasons.append(dict(code='ignored_late_result', text=f"{name(e['data'].get('reviewer', ''))} result was not used: {e['why']}".strip(), informational=True))
    for e in live:
        if e['kind'] == 'imported': reasons.append(dict(code='unsigned_report', text='an imported report is listed as advice only', informational=True))
    last = next((r['identity'] for r in sorted(reviewers, key=lambda r: r.get('at') or 0, reverse=True) if r['identity']), None)
    return dict(schema=VERSION, simulated=any(r.get('simulated') for r in reviewers), decision=out, exit=EXIT[out], underlying=underlying, headline=TESTED if out == 'verified' and any(c['state'] == 'passed' for c in checks) else UNASKED if proved and out == 'incomplete' else HEADLINE[out], tests_only=proved or out == 'verified' and any(c['state'] == 'passed' for c in checks), scope=side, identity=now, version=rev.get(now), observed=scope.get('observed'),
                reasons=reasons, reviewers=reviewers, checks=checks, findings=findings, changed=changed_since(live, last, scope) if last and last != now else [],
                waiver=dict(reason=waiver['data'].get('reason', ''), by=waiver['actor']) if waiver else None, versions=rev,
                dimensions=dict(answers='all' if reviewers and len(current) == len(reviewers) else 'some' if current else 'none', evidence='current' if current and not older else 'mixed' if current else 'old' if older else 'none',
                                checks='failing' if failed else 'unproven' if unproven else 'passing' if any(c['state'] == 'passed' for c in checks) else 'none'))


def changed_since(events, identity, scope):
    """Paths whose content differs between the last reviewed version and now."""
    old = next((e['data'].get('files') for e in reversed(events) if e['data'].get('identity') == identity and e['data'].get('files') is not None), None)
    if old is None: return []
    new = scope.get('files', {}); pick = lambda m, p: (m.get(p) or [None, None])[1]
    return sorted(p for p in set(old) | set(new) if pick(old, p) != pick(new, p))
