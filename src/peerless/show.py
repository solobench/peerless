"""Plain terminal output. Decision first, then the exact gap, then one next step. No color is ever needed to read it."""
import os, shlex, shutil, sys, textwrap, time
from .decision import name, join
from .progress import WORDS, line as line_of

MARK = dict(verified='OK', changes_requested='STOP', stale='OLD', incomplete='OPEN', waived='WAIVED', unavailable='ERROR', nothing_staged='--')
TONE = dict(verified='32', changes_requested='31', stale='33', incomplete='33', waived='35', unavailable='31', nothing_staged='2')


def color(stream=None):
    s = stream or sys.stdout
    return s.isatty() and not os.environ.get('NO_COLOR') and os.environ.get('TERM') != 'dumb'


def width(): return max(40, min(100, shutil.get_terminal_size((80, 24)).columns))


def paint(text, code, on): return f'\033[{code}m{text}\033[0m' if on else text


def wrap(text, indent='', w=None, first=None):
    return textwrap.fill(str(text), w or width(), initial_indent=indent if first is None else first, subsequent_indent=indent, break_long_words=False, break_on_hyphens=False)


def ago(t):
    if not t: return 'never'
    s = max(0, int(time.time() - t))
    return 'just now' if s < 60 else f'{s // 60} min ago' if s < 3600 else f'{s // 3600} h ago' if s < 172800 else f'{s // 86400} days ago'


def sentence(d):
    """What was seen where, in one or two sentences."""
    parts = []; side = {'staged': 'staged', 'working': 'working', 'commit': 'committed'}.get(d['scope'], 'proposed')
    for c in d['checks'][:3]:
        if c['state'] in ('passed', 'failed', 'flaky'): parts.append(f"{c['name']} {'is flaky' if c['state'] == 'flaky' else c['state']} on {side} version {d['version']}.")
        elif c.get('last'): parts.append(f"{c['name']} {c['last']} on {'the working files' if c.get('on') == 'working' and side != 'working' else 'version ' + str(c.get('version'))}, not on this version.")
    by = {}
    for r in d['reviewers']:
        if r.get('version'): by.setdefault(r['version'], []).append(name(r['reviewer']))
    for v, who in by.items(): parts.append(f"{join(who)} saw version {v}.")
    absent = [name(r['reviewer']) for r in d['reviewers'] if not r.get('version')]
    if absent: parts.append(f"No answer from {join(absent)}.")
    return ' '.join(parts)


def next_step(d):
    codes = {r['code'] for r in d['reasons']}; out = d['decision']; s = '' if d['scope'] == 'staged' else ' --scope ' + d['scope']
    if out == 'unavailable' and any('UTF-8' in r['text'] for r in d['reasons']): return 'Rename that file, then: peerless status'
    if out == 'unavailable': return 'Open a folder inside a Git repository, or use: peerless ask "your question"'
    if d.get('unreadable'): return 'look at it yourself. Your own tests still run on it: peerless test'
    if out == 'nothing_staged': return f'git add <files>, or look at the {d["unstaged"]} unstaged files: peerless status --scope working' if d.get('unstaged') else 'git add <files>, then: peerless status'
    if 'waiting' in codes: return 'peerless live     watch the answers arrive'
    if 'check_failed' in codes:
        bad = next((c['name'] for c in d['checks'] if c['state'] == 'failed' and not c.get('saved')), '')
        return 'Fix the failing check, stage the fix, then: peerless test' + s + (f'. If it was only a try: peerless test {shlex.quote(bad)} --set-aside "why"' if bad else '')
    if (d.get('progress') or {}).get('stop'): return d['progress']['stop']['next']
    if 'finding_open' in codes: return 'Fix or reject the finding. To see the evidence: peerless findings'
    if 'never_reviewed' in codes: return f'peerless review{s}     shows what would be sent before anything is sent'
    never = [m for r in d['reviewers'] if r['state'] == 'partial' for m in r.get('missing') or [] if ': not sent, ' in str(m)] + [r['failed'] for r in d['reviewers'] if ('only file permissions' in str(r.get('failed')) or 'no text changed' in str(r.get('failed')))]
    if never and not codes & {'reviewed_older_version'}: return 'Asking again sends no more than this. Look at it yourself, then: peerless waive --reason "why"' + (' (a text file can also be saved as UTF-8 and staged again)' if any('UTF-8' in m for m in never) else '')
    if 'reviewer_gave_no_opinion' in codes: return f'peerless findings     read what they said, then ask again with a clearer question: peerless review{s} --task "..."'
    if any('sign-in' in str(r.get('failed')) for r in d['reviewers']): return 'peerless setup     shows who is signed in and how to sign in. Then: peerless review' + s
    if codes & {'reviewed_older_version', 'reviewer_missing', 'partial_evidence'}: return f'peerless review{s}     preview the new version and ask again'
    if 'recheck_pending' in codes: return f'peerless recheck{s}     ask one reviewer whether the earlier issue is gone'
    if 'check_missing' in codes: return 'peerless test' + s
    if out == 'verified': return 'git commit     this version was reviewed. A later edit, hook or other folder is not covered'
    return 'peerless status --json     all reasons'


