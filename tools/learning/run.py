"""One command for the whole offline experiment: python tools/learning/run.py [--out FOLDER] [--expect MANIFEST_SHA256]

Three separate processes: learn (sees only the feedback it is given), deliver (runs the real engine with silent
reviewers) and grade (frozen rules, recomputes every status). Each has an empty private state and no network.
"""
import hashlib, json, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
for x in (HERE, ROOT / 'src', ROOT / 'tests'):
    if str(x) not in sys.path: sys.path.insert(0, str(x))
FEEDBACK, HARM, SOLVED = 'incident-offer', 'counter-quota-yaml', 'control-small'


def specs(case):
    """The owner's correction for one case, as the evidence lines a person would name."""
    import truth
    return [f'{p}:{n}' for needs in truth.lines(case).values() for p, n in needs]


def empty(folder):
    """Replace the contents, keep the folder: Peerless treats a recreated folder as a different project."""
    folder.mkdir(parents=True, exist_ok=True)
    for x in folder.iterdir(): shutil.rmtree(x) if x.is_dir() else x.unlink()


def learn(out):
    """Teach each arm in its own folder and state, then keep only the resulting rule."""
    import cases, truth
    from peerless.engine import Store
    from peerless.learning import Book
    by = {c['id']: c for c in cases.CASES}; rules = {}; log = {}
    with tempfile.TemporaryDirectory() as t:
        t = Path(t).resolve()
        def book(arm): return Book(Store(t / arm / 'state'), t / arm / 'project')
        def show(arm, case_id, source='owner_correction'):
            folder = t / arm / 'project'; empty(folder); truth.write(by[case_id], folder)
            return book(arm).observe(by[case_id]['task'], specs(by[case_id]), source)
        def finish(arm, memory='facts'):
            c = book(arm).cycle(); p = book(arm).planner(memory); rules[arm] = p.rule; log.setdefault(arm, []).append(c)
        rules['incumbent'] = None
        (t / 'no_feedback' / 'project').mkdir(parents=True); finish('no_feedback')
        log['irrelevant_feedback'] = [show('irrelevant_feedback', SOLVED)] + [show('irrelevant_feedback', HARM, s) for s in ('reviewer_opinion', 'agreement', 'no_reply', 'merged', 'unrelated_tests')]
        finish('irrelevant_feedback')
        log['feedback'] = [show('feedback', FEEDBACK)]; finish('feedback')
        log['after_harm'] = [show('after_harm', FEEDBACK)]; finish('after_harm'); log['after_harm'].append(show('after_harm', HARM)); finish('after_harm')
        log['other_order'] = [show('other_order', HARM)]; finish('other_order'); log['other_order'].append(show('other_order', FEEDBACK)); finish('other_order')
        show('memory_off', FEEDBACK); finish('memory_off', 'none')
        first = show('retracted', FEEDBACK)
        for e in first: book('retracted').cycle(); had = book('retracted').current() is not None; book('retracted').retract(e['id'])
        log['retracted'] = [dict(had_proposal_before=had)]; finish('retracted')
    (out / 'rules.json').write_text(json.dumps(rules, indent=1)); (out / 'learning-log.json').write_text(json.dumps(log, indent=1))


def deliver(out, arm):
    import cases, truth, uuid
    from peerless.learning import Planner
    rules = json.loads((out / 'rules.json').read_text())
    with open(out / f'records-{arm}.jsonl', 'w') as f, tempfile.TemporaryDirectory() as t:
        for a in (arm,):
            for c in cases.CASES:
                folder = Path(t).resolve() / a / c['id']; folder.mkdir(parents=True); truth.write(c, folder)
                r = truth.deliver(folder, c['task'], Planner(rules[a], a) if rules[a] else None)
                sent = {p: sorted(v) for p, v in r['sent'].items()}
                f.write(json.dumps(r | dict(arm=a, case=c['id'], run=uuid.uuid4().hex, cached=False, sent=sent, packet=hashlib.sha256(json.dumps(sent, sort_keys=True).encode()).hexdigest())) + '\n')


def judge(out, expect=''):
    import cases, grade, truth
    text = (HERE / 'manifest.json').read_bytes()
    if expect and hashlib.sha256(text).hexdigest() != expect: raise SystemExit('manifest differs from the expected one')
    records = [json.loads(l) for f in sorted(out.glob('records-*.jsonl')) for l in f.read_text().splitlines()]
    g = grade.grade(records, cases.CASES, truth.score, json.loads(text)); (out / 'result.json').write_text(json.dumps(g, indent=1)); return g


def network_denied(args):
    return ['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network*)', *args]


def process(stage, out, expect=''):
    t = Path(tempfile.mkdtemp()).resolve()
    try:
        for k in ('home', 'state'): (t / k).mkdir(mode=0o700)
        env = dict(PATH='/usr/bin:/bin', HOME=str(t / 'home'), TMPDIR=str(t), LANG='en_US.UTF-8', PEERLESS_HOME=str(t / 'home'), PEERLESS_STATE=str(t / 'state'),
                   PEERLESS_BIN_DIR=str(ROOT / 'tests' / 'fake_cli'), PYTHONDONTWRITEBYTECODE='1')
        subprocess.run(network_denied([sys.executable, '-B', str(HERE / 'run.py'), stage, str(out), expect]), env=env, check=True)
    finally: shutil.rmtree(t, ignore_errors=True)


def main(argv):
    if argv and argv[0] in ('learn', 'deliver', 'grade'):
        out = Path(argv[1]); return learn(out) if argv[0] == 'learn' else deliver(out, argv[2]) if argv[0] == 'deliver' else judge(out, argv[2] if len(argv) > 2 else '')
    out = Path(argv[argv.index('--out') + 1]).resolve() if '--out' in argv else Path(tempfile.mkdtemp(prefix='peerless-learning-')).resolve(); out.mkdir(parents=True, exist_ok=True)
    expect = argv[argv.index('--expect') + 1] if '--expect' in argv else ''
    from concurrent.futures import ThreadPoolExecutor
    from grade import ARMS
    for f in out.glob('records-*.jsonl'): f.unlink()
    process('learn', out)
    with ThreadPoolExecutor(4) as pool: list(pool.map(lambda a: process('deliver', out, a), ARMS))
    process('grade', out, expect)
    g = json.loads((out / 'result.json').read_text()); rules = json.loads((out / 'rules.json').read_text())
    print('arm                  covered  omitted  restricted  missing   rule')
    for a, m in g['metric'].items():
        r = rules[a]; print(f"{a:21}{m['covered']:>3}/{m['total']:<5}{m['omitted']:>6}{m['restricted']:>10}{m['missing']:>10}    " + (r['action'] + (' unless ' + '+'.join(r['unless']) if r['unless'] else '') if r else 'incumbent order'))
    for a in ('feedback', 'after_harm', 'other_order'): print(a, 'wins', [x[1] for x in g['compare'][a]['wins']], 'losses', [x[1] for x in g['compare'][a]['losses']]) if g['compare'] else None
    for h in g['hard'][:8]: print('hard failure:', h)
    print('controls that differ from the incumbent:', g['unequal_controls'] or 'none'); print('DECISION:', g['decision'], '  details:', out)
    print('Measures which lines were delivered to silent stand-in reviewers. No model was called.')


if __name__ == '__main__': main(sys.argv[1:])
