"""Plans that are reviewed and approved as exact bytes. One changed character and the approval no longer applies."""
import re, time
from pathlib import Path
from . import decision, live_evidence
from .evidence import Refused, digest, root_of, scrub
from .journal import Journal

SECTIONS = ('Goal', 'Acceptance checks', 'Approach', 'Files', 'Not included', 'Decisions', 'Assumptions and sources', 'Open questions', 'Commands', 'Undo')
NEEDED = ('Goal', 'Acceptance checks', 'Files', 'Commands', 'Undo')
PLAN = """# Plan: {title}

## Goal
{goal}

## Acceptance checks
- R1: (what must be true, observable from outside)

## Approach
(the smallest change that does it, and which callers, tests and shared state it touches)

## Files
- (path or folder that may change, one per line)

## Not included
- (what this plan leaves alone)

## Decisions
- (choice, the alternative, and why)

## Assumptions and sources
- Research: {research}
- (assumption, and where it was checked: file:line or link)

## Open questions
- (none, or a question with a recommended answer and what a wrong guess would cost)

## Commands
- (exact command that proves the acceptance checks)

## Undo
(how to go back)
"""
TEMPLATES = {
    'plan': ('PLAN.md', PLAN),
    'glossary': ('GLOSSARY.md', '# Glossary\n\nOne meaning per word. Add a word only when it is settled.\n\n| Word | Meaning here | Do not call it |\n|---|---|---|\n'),
    'decision': ('docs/decisions/0001-title.md', '# 0001: (title)\n\nStatus: proposed\nDate: {date}\n\n## Situation\n\n## Decision\n\n## Alternatives and why not\n\n## Consequences, and how to reverse it\n'),
    'context': ('CONTEXT.md', '# Context\n\n## What this project does\n\n## Parts and who calls them\n\n## Shared state and limits\n\n## How to test\n\n## Known traps\n'),
}


def read(root, path):
    root = root_of(root)
    if Path(path).is_absolute() or '..' in Path(path).parts or Path(path).suffix.lower() not in ('.md', '.txt', '.markdown'): raise Refused('a plan is a Markdown file inside this folder')
    with live_evidence.Resolver(root, dict(exclude=[], boundaries=[], registered=[])) as r: raw, _ = r.read(path)
    try: text = raw.decode('utf8')
    except UnicodeDecodeError: raise Refused('the plan is not valid UTF-8') from None
    return raw, text


def parse(text):
    """Sections, requirements, file boundaries and commands, plus what is still missing."""
    parts, name = {}, ''
    for l in text.splitlines():
        m = re.match(r'^##\s+(.+?)\s*$', l)
        if m: name = m[1]; parts[name] = []
        elif name: parts[name].append(l)
    get = lambda k: next((v for n, v in parts.items() if n.lower() == k.lower()), None); items = lambda k: [m[1].strip() for l in get(k) or [] if (m := re.match(r'^\s*[-*]\s+(.+)$', l)) and not re.match(r'^\(.*\)$', m[1].strip())]
    req = [dict(id=m[1], text=m[2].strip()) for x in items('Acceptance checks') if (m := re.match(r'^(R\d+)\s*[:.]\s*(.+)$', x)) and not m[2].strip().startswith('(')]
    files = [x.strip('`').split(' ')[0].strip('`') for x in items('Files')]; commands = [m[1] if (m := re.match(r'^`(.+)`', x)) else x for x in items('Commands')]; problems = []
    for k in NEEDED:
        body = [l for l in get(k) or [] if l.strip() and not re.match(r'^\s*(?:[-*]\s+)?(?:R\d+:\s*)?\(.*\)\s*$', l)]
        if not body: problems.append(f'"{k}" is empty or missing')
    ids = [r['id'] for r in req]
    if len(ids) != len(set(ids)): problems.append('two acceptance checks have the same number')
    if not req and '"Acceptance checks" is empty or missing' not in problems: problems.append('acceptance checks need numbers, like "- R1: ..."')
    if any(f.startswith('/') or '..' in f.split('/') for f in files): problems.append('"Files" must stay inside this folder')
    sources = '\n'.join(get('Assumptions and sources') or [])
    if re.search(r'Research:\s*(web|deep)', sources) and not re.search(r'https?://', sources): problems.append('research was requested but no source is linked')
    return dict(title=(re.search(r'^#\s+(?:Plan:\s*)?(.+)$', text, re.M) or [None, 'untitled'])[1][:80], requirements=req, files=files, commands=commands, problems=problems)