def standing(d, on=None, w=None, sent=(), tests=False):
    on = color() if on is None else on; w = w or width(); out = []
    if tests and d['tests_only'] and d['decision'] != 'verified': out.append(paint('OK  Your tests pass on exactly this version. Nobody reviewed it', '1;' + TONE['verified'], on))
    else: out.append(paint(f"{MARK[d['decision']]}  {d['headline']}", '1;' + TONE[d['decision']], on))
    if d.get('simulated'): out.append(paint('SIMULATED REVIEWERS, offline example', '1;35', on))
    line = sentence(d)
    if line: out.append(wrap(line, w=w))
    if d.get('waiver'): out.append(wrap(f"Waived by you: {d['waiver']['reason']}. Without the waiver: {d['underlying'].replace('_', ' ')}.", w=w))
    if d.get('working_differs') and d['decision'] != 'nothing_staged':
        n = [x['path'] for x in d['working_differs']]; out.append(wrap(f"Staged and working files differ: {', '.join(n[:3])}{' and more' if len(n) > 3 else ''}. This is about what is staged.", w=w))
    if d['changed']: out.append(wrap(f"Changed since the last review: {', '.join(d['changed'][:4])}" + (f" and {len(d['changed']) - 4} more" if len(d['changed']) > 4 else ''), w=w))
    p = d.get('progress')
    if p and line_of(p): out.append(wrap(line_of(p), w=w))
    if p and p['stop']: out.append(wrap(p['stop']['text'], w=w))
    shown = [r for r in d['reasons'] if not r.get('informational')]
    if shown:
        out.append('')
        known = {k['id']: k for k in d['findings']}; mine = [r for r in shown if r.get('finding') in known]; rest = [r for r in shown if r not in mine]; left = max(0, len(rest) - 6)
        for head, kinds in HEADS[:2]:          # what is shown to be true comes first. A serious one is never cut
            rows = [r for r in mine if known[r['finding']].get('proof') in kinds]
            if rows: out.append(f'  {head} ({len(rows)})')
            for i, r in enumerate(rows):
                k = known[r['finding']]
                if i < 6 or k['severity'] in ('critical', 'high'): out.append(wrap(f"{r['text']}. {proof(k)}", '    ', w, '  - '))
                else: left += 1
        for r in rest[:6]: out.append(wrap(r['text'], '    ', w, '  - '))
        if left: out.append(f'    and {left} more, see peerless status --json')
    for r in d['reasons']:
        if r.get('informational'): out.append(wrap(r['text'], '    ', w, '  . '))
    out += ['', paint('Next  ', '1', on) + wrap('git commit, or for a second opinion: peerless review' if tests and d['tests_only'] and d['decision'] != 'verified' else next_step(d), '      ', w, '').lstrip()]
    n = len(d.get('changes', [])); what = {'staged': 'staged changes in this folder', 'working': 'working files in this folder', 'commit': 'committed content of this folder'}.get(d['scope'], d['scope'])
    out.append(paint(wrap(f"Scope: {what}, {n} file{'s' if n != 1 else ''}, seen {time.strftime('%H:%M:%S', time.localtime(d['observed'])) if d.get('observed') else 'never'}. " + (f"Excerpts were sent to {join(name(p) for p in sent)}." if sent else 'No assistant was reached, so nothing was sent.' if sent is None else 'Local check, nothing was sent.'), w=w), '2', on))
    return '\n'.join(out)


HEADS = (('Confirmed', ('test', 'two')), ('Not confirmed yet', ('one',)), ('Closed or set aside', ('done',)))


def proof(k):
    """Why a finding counts as confirmed, or not yet. Two assistants agreeing after reading each other is not two reports."""
    if k.get('proof') == 'test': return 'Its check fails on this version'
    if k.get('proof') == 'two': return f"Reported separately by {join(k['alone'])}"
    return ('Named by two, but not separately on this version' if len(k['by']) > 1 else 'One reviewer only') + (', and its check passes' if k['reproduces'].startswith('no,') else '')


