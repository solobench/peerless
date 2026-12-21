"""Ground truth of delivery: run the real review engine offline and record exactly what each reviewer was sent.

The reviewers are silent stand-ins, so this measures delivery only, never understanding. No model is called.
"""
import inspect, json, shutil, sys, tempfile
from pathlib import Path as P
from unittest.mock import patch

ROOT = P(__file__).resolve().parents[2]
for x in (ROOT / 'tests', ROOT / 'src'):
    if str(x) not in sys.path: sys.path.insert(0, str(x))
REVIEWERS = ('codex', 'antigravity')


def write(case, folder):
    for k, v in case['files'].items():
        f = folder / k; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(v)


def lines(case):
    """Requirement lines with numbers; None when the file or line does not exist."""
    out = {}
    for rid, needs in case['needs'].items():
        out[rid] = []
        for path, text in needs:
            body = case['files'].get(path, '').splitlines()
            out[rid].append((path, next((i for i, l in enumerate(body, 1) if l.strip() == text), None)))
    return out


def deliver(folder, task, planner=None):
    from test_adaptive import catalog
    from peerless import registry
    from peerless.engine import Store, run
    sent = {}; size = {}
    def silent(p, payload, phase, *rest):
        if phase == 1:
            got = sent.setdefault(p, set()); size[p] = len(json.dumps(payload['evidence'], ensure_ascii=False, separators=(',', ':')).encode())
            for e in payload['evidence'].get('excerpts') or payload['evidence'].get('sources') or []:
                for n, l in enumerate(e['lines']): got.add((e['path'], e['first'] + n if 'first' in e else int(l.split(' ', 1)[0])))
        return (dict(provider=p, nonce=payload['nonce'], round=phase, status='ok', model='NONE'),
                dict(nonce=payload['nonce'], verdict='none', findings=[], assumptions='', counterexample='', falsifier='', uncertainty='',
                     stance='initial' if phase == 1 else 'uphold', requests=[]))
    t = P(tempfile.mkdtemp()).resolve()
    try:
        with patch.object(registry, 'read', return_value=catalog()):
            s = Store(t / 's'); q = s.start(folder, 'claude', task, '', launch=False, participation='both', scope='project', memory='none')
            run(s, folder, 'claude', q['job'], q['owner'], silent, **({'planner': planner} if planner else {}))
            with s.db() as db: phase, data = db.execute('SELECT phase,data FROM jobs').fetchone()
    finally: shutil.rmtree(t)
    j = json.loads(data)
    return dict(sent=sent, bytes=size, limit=j['envelope'][0] * 3 - 3100, state=phase, missing=j['missing'], notices=j['notices'], calls=len(j['calls']),
                omitted=(j.get('manifest') or {}).get('selection', {}).get('omitted_blocks'))


def score(case, result):
    """Classify every requirement. Covered means every requested reviewer received every needed line."""
    from peerless.evidence import config, eligible
    c = config(); out = {}
    for rid, needs in lines(case).items():
        if any(n is None for _, n in needs): out[rid] = 'missing'
        elif any(not eligible(p, c) for p, _ in needs): out[rid] = 'restricted'
        elif all(set(needs) <= result['sent'].get(p, set()) for p in REVIEWERS): out[rid] = 'covered'
        else: out[rid] = 'omitted'
    return out
