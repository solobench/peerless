"""Builds the local product page into dist/site from the packaged viewer, a real run of the offline example and the files in dist.

    python3 tools/site/build.py [--serve] [--published https://github.com/OWNER/peerless/releases/download/v6.0.0]

Nothing is uploaded. Without --published no download is offered, because there is none yet."""
import argparse, hashlib, html, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; WEB = ROOT / 'src/peerless/web'
KIND = {'macos-arm64': ('Mac with Apple silicon', 1), 'macos-x86_64': ('Mac with Intel', 2), 'py3-none-any.whl': ('Python 3.11 or later', 3)}


def example():
    """The offline example, run now. Every quoted line on the page comes from here."""
    with tempfile.TemporaryDirectory() as t:
        env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'TMPDIR')} | dict(HOME=t, PEERLESS_HOME=t + '/h', PEERLESS_STATE=t + '/s', PYTHONPATH=str(ROOT / 'src'), NO_COLOR='1', COLUMNS='80')
        r = subprocess.run([sys.executable, '-B', '-m', 'peerless', 'demo'], env=env, cwd=t, capture_output=True, text=True, timeout=300)
    if r.returncode: sys.exit('the example failed:\n' + r.stdout[-800:] + r.stderr[-800:])
    return r.stdout


def one(pattern, text, what):
    m = re.search(pattern, text, re.M | re.S)
    if not m: sys.exit(f'the example no longer shows {what}. Adapt the page before publishing it')
    return m[1]


def files(base):
    dist = ROOT / 'dist'; sums = dict(reversed(l.split()) for l in (dist / 'SHA256SUMS').read_text().splitlines()) if (dist / 'SHA256SUMS').is_file() else {}; out = []
    for name, digest in sums.items():
        label = next(((l, n) for k, (l, n) in KIND.items() if k in name), None); f = dist / name
        if not label or not f.is_file(): continue
        if hashlib.sha256(f.read_bytes()).hexdigest() != digest: sys.exit(name + ' does not match SHA256SUMS')
        link = f'<a class="button" href="{html.escape(base)}/{name}">Download</a>' if base else '<span class="waiting">Not published yet</span>'
        out.append((label[1], f'<div class="file"><b>{label[0]}</b><span>{name}, {f.stat().st_size / 1e6:.1f} MB</span><code>sha256 {digest}</code><span>{link}</span></div>'))
    return ''.join(x for _, x in sorted(out))


def build(target, base=''):
    sys.path.insert(0, str(ROOT / 'src')); from peerless import __version__
    run = example(); e = html.escape; shutil.rmtree(target, ignore_errors=True); (target / 'example').mkdir(parents=True)
    for f in WEB.iterdir():
        if f.is_file() and f.name not in ('index.html', 'live.js'): shutil.copy2(f, target / 'example' / f.name)          # the page that reads a project is not part of a public page
    page = (WEB / 'index.html').read_text().replace('<html lang="en">', '<html lang="en" data-source="example">').replace('="/', '="'); (target / 'example/index.html').write_text(page)
    checks = re.findall(r'^\s+equal\s+(now=.*?)$', run, re.M); made = files(base); readme = (ROOT / 'README.md').read_text()
    values = dict(version=__version__, transcript=e(run.strip()), good=e(one(r'^  -\s+(return .*?)$', run, 'the line before')), bad=e(one(r'^  \+\s+(return .*?)$', run, 'the staged line')), equal_bad=e('At the deadline: ' + re.sub(r'\s+', ' ', checks[0])), equal_good='At the deadline the invitation is refused, as the rule says.',
                  finding=e(re.sub(r'\s+', ' ', one(r'- F-[0-9a-f]+: (.*?)\n\s+- ', run, 'the finding'))), counterexample=e(one(r'(FAILED  deadline  on the staged files.*?wrong result: equal)', run, 'the failing check')), stale=e(one(r'(OLD  Latest change needs review.*?Gemini saw version \w, not \w)', run, 'the stale status')),
                  availability='Install Peerless' if base else 'See how to install it', state='fine' if base else 'waiting', status='Check the sum before you unpack a file.' if base else 'Peerless is not published yet. These are the files of the present build, so you can see what will be offered. There is nothing to download from this page.',
                  downloads=made or '<p>No build is available.</p>', install=e(one(r'```sh\n(curl .*?)```', readme, 'the install commands').strip()))
    text = (HERE / 'page.html').read_text()
    for k, v in values.items(): text = text.replace('{{' + k + '}}', v)
    if '{{' in text: sys.exit('a value is missing: ' + re.search(r'{{.*?}}', text)[0])
    (target / 'index.html').write_text(text); shutil.copy2(HERE / 'site.css', target / 'site.css'); return target


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--out', default=str(ROOT / 'dist/site')); a.add_argument('--published', default=''); a.add_argument('--serve', type=int, nargs='?', const=8790); x = a.parse_args()
    if x.published and not re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+/releases/download/v[\w.-]+', x.published): sys.exit('--published needs the address of the release')
    made = build(Path(x.out), x.published); print(made / 'index.html')
    if x.serve:
        import functools, http.server
        print(f'http://127.0.0.1:{x.serve}/  stop with Ctrl+C', flush=True); http.server.ThreadingHTTPServer(('127.0.0.1', x.serve), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(made))).serve_forever()
