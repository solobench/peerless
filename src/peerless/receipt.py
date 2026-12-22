"""A review result that can travel without the project.

The file names no path and contains no plain fingerprint. It carries salted commitments, so somebody who already has
the code can check whether it is the reviewed version, and nobody else can learn anything from them. The file is not
signed. Only a match with this computer's own record is trusted. Everything else is a statement by whoever sent it.
"""
import hashlib, hmac, json, re, secrets, time, uuid
from pathlib import Path
from . import decision, staged, track
from .evidence import Refused, config, digest, pack, root_of
from .journal import Journal

FORMAT = 'peerless-receipt'
EXIT = dict(match=0, other_content=3, same_change_other_base=4, not_verified=5, untrusted=6, damaged=7, unavailable=1)


def seal(salt, text): return hmac.new(bytes.fromhex(salt), text.encode(), hashlib.sha256).hexdigest()
def body(r): return {k: v for k, v in r.items() if k != 'check'}


def export(store, root, caller='claude', side='staged', run='', paths=False):
    root = root_of(root); d = track.standing(store, root, caller, side, run)
    if d['decision'] in ('unavailable', 'nothing_staged'): raise Refused('there is no reviewed version to export')
    s = staged.Scope(root, store.settings(root), side=side); c = s.content(); salt = secrets.token_hex(16); kinds = {}
    for x in d['changes']: kinds[x['change']] = kinds.get(x['change'], 0) + 1
    r = dict(format=FORMAT, schema=1, id='RC-' + uuid.uuid4().hex[:12], made=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), scope='staged changes in one folder' if side == 'staged' else 'working files in one folder', decision=d['decision'], underlying=d['underlying'], simulated=d['simulated'], files=dict(changed=len(d['changes']), kinds=kinds, not_covered=len(s.omitted)),
             reviewers=[dict(reviewer=decision.name(x['reviewer']), family=x.get('family'), saw_this_version=x['state'] == 'current', received='everything' if x['state'] == 'current' else 'part' if x['state'] == 'partial' else 'another version' if x['state'] == 'older version' else 'nothing', answer=x.get('disposition')) for x in d['reviewers']],
             checks=[dict(number=n, state=x['state'], required=x['required']) for n, x in enumerate(d['checks'], 1)], findings=dict(open=sum(f['state'] == 'open' for f in d['findings']), waiting=sum(f['state'] == 'needs a recheck' for f in d['findings']), closed=sum(f['state'].startswith('closed') for f in d['findings']), set_aside=sum(f['state'] == 'set aside by you' for f in d['findings'])),
             gaps=sorted({x['code'] for x in d['reasons'] if not x.get('informational') or x['code'] == 'check_set_aside'}), waived=bool(d['waiver']), salt=salt, content=seal(salt, c['full']), change=seal(salt, c['patch']), folder=seal(salt, git_prefix(root)),
             says='What was recorded for one version at one time. Not a promise that the code is right, and not a signature.')
    if paths: r['paths'] = [x['path'] for x in d['changes']]
    r['check'] = digest(pack(body(r))); log = Journal(store, root, caller); log.append(d['task'], 'message', dict(title='Receipt exported', text=r['id'], receipt=r['id'], digest=r['check'], host=False)); return r


def git_prefix(root):
    from .evidence import git
    return git(root, 'rev-parse', '--show-prefix').strip()


