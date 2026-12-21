"""How long does the local status take? Run alone: python tools/bench/status.py [FILES ...]

Cold means a new process with no record yet. Warm means a new process with records. Nothing is sent in either case.
"""
import json, os, resource, statistics, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def git(r, *a, data=None): subprocess.run(['git', '-c', 'user.name=B', '-c', 'user.email=b@example.invalid', '-c', 'gc.auto=0', *a], cwd=r, check=True, capture_output=True, input=data, env=os.environ | dict(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1'))


def make(folder, files, changed):
    r = folder / f'repo{files}'; r.mkdir()
    for n in range(files): p = r / f'pkg{n // 100:03}' / f'mod{n:05}.py'; p.parent.mkdir(exist_ok=True); p.write_text('\n'.join(f'def f{n}_{k}(x):\n    return x + {k}' for k in range(12)) + '\n')
    git(r, 'init', '-q'); git(r, 'add', '.'); git(r, 'commit', '-qm', 'base')
    for n in range(changed): p = r / f'pkg{n * 7 % files // 100:03}' / f'mod{n * 7 % files:05}.py'; p.write_text(p.read_text() + f'# change {n}\n')
    git(r, 'add', '.'); return r


def once(r, env, *cmd):
    code = "import resource,subprocess,sys,json\nreal=subprocess.Popen.__init__;n=[0]\ndef count(me,*a,**k):\n    n[0]+=1;return real(me,*a,**k)\nsubprocess.Popen.__init__=count\nfrom peerless import peers\ndef no(*a,**k):raise SystemExit('a model call')\npeers.invoke=no\nsys.argv=['peerless']+sys.argv[1:]\nfrom peerless.cli import run_cli\ntry:run_cli()\nexcept SystemExit:pass\nprint(json.dumps(dict(children=n[0],peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1e6 if sys.platform=='darwin' else 1e3))),file=sys.stderr)"
    t = time.perf_counter(); p = subprocess.run([sys.executable, '-c', code, *cmd], cwd=r, env=env, capture_output=True, text=True); s = time.perf_counter() - t; info = json.loads(p.stderr.strip().splitlines()[-1]); return s, info['children'], info['peak']


def main():
    sizes = [int(x) for x in sys.argv[1:]] or [20, 2000, 20000]; runs = 5
    with tempfile.TemporaryDirectory() as t:
        t = Path(t).resolve(); print(f"{'files':>6} {'changed':>7} {'command':16} {'state':5} {'seconds median (min-max)':28} {'MB':>5} {'processes':>9} {'model calls':>11}")
        for n in sizes:
            r = make(t, n, max(1, n // 200)); state = t / f's{n}'; state.mkdir(mode=0o700); env = {k: v for k, v in os.environ.items() if not k.startswith('PEERLESS')} | dict(PEERLESS_HOME=str(state), PEERLESS_STATE=str(state / 'db'), PYTHONPATH=str(ROOT / 'src'), PYTHONPYCACHEPREFIX=str(t / 'cache')); once(r, env, 'status')          # an installed copy is compiled too
            for cmd in (['status'], ['check']):
                for kind in ('cold', 'warm'):
                    got = []
                    for _ in range(runs):
                        if kind == 'cold': env['PEERLESS_STATE'] = str(state / f'db{time.time_ns()}')
                        got.append(once(r, env, *cmd))
                    s = [g[0] for g in got]; print(f"{n:6} {max(1, n // 200):7} {' '.join(cmd):16} {kind:5} {statistics.median(s):.2f} ({min(s):.2f}-{max(s):.2f}){'':12} {max(g[2] for g in got):5.0f} {got[-1][1]:9} {0:11}", flush=True)


if __name__ == '__main__': main()
