#!/usr/bin/env python3
"""How many tokens a reviewer gets, compared with the changed files in full. Offline: no assistant is contacted.

  PYTHONPATH=src python tools/measure_tokens.py

Works in a temporary clone of the last commit. A stand-in takes the place of the assistant and only weighs the prompt.
A token is estimated as three bytes. The instructions that go with every review are included.
"""
import os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t).resolve(); repo = t / 'repo'; (t / 'state').mkdir(mode=0o700); (t / 'home').mkdir()
        subprocess.run(['git', 'clone', '-q', str(ROOT), str(repo)], check=True)
        os.environ.update(HOME=str(t / 'home'), PEERLESS_HOME=str(t / 'home/p'), PEERLESS_STATE=str(t / 'state'), PEERLESS_BIN_DIR=str(repo / 'tests/fake_cli'))
        sys.path[:0] = [str(repo / 'src'), str(repo / 'tests')]; os.chdir(repo); measure(repo)


def measure(repo):
    from unittest.mock import patch
    from peerless import commands, engine, peers, registry, savings
    from test_adaptive import catalog
    git = lambda *a: subprocess.run(['git', *a], cwd=repo, check=True, capture_output=True, text=True).stdout

    def replace(path, old, new): f = repo / path; s = f.read_text(); assert old in s, path; f.write_text(s.replace(old, new, 1))
    def add(path, n, at=60): f = repo / path; s = f.read_text().split('\n'); s[at:at] = [f'# note {i}: keep this in step with the caller' for i in range(n)]; f.write_text('\n'.join(s))
    def new(): (repo / 'src/peerless/newthing.py').write_text(''.join(f'def f{i}(x):\n    return x + {i}\n' for i in range(12)))

    cases = {
        'one line in a large file': lambda: replace('src/peerless/engine.py', 'RUNNING, BEAT = 180', 'RUNNING, BEAT = 170'),
        'three lines in each of three files': lambda: [add(f'src/peerless/{x}.py', 3) for x in ('meter', 'routing', 'show')],
        '40 lines in one file': lambda: add('src/peerless/commands.py', 40),
        'a file and its test': lambda: (add('src/peerless/receipt.py', 8), add('tests/test_get.py', 10, 20)),
        'one line in a page of text': lambda: replace('README.md', 'Peerless', 'Peerles'),
        'a new file of 24 lines': new,
    }
    with patch.object(registry, 'read', return_value=catalog()):
        for name, do in cases.items():
            git('reset', '-q', '--hard'); git('clean', '-fdq'); do(); git('add', '-A'); store = engine.Store(); c = store.settings(repo); sent = []
            whole = sum(savings.tokens((repo / p).read_text()) for p in git('diff', '--cached', '--name-only').split())
            job = store.start(repo, 'claude', commands.DEFAULT_TASK, scope='staged', launch=False, participation='both', memory='none')
            def weigh(p, payload, n, settings, *a): sent.append(savings.tokens(peers.prompt(payload, n, settings))); return dict(status='ok', actual_model='none'), None
            engine.run(store, repo, 'claude', job['job'], job['owner'], weigh)
            print(f'| {name} | {whole:,} | {max(sent):,} |', flush=True)


if __name__ == '__main__': main()
