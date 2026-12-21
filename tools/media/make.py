"""Make the pictures and the walkthrough from one real run of the offline example.

    python tools/media/make.py PEERLESS_COMMAND PICTURE_PROGRAM

PICTURE_PROGRAM is called with PAGE PICTURE WIDTH HEIGHT and turns an HTML file into a PNG. Any headless browser can do it.

Every line shown is taken from that run. If the example no longer prints it, this stops instead of showing something old.
"""
import html, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / 'docs/media'; W, H = 960, 540
TONE = {'PASSED': 'good', 'OK': 'good', 'FAILED': 'bad', 'STOP': 'bad', 'OLD': 'warn', 'OPEN': 'warn'}


def run(command):
    with tempfile.TemporaryDirectory() as t:
        p = subprocess.run([*command, 'demo'], capture_output=True, text=True, cwd='/', env=dict(HOME=t, PATH='/usr/bin:/bin', TMPDIR=t, COLUMNS='84', LANG='en_US.UTF-8', PEERLESS_HOME=t + '/h', PEERLESS_STATE=t + '/s'))
    if p.returncode or 'SIMULATED' not in p.stdout: raise SystemExit('the example did not finish: ' + p.stderr[-300:])
    return p.stdout


def part(text, n):
    m = re.search(rf'^{n}\. (.+?)\n(.*?)(?=^{n + 1}\. |^\$ git log|\Z)', text, re.S | re.M)
    if not m: raise SystemExit(f'step {n} is missing from the example')
    return m[1], m[2]


def take(body, *patterns):
    """The first real line for each pattern, in this order."""
    out = []
    lines = body.splitlines()
    for p in patterns:
        n = next((n for n, l in enumerate(lines) if re.search(p, l)), None)
        if n is None: raise SystemExit(f'the example no longer prints: {p}')
        deep = len(lines[n]) - len(lines[n].lstrip()); text = lines[n].strip()
        for l in lines[n + 1:]:                                              # a wrapped line belongs to the one before
            if not text.startswith('- ') or not l.strip() or len(l) - len(l.lstrip()) <= deep: break
            text += ' ' + l.strip()
        out.append(text)
    return out


def scenes(text):
    b = {n: part(text, n)[1] for n in range(1, 6)}; first, second = b[1].split('$ peerless test deadline', 1)
    return [
        (2.6, 'The file on screen passes its test', [('$ peerless test deadline --scope working', take(first, 'PASSED'))]),
        (3.4, 'The version you staged does not', [('$ peerless test deadline --scope working', take(first, 'PASSED')), ('$ peerless test deadline', take(second, 'FAILED', 'wrong result'))]),
        (4.2, 'Two reviewers get the staged version', [('$ peerless review --with codex,gemini', take(b[2], '^  STOP', 'F-[0-9a-f]+:'))]),
        (4.2, 'You stage a fix. The old answers stay old', [('$ peerless test deadline', take(b[3], 'PASSED')), ('$ peerless status', take(b[3], '^  OLD', '- Codex saw version', '- Gemini saw version'))]),
        (3.8, 'One reviewer does not answer. It is not hidden', [('$ peerless review --with codex,gemini', take(b[4], '^  OPEN', '- Gemini saw version'))]),
        (3.8, 'Both have seen the fix. Now it is reviewed', [('$ peerless check', take(b[5], '^  OK', 'deadline passed on staged'))]),
    ]


CSS = '''*{box-sizing:border-box;margin:0}body{width:%dpx;height:%dpx;background:#141817;color:#ece7dc;font:28px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;padding:34px 44px;display:flex;flex-direction:column}
h1{font:650 39px/1.2 -apple-system,system-ui,sans-serif;margin-bottom:24px;letter-spacing:-.4px}.cmd{color:#a3aca9;margin-top:12px}.line{padding-left:22px;text-indent:-22px;margin-left:22px;overflow-wrap:anywhere}
b{font-weight:700}.good b{color:#82cfa3}.bad b{color:#f09a8f}.warn b{color:#e6b762}footer{margin-top:auto;font:19px/1.3 -apple-system,system-ui,sans-serif;color:#a3aca9;display:flex;justify-content:space-between}''' % (W, H)