def context(root, c, words, limit=12):
    """Local starting points only: guidance, glossary, decisions, callers and tests that mention the topic. No network."""
    from .evidence import snapshot
    m, _, texts = snapshot(root_of(root), ' '.join(words), 'project', c); terms = [w.lower() for w in re.findall(r'\w{4,}', ' '.join(words))]; out = dict(guidance=[], decisions=[], code=[], tests=[])
    for path, lines in texts.items():
        low = path.lower(); hits = [i for i, l in enumerate(lines, 1) if any(t in l.lower() for t in terms)]
        if re.search(r'(?:^|/)(?:agents|claude|gemini|contributing|readme|glossary|context(?:-map)?|architecture)\.md$', low): out['guidance'].append(dict(path=path, mentions=len(hits)))
        elif re.search(r'(?:^|/)(?:adr|decisions?)/', low): out['decisions'].append(dict(path=path, mentions=len(hits)))
        elif hits: out['tests' if 'test' in low or 'spec' in low else 'code'].append(dict(path=path, line=hits[0], mentions=len(hits)))
    for k in out: out[k] = sorted(out[k], key=lambda x: (-x['mentions'], x['path']))[:limit]
    return out


def write(root, name, title='', goal='', research='local only', path=''):
    root = root_of(root); where, text = TEMPLATES[name]; target = root / (path or where)
    if target.exists() or target.is_symlink(): raise Refused(f'{target.relative_to(root)} already exists, it was not changed')
    if not target.resolve().is_relative_to(root): raise Refused('choose a path inside this folder')
    text = text.replace('{title}', title or 'untitled').replace('{goal}', goal or '(one sentence: who can do what afterwards)').replace('{research}', research).replace('{date}', time.strftime('%Y-%m-%d'))
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, 'x') as f: f.write(text)
    return str(target.relative_to(root))


def status(store, root, path='PLAN.md', caller='claude', label=''):
    """Where this plan stands for its current bytes."""
    raw, text = read(root, path); d = digest(raw); p = parse(text); log = Journal(store, root, caller); run = log.current(create=False, label=label); events = log.events(run) if run else []
    seen = [e for e in events if e['kind'] in ('plan.saved', 'plan.reviewed', 'plan.approved', 'plan.withdrawn') and e['data'].get('path') == path]
    revs = list(dict.fromkeys(e['data']['digest'] for e in seen if 'digest' in e['data'])); revision = revs.index(d) + 1 if d in revs else len(revs) + 1
    withdrawn = {e['data'].get('target') for e in seen if e['kind'] == 'plan.withdrawn'}; here = {}
    for e in seen:
        if e['kind'] == 'plan.reviewed' and e['data']['digest'] == d: here[e['data']['reviewer']] = e['data']
    approval = next((e for e in reversed(seen) if e['kind'] == 'plan.approved' and e['id'] not in withdrawn), None); valid = bool(approval and approval['data']['digest'] == d)
    yes = [r for r in here.values() if r['disposition'] == 'approve' and r['coverage'] == 'full' and not r['conflict']]; no = [r for r in here.values() if r['disposition'] in ('changes', 'blocked', 'invalid')]
    state = 'approved' if valid and approval['data']['reviewed'] else 'approved without review' if valid else 'changes requested' if no else 'ready to approve' if yes and not p['problems'] else 'edited after approval' if approval else 'needs review'
    return dict(path=path, digest=d, revision=revision, state=state, approved=valid, reviewed=valid and approval['data']['reviewed'], approval=approval['id'] if valid else None, title=p['title'], requirements=p['requirements'], files=p['files'], commands=p['commands'], problems=p['problems'],
                reviews=[{k: r.get(k) for k in ('reviewer', 'disposition', 'coverage', 'conflict', 'findings', 'verdict', 'limits')} for r in here.values()], earlier=[dict(reviewer=e['data']['reviewer'], revision=revs.index(e['data']['digest']) + 1, disposition=e['data']['disposition']) for e in seen if e['kind'] == 'plan.reviewed' and e['data']['digest'] != d], task=run)