def findings(d, on=None, w=None):
    on = color() if on is None else on; w = w or width(); out = []
    if not d['findings']: return 'No review has run yet, so there are no findings. Next: peerless review' if not any(r.get('version') for r in d['reviewers']) else 'No findings were reported for this task.'
    rows = (d.get('progress') or {}).get('rounds') or []; last = {i: w_ for k, w_ in WORDS.items() for i in (rows[-1][k] if len(rows) > 1 else [])}
    for head, kinds in HEADS:
      group = [k for k in d['findings'] if k.get('proof', 'one') in kinds]
      if group: out += [paint(f'{head} ({len(group)})', '1', on), '']
      for k in group:
        out.append(paint(f"{k['id']}  {k['severity']}", '1', on) + f"  {k['path']}:{k['line']}")
        out.append(wrap(k['issue'], '    ', w))
        out.append(wrap(f"Reported by {join(name(p) for p in k['by'])} on version {d['versions'].get(k['first'], '?')}.", '    ', w))
        out.append(wrap(f"Still happens?    {k['reproduces']}", '    ', w)); out.append(wrap(f"Independent view  {k['state']}", '    ', w))
        if k.get('proof') != 'done': out.append(wrap(f"Confirmed?        {proof(k)}", '    ', w))
        if k['id'] in last: out.append(wrap(f"Last round        {last[k['id']]}", '    ', w))
        if k.get('decided'): out.append(wrap(f"Your decision     {k['decided']['decision'].replace('_', ' ')}: {k['decided']['reason']}", '    ', w))
        if k.get('test'): out.append(wrap(f"Smallest check    {k['test']}", '    ', w))
        if k.get('possibly_same_as'): out.append(wrap(f"May be the same as {', '.join(k['possibly_same_as'])}. Use: peerless decide {k['id']} same-as ID", '    ', w))
        out.append('')
    out.append('Next  peerless recheck ID, or: peerless decide ID reject --reason "why"'); return '\n'.join(out)


def check(r, on=None):
    on = color() if on is None else on
    good = r['outcome'] == 'passed'
    head = paint({'passed': 'PASSED', 'failed': 'FAILED', 'error': 'DID NOT RUN' if 'never ran' in r['why'] or 'not found' in r['why'] else 'STOPPED'}[r['outcome']], '1;32' if good else '1;31', on)
    where = {'staged': 'the staged files' if r.get('files') or r.get('omitted') else 'the last commit, because nothing is staged', 'working': 'the working files', 'commit': 'the committed files'}.get(r['target'], r['target'])
    out = [f"{head}  {r['name']}  on {where}, {r['seconds']} s"]
    if r['why']: out.append(wrap(r['why'], '  '))
    if r.get('absent'): out.append(wrap(f"Not in the copy, because it is a submodule, a conflict or leads elsewhere: {', '.join(r['absent'][:4])}" + (f" and {len(r['absent']) - 4} more" if len(r['absent']) > 4 else ''), '  '))
    if r['mixed'] and r['environment'] != 'mixed': out.append(wrap('With these from your working folder, which Git ignores: ' + ', '.join(r['mixed']), '  '))
    elif r['mixed']: out.append(wrap('These were copied from your working folder, so this run does not prove the staged version alone: ' + ', '.join(r['mixed']), '  '))
    if not good and r['tail']: out += ['  ' + l for l in r['tail'].splitlines()[-12:]]
    if not good and r.get('hint'): out.append(wrap(r['hint'], '  '))
    out.append(paint(f"  {r['isolation']}. Your own files were not touched.", '2', on)); return '\n'.join(out)


def preview(p, on=None, w=None):
    on = color() if on is None else on; w = w or width()
    out = [paint('Nothing has been sent yet', '1', on), wrap(f"Scope: {p['scope_text']}", w=w)]
    for x in p['files'][:12]: out.append(f"  {x['change']:9} {x['path']}" + (f"  ({x['lines']} changed line{'' if x['lines'] == 1 else 's'})" if x.get('lines') else ''))
    if len(p['files']) > 12: out.append(f"  and {len(p['files']) - 12} more")
    for o in p['omitted'][:6]: out.append(wrap(f"not sent: {o.get('path') or str(o.get('count')) + ' files'}, {o['reason']}", '    ', w, '  '))
    out.append('')
    for r in p['reviewers']: out.append(f"  {name(r['reviewer']):7} {r['model'] or 'model unknown'}" + (f"  {r['problem']}" if r.get('problem') else f"  about {r['tokens']:,} tokens")); r.get('why') and out.append(wrap(f"why: {r['why']}", '          ', w))
    for r in p.get('away') or []: out.append(wrap(f"Not asked: {name(r['reviewer'])} is {r['problem']}", '    ', w, '  '))
    if any(r.get('solo') for r in p['reviewers']): out.append(wrap(('No other assistant can answer now' if p.get('away') else 'This is the only assistant here') + ', so a fresh session of it reviews, without your chat. A different assistant would be a stronger second opinion.', '  ', w, '  '))
    out.append(wrap(f"Goes to: {join(p['destinations'])}. Planned calls: {p['calls']}, at most {p['limit']}. Cost: {p['cost']}", w=w))
    out.append(wrap(f"Protection: {p['protection']}", w=w))
    ok = [r['tokens'] for r in p['reviewers'] if r.get('tokens')]; full = p.get('whole_file_tokens')
    if ok and full: out.append(wrap(f"Size: about {max(ok):,} tokens each, instructions included. The changed files in full would be about {full:,}" + ('' if full > max(ok) else ', so nothing is saved this time') + '. Estimates.', w=w))
    if p.get('open_issues'): out.append(wrap(f"Also asks whether these are fixed: {', '.join(p['open_issues'])}", w=w))
    out += ['', paint('Next  ', '1', on) + p['confirm']]; return '\n'.join(out)
