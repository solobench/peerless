#!/usr/bin/env python3
"""Run every test module in its own process, several at a time, and compare with the list of expected tests.

A missing, skipped or extra test is an error here, so deleting a test cannot turn into a pass.
  scripts/run_tests.py            run everything
  scripts/run_tests.py --update   rewrite tests/EXPECTED.txt after adding tests on purpose
  scripts/run_tests.py test_room  run some modules, without the comparison
"""
import concurrent.futures as cf
import os, re, subprocess, sys, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; TESTS = ROOT / 'tests'; LIST = TESTS / 'EXPECTED.txt'


def ids(module):
    """Test IDs without running anything."""
    code = "import sys,unittest\ndef walk(s):\n    for t in s:\n        if isinstance(t,unittest.TestSuite): yield from walk(t)\n        else: yield t.id()\nprint('\\n'.join(walk(unittest.defaultTestLoader.loadTestsFromName(sys.argv[1]))))"
    env = os.environ | dict(PYTHONPATH=f"{ROOT / 'src'}:{TESTS}", PYTHONDONTWRITEBYTECODE='1', PEERLESS_HOME='/nonexistent-home', PEERLESS_STATE='/nonexistent-state')
    r = subprocess.run([sys.executable, '-B', '-c', code, module], capture_output=True, text=True, env=env); return r.stdout.split()


def run(module):
    begin = time.time(); r = subprocess.run(['bash', str(ROOT / 'scripts/test.sh'), '-v', module], capture_output=True, text=True, env=os.environ | dict(PYTHON=sys.executable)); text = r.stderr + r.stdout
    count = re.search(r'^Ran (\d+) tests?', text, re.M); skipped = re.findall(r"^(\S+) \((\S+)\).*\.\.\. skipped '?(.*?)'?$", text, re.M); return module, r.returncode, int(count[1]) if count else 0, skipped, round(time.time() - begin), text


def main():
    modules = [m.removesuffix('.py') for m in sys.argv[1:] if not m.startswith('-')]; some = bool(modules); modules = modules or sorted(p.stem for p in TESTS.glob('test_*.py'))
    with cf.ThreadPoolExecutor(8) as pool: found = sorted(i for x in pool.map(ids, modules) for i in x)
    if '--update' in sys.argv: LIST.write_text('\n'.join(found) + '\n'); print(len(found), 'tests listed'); return 0
    want = set(LIST.read_text().split()) if LIST.exists() and not some else set(found); gone, extra = sorted(want - set(found)), sorted(set(found) - want)
    slow = ('test_bridge', 'test_advanced', 'test_work', 'test_staged', 'test_room', 'test_lifecycle'); bad, total, skips = [], 0, []
    with cf.ThreadPoolExecutor(int(os.environ.get('JOBS', max(2, (os.cpu_count() or 4) // 2)))) as pool:
        for m, code, n, skipped, secs, text in pool.map(run, sorted(modules, key=lambda m: m not in slow)):
            total += n; skips += [f'{a} ({b}): {c}' for a, b, c in skipped]; print(f"{'ok  ' if not code else 'FAIL'} {m:30} {n:4} tests {secs:4} s", flush=True)
            if code: bad.append(m); print('\n'.join(l for l in text.splitlines() if not re.search(r'\.\.\. ok$|ResourceWarning|__enter__|^\s+return compile', l))[-6000:])
    for t in gone: print('MISSING  ', t)
    for t in extra: print('NOT LISTED', t, ' (run with --update if this is intended)')
    for t in skips: print('SKIPPED  ', t)
    if total != len(found): print(f'COUNT     {total} ran, {len(found)} found')
    good = not (bad or gone or extra or skips or total != len(found)); print(f"{total} tests, {len(skips)} skipped, {len(gone)} missing: {'PASS' if good else 'FAIL'}"); return 0 if good else 1


if __name__ == '__main__': sys.exit(main())