def approve(store, root, path, caller='claude', unreviewed=False, label=''):
    """The user accepts these bytes. Without a full independent approval it stays marked as unreviewed for good."""
    s = status(store, root, path, caller, label); log = Journal(store, root, caller); run = log.current(label=label)
    if s['problems']: raise Refused('the plan is not complete: ' + '; '.join(s['problems']))
    good = [r for r in s['reviews'] if r['disposition'] == 'approve' and r['coverage'] == 'full' and not r['conflict']]; bad = [r for r in s['reviews'] if r not in good]
    if not unreviewed:
        if not s['reviews']: raise Refused('nobody independent has reviewed these exact bytes. Run: peerless plan review, or approve with --unreviewed')
        if bad: raise Refused('not every reviewer approved: ' + '; '.join(f"{decision.name(r['reviewer'])} {r['disposition']}" + (' with a contradicting answer' if r['conflict'] else ' on part of the plan' if r['coverage'] != 'full' else '') for r in bad))
    log.append(run, 'plan.approved', dict(path=path, digest=s['digest'], revision=s['revision'], reviewed=bool(good and not bad), requirements=s['requirements'], files=s['files'], commands=s['commands'], reviewers=[r['reviewer'] for r in good])); return status(store, root, path, caller, label)


def require(store, root, path, caller='claude', unreviewed=False, label=''):
    """Used before building: the approval must match the file on disk right now."""
    s = status(store, root, path, caller, label)
    if not s['approved']: raise Refused(f"this plan is not approved ({s['state']}). Run: peerless plan approve")
    if not s['reviewed'] and not unreviewed: raise Refused('this plan was approved without review. Repeat with --unreviewed to build it anyway')
    return s


def review_log(store, root, path, caller='claude', label=''):
    """Append-only history of the plan as Markdown."""
    log = Journal(store, root, caller); run = log.current(create=False, label=label); out = [f'# Review log: {path}', '']; revs = []
    for e in log.events(run) if run else []:
        d = e['data']
        if d.get('path') != path: continue
        if d.get('digest') and d['digest'] not in revs: revs.append(d['digest'])
        n = revs.index(d['digest']) + 1 if d.get('digest') else '-'; when = time.strftime('%Y-%m-%d %H:%M', time.localtime(e['at']))
        if e['kind'] == 'plan.reviewed': out += [f"- {when}, revision {n}: {decision.name(d['reviewer'])} says **{d['disposition']}**" + (' (contradicts its own findings)' if d['conflict'] else '') + (f", {d['missing']} lines not shown" if d['coverage'] != 'full' else '')] + [f"  - {f['severity']}: {f['issue']} (line {f['line']}). Fix: {f['fix']}" for f in d['findings']]
        if e['kind'] == 'plan.approved': out.append(f"- {when}, revision {n}: approved by you" + ('' if d['reviewed'] else ' **without review**'))
        if e['kind'] == 'plan.withdrawn': out.append(f'- {when}: approval withdrawn')
        if e['kind'] == 'plan.saved': out.append(f"- {when}, revision {n}: {d.get('note', 'saved')}")
    return '\n'.join(out) + '\n'


def subject(s, text): return dict(kind='plan', name='plan ' + s['path'], path=s['path'], digest=s['digest'], revision=s['revision'], lines=len(text.splitlines()))


def question(path, about=''):
    about = ' '.join(about.split())
    if len(about) > 900 or scrub(about)[1]: raise Refused('keep your question under 900 characters and free of private data')
    return TASK.format(path=path) + (f' The author adds, and wants an answer to it: {about}' if about else '')


TASK = 'Review this plan before anything is built: {path}. Decide whether it would reach its goal without breaking callers, tests, shared state or data. Check that every acceptance check can be observed, that the listed files are enough and not too many, that the commands prove the checks, and that it can be undone.'
