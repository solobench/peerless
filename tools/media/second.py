"""The longer walkthrough: reviewers disagree, one test decides, two fixes compete, the final staged version is checked.

    python tools/media/second.py PICTURE_PROGRAM

One real run of the offline example. Reviewers and builders are simulated and labelled. Terminal text and page pictures come from the same run.
"""
import html, json, re, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools/media')]
import make                          # noqa: E402
from peerless import demo            # noqa: E402

W, H = make.W, make.H


def picture(program, url, target): subprocess.run([program, url, str(target), '800', '398'], check=True, capture_output=True, timeout=90)


def main():
    program = sys.argv[1]; e = demo.Example(); e.env['COLUMNS'] = '92'; py = f'"{sys.executable}" check_deadline.py'; scenes, transcript = [], []
    def run(*a, ok=(0,), hide=False):
        r = e.peerless(*a); text = (r.stdout + (r.stderr if r.returncode == 1 else '')).rstrip()
        if r.returncode not in ok: raise SystemExit(f'{a}: {r.returncode} {text[-300:]}')
        if not hide: transcript.append('$ peerless ' + ' '.join('"python check_deadline.py"' if x == py else f'"{x}"' if ' ' in x else x for x in a) + '\n' + '\n'.join('  ' + l for l in text.splitlines()))
        return text
    def js(*a, **k): return json.loads(run(*a, '--json', hide=True, **k))
    def scene(seconds, title, *blocks): scenes.append((seconds, title, blocks)); transcript.append(f'\n## {title}\n')
    def page(seconds, title, t):
        server = subprocess.Popen([sys.executable, '-B', '-m', 'peerless', 'live', '--no-open'], cwd=e.repo, env=e.env, stdout=subprocess.PIPE, text=True)
        try:
            url = ''
            while 'http' not in url: url = server.stdout.readline() or sys.exit('the page did not start')
            shot = t / f'page{len(scenes)}.png'; picture(program, re.search(r'http\S+', url)[0], shot); scenes.append((seconds, title, shot))
        finally: server.terminate(); server.wait(10)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        try:
            e.start(); e.git('rm', '-q', 'invites/expiry.py'); e.git('commit', '-qm', 'Before invitations can expire'); e.write(demo.BAD, True); e.git('add', '.')
            transcript.append('\n## 1. Two independent answers\n'); text = run('review', '--with', 'codex,gemini', '--yes'); d = js('status'); f = d['findings'][0]['id']; says = {r['reviewer']: r['disposition'] for r in d['reviewers']}
            if says != dict(codex='changes', antigravity='approve'): raise SystemExit('the reviewers no longer disagree')
            scenes.append((6, 'Two reviewers, two answers', [('$ peerless review --with codex,gemini', make.take(text, '^STOP', 'F-[0-9a-f]+:')), ('Gemini saw the same lines and approved', [])])); page(7, 'The disagreement stays visible', t)
            transcript.append('\n## 2. Two assistants propose a fix\n'); made = js('build', 'start', '--task', 'Refuse invitations exactly at the deadline', '--files', 'invites', '--builder', 'codex,gemini', '--check', py, '--yes'); ids = [m['id'] for m in made]; text = run('build', 'compare', *ids)
            scenes.append((8, 'Two fixes in private copies, one same test', [('$ peerless build compare', make.take(text, 'Codex', 'Gemini'))])); good = next(m['id'] for m in made if m['builder'] == 'codex')
            transcript.append('\n## 3. One test decides the disagreement\n'); text = run('settle', f, py, '--against', good); scenes.append((7, 'One test decides, not a vote', [(f'$ peerless settle {f}', make.take(text, '^CLAIM CONFIRMED', 'this version', '^ *B-', 'was right'))]))
            transcript.append('\n## 4. Someone else inspects the chosen fix\n'); run('build', 'check', good); text = run('build', 'inspect', good, '--with', 'gemini', '--yes'); scenes.append((6, 'Who built it does not inspect it', [(f'$ peerless build inspect {good} --with gemini', make.take(text, '^B-')), ('$ peerless build apply', make.take(run('build', 'apply', good, '--yes'), 'Wrote', 'Nothing was staged'))]))
            transcript.append('\n## 5. The final staged version\n'); e.git('add', '.'); text = run('status'); scenes.append((6, 'You stage it. That is a new version', [('$ git add . && peerless status', make.take(text, '^[A-Z]+  '))]))
            run('test', py, '--save', 'deadline'); run('review', '--with', 'codex,gemini', '--yes'); text = run('check', ok=(0, 3, 4, 5)); d = js('status')
            if d['decision'] != 'verified': raise SystemExit('the example does not end verified: ' + '; '.join(r['text'] for r in d['reasons']))
            scenes.append((7, 'Reviewed and checked, for exactly this version', [('$ peerless check', make.take(text, '^OK', 'passed on staged'))])); page(8, 'The same decision on the local page', t)
        finally: e.close()
        names, total = [], sum(s for s, _, _ in scenes)
        for n, (seconds, title, what) in enumerate(scenes, 1):
            p = t / f'{n}.png'
            if isinstance(what, Path): make.shot(program, f'<!doctype html><meta charset="utf-8"><style>*{{margin:0;box-sizing:border-box}}body{{width:{W}px;height:{H}px;background:#141817;color:#ece7dc;font-family:-apple-system,system-ui,sans-serif;padding:26px 44px}}h1{{font:650 30px/1.2 -apple-system,system-ui,sans-serif;margin-bottom:16px}}img{{width:{W - 88}px;height:{H - 108}px;object-fit:cover;object-position:top;border-radius:8px}}</style><h1>{html.escape(title)}</h1><img src="{what.as_uri()}">', p, W, H, t)
            else: make.shot(program, make.page(title, what, n, len(scenes)), p, W, H, t)
            names += [f"file '{p}'", f'duration {seconds}']
        (t / 'list.txt').write_text('\n'.join([*names, names[-2]]) + '\n')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(t / 'list.txt'), '-vf', 'fps=2,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=none', '-t', str(total), '-map_metadata', '-1', '-loop', '0', str(make.OUT / 'disagreement.gif')], check=True)
    intro = f'''# When reviewers disagree

![Two reviewers disagree, two fixes are compared, one test decides, and the final staged version is checked](media/disagreement.gif)

This takes {total} seconds and comes from one run of the offline example. **Reviewers and builders are simulated.** The files, tests, comparison and decision are real. The text below is the transcript of the same run, made by `tools/media/second.py`.
'''
    body = '\n'.join(transcript); body = re.sub(r'(\$ peerless .*?)(?=\n\$ peerless |\n\n## |\Z)', lambda m: '```console\n' + m[1].rstrip() + '\n```\n', body, flags=re.S)
    (ROOT / 'docs/disagreement.md').write_text(intro + body.replace('\n\n\n', '\n\n').rstrip() + '\n\nIn this made-up case one reviewer was right and the other had missed it. The test shows which. It says nothing about which assistant is better.\n\n[Commands for your own project](guide.md#settle-a-disagreement)\n'); print(f'{total} seconds, {len(scenes)} scenes, {(make.OUT / "disagreement.gif").stat().st_size // 1000} KB')


if __name__ == '__main__': main()