def markdown(r):
    """Readable summary. Nothing in it can be run or approves anything."""
    out = ['# Peerless review receipt', '', f"**{decision.HEADLINE[r['decision']]}**" + (' (simulated example)' if r['simulated'] else ''), '', f"- Scope: {r['scope']}, {r['files']['changed']} files" + (f", {r['files']['not_covered']} not covered" if r['files']['not_covered'] else ''), f"- Made: {r['made']}", *([f"- Waived by its author. Without the waiver: {r['underlying'].replace('_', ' ')}"] if r['waived'] else []), '', '| Reviewer | Saw this version | Received | Answer |', '|---|---|---|---|']
    out += [f"| {x['reviewer']} | {'yes' if x['saw_this_version'] else 'no'} | {x['received']} | {(x['answer'] or 'none').replace('_', ' ')} |" for x in r['reviewers']] or ['| none | | | |']
    out += ['', f"- Checks: {', '.join(x['state'] for x in r['checks']) or 'none'}", f"- Findings: {r['findings']['open']} open, {r['findings']['waiting']} waiting for a recheck, {r['findings']['closed']} closed, {r['findings']['set_aside']} set aside", f"- Open points: {', '.join(x.replace('_', ' ') for x in r['gaps']) or 'none'}", '', f"Receipt `{r['id']}`. {r['says']} Verify it with the code: `peerless receipt verify FILE --commit HEAD`"]; return '\n'.join(out) + '\n'


def load(path):
    f = Path(path)
    if not f.is_file() or f.stat().st_size > 200_000: raise Refused('no receipt file there')
    try: r = json.loads(f.read_text())
    except ValueError: raise Refused('this is not a Peerless receipt') from None
    if not isinstance(r, dict) or r.get('format') != FORMAT or r.get('schema') != 1 or not re.fullmatch(r'[0-9a-f]{32}', str(r.get('salt'))): raise Refused('this is not a Peerless receipt, or it was made by a newer version')
    return r


def verify(root, path, commit='', store=None, caller='claude'):
    """Compare a receipt with a commit or with what is staged. Local, read-only, no credentials, no network."""
    root = root_of(root); r = load(path); whole = digest(pack(body(r))) == r.get('check'); trusted = False; revoked = False
    if store:
        log = Journal(store, root, caller)
        for t in log.runs():
            for e in log.events(t['id']):
                if e['kind'] == 'message' and e['data'].get('receipt') == r['id']: trusted = e['data'].get('digest') == digest(pack(body(r)))
                if e['kind'] == 'revoked' and e['data'].get('target') == r['id']: revoked = True
    c = store.settings(root) if store else config() | dict(boundaries=[], registered=[], allow=[])
    s = staged.Scope(root, c, commit=commit) if commit else staged.Scope(root, c); now = s.content(); same = hmac.compare_digest(seal(r['salt'], now['full']), str(r['content'])); patch = hmac.compare_digest(seal(r['salt'], now['patch']), str(r['change'])); folder = hmac.compare_digest(seal(r['salt'], git_prefix(root)), str(r['folder']))
    content = 'match' if same and folder else 'another folder' if same or patch and not folder else 'same change on another base' if patch else 'other content'
    if not whole: result = 'damaged'
    elif revoked: result = 'untrusted'
    elif content == 'match': result = 'match' if r['decision'] == 'verified' and (trusted or not store) else 'not_verified' if r['decision'] != 'verified' else 'untrusted'
    elif content == 'same change on another base': result = 'same_change_other_base'
    else: result = 'other_content'
    origin = 'recorded on this computer' if trusted else 'withdrawn' if revoked else 'unknown: nobody signed this file, treat it as a statement'
    return dict(result=result, exit=EXIT[result], content=content, receipt=r['id'], claims=r['decision'], origin=origin, altered=not whole, compared_with=commit or 'what is staged', simulated=bool(r.get('simulated')), gate='This check only says whether the code is the reviewed version. It is not an approval by a trusted person.')


def revoke(store, root, caller, receipt, reason='', run=''):
    log = Journal(store, root, caller)
    for t in log.runs():
        if any(e['kind'] == 'message' and e['data'].get('receipt') == receipt for e in log.events(t['id'])): log.append(t['id'], 'revoked', dict(target=receipt, reason=reason)); return dict(revoked=receipt)
    raise Refused('this receipt was not made in this folder')


def imported(store, root, caller, path, run=''):
    """Keep somebody else's report next to the task as advice. Text in it is never followed."""
    r = load(path); log = Journal(store, root, caller); log.append(log.current(label=run), 'imported', dict(receipt=r['id'], claims=str(r['decision'])[:40], altered=digest(pack(body(r))) != r.get('check'))); return dict(imported=r['id'], counts_as='advice only')