def page(title, blocks, n, total):
    rows = []
    for cmd, lines in blocks:
        rows.append(f'<div class="cmd">{html.escape(cmd)}</div>')
        for l in lines:
            m = re.match(r'(PASSED|FAILED|STOP|OLD|OPEN|OK)\s+(.*)', l); rows.append(f'<div class="line {TONE.get(m[1], "") if m else ""}">' + (f'<b>{m[1]}</b>&nbsp; {html.escape(m[2])}' if m else html.escape(l)) + '</div>')
    return f'<!doctype html><meta charset="utf-8"><style>{CSS}</style><h1>{html.escape(title)}</h1>{"".join(rows)}<footer><span>Offline example. The reviewers are simulated, the files, tests and decision are real</span><span>{n}/{total}</span></footer>'


def card():
    icon = (ROOT / 'src/peerless/web/icon.svg').read_text()
    return f'''<!doctype html><meta charset="utf-8"><style>*{{margin:0;box-sizing:border-box}}body{{width:1280px;height:640px;background:#141817;color:#ece7dc;font-family:-apple-system,system-ui,sans-serif;padding:84px 96px;display:flex;flex-direction:column}}svg{{width:92px;height:92px}}h1{{font-size:74px;line-height:1.08;letter-spacing:-1.8px;font-weight:700;margin-top:44px;max-width:1040px}}p{{font-size:34px;color:#a3aca9;margin-top:auto}}</style>{icon}<h1>Did anyone review the code you’re about to commit?</h1><p>Peerless. Staged changes, reviewed by Codex, Claude Code and Gemini</p>'''


def shot(program, source, target, w, h, tmp):
    f = Path(tmp) / 'page.html'; f.write_text(source); Path(target).unlink(missing_ok=True)
    subprocess.run([program, str(f), str(target), str(w), str(h)], check=True, capture_output=True, timeout=90)
    if not Path(target).exists(): raise SystemExit('no picture was made')


def walkthrough(text):
    said = {1: 'The example makes a small project in a temporary folder. The file on screen is already fixed. The staged version still has the bug. An invitation must be refused at its deadline, and the staged line accepts it.', 2: 'The reviewers receive the staged version. One reports the bug, with file and line.', 3: 'You stage a fix, and the test passes on it. That does not make it reviewed. Both answers were about the version before.', 4: 'You ask again. One reviewer runs out of time. Peerless keeps the answer that arrived and says which one is missing.', 5: 'The missing answer arrives. Now both reviewers have seen exactly the staged version and the test passed on it.'}
    out = ['# Sample review, step by step', '', 'This is the output of `peerless demo`. You can run it yourself, offline and without an account. **The two reviewers are simulated.** Git, the staged files, the test and the decision are real.', '', 'Made by `tools/media/make.py`. Times and IDs differ from run to run.']
    for n in range(1, 6): title, body = part(text, n); out += ['', f'## {n}. {title}', '', said[n], '', '```console', body.rstrip().replace('\n  \n', '\n\n'), '```']
    return '\n'.join(out + ['', '## What this does not show', '', 'It does not show how good a real reviewer is. A real one can miss a bug or report one that is not there. For a real review of your own change, start with `peerless review`. It shows what would be sent before anything is sent.', '', '[Install Peerless](../README.md#install) · [What was tested](capabilities.md)']) + '\n'


def main():
    command, browser = sys.argv[1].split(), sys.argv[2]; text = run(command); OUT.mkdir(parents=True, exist_ok=True); list_ = scenes(text)
    with tempfile.TemporaryDirectory() as t:
        names = []
        for n, (seconds, title, blocks) in enumerate(list_, 1): p = Path(t) / f'{n}.png'; shot(browser, page(title, blocks, n, len(list_)), p, W, H, t); names += [f"file '{p}'", f'duration {seconds}']
        (Path(t) / 'list.txt').write_text('\n'.join(names + [names[-2]]) + '\n'); (OUT / 'still.png').write_bytes((Path(t) / '2.png').read_bytes())
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', f'{t}/list.txt', '-vf', 'fps=5,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse=dither=none', '-t', str(sum(s for s, _, _ in list_)), '-map_metadata', '-1', '-loop', '0', str(OUT / 'demo.gif')], check=True)
        shot(browser, card(), OUT / 'social.png', 1280, 640, t)
    (ROOT / 'docs/walkthrough.md').write_text(walkthrough(text)); print(f'{sum(s for s, _, _ in list_):.1f} seconds, {len(list_)} scenes, {(OUT / "demo.gif").stat().st_size // 1000} KB')


if __name__ == '__main__': main()
