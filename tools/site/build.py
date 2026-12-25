"""Builds the local product page into dist/site from the packaged viewer, a real run of the offline example and the files in dist.

    python3 tools/site/build.py [--serve] [--published https://github.com/OWNER/peerless/releases/download/v6.2.1]

Nothing is uploaded. Without --published no download is offered, because there is none yet."""
import argparse, hashlib, html, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; WEB = ROOT / 'src/peerless/web'
OWN = ('site.css', 'chat.js', 'waves.js', 'mark.svg')
REPO = 'https://github.com/solobench/peerless'; HOME = 'https://solobench.github.io/peerless/'
KIND = {'macos-arm64': ('Mac with Apple silicon', 1), 'macos-x86_64': ('Mac with Intel', 2), 'py3-none-any.whl': ('Python 3.11 or later', 3)}


def example():
    """The offline example, run now. Every quoted line on the page comes from here."""
    with tempfile.TemporaryDirectory() as t:
        env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'TMPDIR')} | dict(HOME=t, PEERLESS_HOME=t + '/h', PEERLESS_STATE=t + '/s', PYTHONPATH=str(ROOT / 'src'), NO_COLOR='1', COLUMNS='80')
        r = subprocess.run([sys.executable, '-B', '-m', 'peerless', 'demo', '--staged'], env=env, cwd=t, capture_output=True, text=True, timeout=300)
    if r.returncode: sys.exit('the example failed:\n' + r.stdout[-800:] + r.stderr[-800:])
    return r.stdout


def one(pattern, text, what):
    m = re.search(pattern, text, re.M | re.S)
    if not m: sys.exit(f'the example no longer shows {what}. Adapt the page before publishing it')
    return m[1]


def files(base):
    dist = ROOT / 'dist'; sums = dict(reversed(l.split()) for l in (dist / 'SHA256SUMS').read_text().splitlines()) if (dist / 'SHA256SUMS').is_file() else {}; out = []
    sys.path.insert(0, str(ROOT / 'src')); from peerless import __version__
    sums = {k: v for k, v in sums.items() if re.match(r'peerless(?:_mcp)?-' + re.escape(__version__) + '-', k)}          # older builds stay in the folder, and are not in this release
    for name, digest in sums.items():
        label = next(((l, n) for k, (l, n) in KIND.items() if k in name), None); f = dist / name
        if not label or not f.is_file(): continue
        if hashlib.sha256(f.read_bytes()).hexdigest() != digest: sys.exit(name + ' does not match SHA256SUMS')
        link = f'<a class="button" href="{html.escape(base)}/{name}">Download</a>' if base else '<span class="waiting">Not published yet</span>'
        out.append((label[1], f'<div class="file"><b>{label[0]}</b><span>{name}, {f.stat().st_size / 1e6:.1f} MB</span><code>sha256 {digest}</code><span>{link}</span></div>'))
    return ''.join(x for _, x in sorted(out))


def build(target, base='', saved=''):
    sys.path.insert(0, str(ROOT / 'src')); from peerless import __version__
    run = Path(saved).read_text() if saved else example(); e = html.escape; final, target = target, target.with_name(target.name + '.new'); shutil.rmtree(target, ignore_errors=True); (target / 'example').mkdir(parents=True)          # the old site stays until the new one is complete
    for f in WEB.iterdir():
        if f.is_file() and f.name not in ('index.html', 'live.js'): shutil.copy2(f, target / 'example' / f.name)          # the page that reads a project is not part of a public page
    page = (WEB / 'index.html').read_text().replace('<html lang="en">', '<html lang="en" data-source="example">').replace('<head>', '<head><meta name="robots" content="noindex">').replace('="/', '="'); (target / 'example/index.html').write_text(page)
    made = files(base); readme = (ROOT / 'README.md').read_text(); argue = (ROOT / 'docs/disagreement.md').read_text(); tidy = lambda s: '\n'.join(l.strip() for l in s.strip().splitlines())
    values = dict(version=__version__, stamp=hashlib.sha256(b''.join((HERE / n).read_bytes() for n in OWN)).hexdigest()[:8], repo=REPO, home=HOME, downloads=made or '<p>No build is available.</p>',
                  demo=e(one(r'^(curl -fsSL \S+/get\.sh \| sh -s demo)$', readme, 'the demo command')), install=e(one(r'^(curl -fsSL \S+/get\.sh \| sh)$', readme, 'the install command')),
                  status='' if base else '<p class="waiting">Not published yet. These are the commands and files that will be offered.</p>',
                  finding=e('Codex\n' + re.sub(r'\s+', ' ', one(r'- (F-[0-9a-f]+: .*?)\n\s+- ', run, 'the finding'))),
                  both=e(one(r'^\s*(PASSED  deadline  on the working files)', run, 'the passing check') + '\n' + one(r'^\s*(FAILED  deadline  on the staged files)', run, 'the failing check')),
                  stale=e(tidy(one(r'(OLD  Latest change needs review.*?Gemini saw version \w, not \w)', run, 'the stale status')).replace('SIMULATED REVIEWERS, offline example\n', '')),
                  settle=e(tidy(one(r'(CLAIM CONFIRMED.*?approved\.)', argue, 'the settled claim'))), review=e(one(r'```console\n(STOP .*?)```', readme, 'the real review').rstrip().replace('\n    ', ' ')))          # the page wraps lines itself
    text = (HERE / 'page.html').read_text()
    for k, v in values.items(): text = text.replace('{{' + k + '}}', v)
    if '{{' in text: sys.exit('a value is missing: ' + re.search(r'{{.*?}}', text)[0])
    (target / 'index.html').write_text(text); [shutil.copy2(HERE / n, target / n) for n in OWN]; [shutil.copy2(ROOT / 'docs/media' / n, target / n) for n in ('social.png', 'tokens-dark.svg', 'tokens-phone-dark.svg')]; (target / '.nojekyll').write_text(''); (target / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nSitemap: {HOME}sitemap.xml\n'); (target / 'sitemap.xml').write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{HOME}</loc></url></urlset>\n'); final.mkdir(exist_ok=True); [shutil.rmtree(x) if x.is_dir() else x.unlink() for x in final.iterdir()]; [x.rename(final / x.name) for x in target.iterdir()]; target.rmdir(); return final


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--out', default=str(ROOT / 'dist/site')); a.add_argument('--published', default=''); a.add_argument('--transcript', default='', help='a saved run of peerless demo, while working on the design'); a.add_argument('--serve', type=int, nargs='?', const=8790); x = a.parse_args()
    if x.published and not re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+/releases/download/v[\w.-]+', x.published): sys.exit('--published needs the address of the release')
    made = build(Path(x.out), x.published, x.transcript); print(made / 'index.html')
    if x.serve:
        import functools, http.server
        print(f'http://127.0.0.1:{x.serve}/  stop with Ctrl+C', flush=True); http.server.ThreadingHTTPServer(('127.0.0.1', x.serve), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(made))).serve_forever()
