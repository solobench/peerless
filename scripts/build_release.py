#!/usr/bin/env python3
"""Build the files for a release from the committed source, never from the working folder.

  scripts/build_release.py                      this computer's platform
  scripts/build_release.py macos-arm64 macos-x86_64 linux-x86_64
Needs uv and network access to fetch the pinned Python and the hash-locked packages. Output: dist/
"""
import gzip, hashlib, io, os, platform, re, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; DIST = ROOT / 'dist'; PYTHON = '3.13.18'
TARGETS = {'macos-arm64': ('macos-aarch64-none', 'aarch64-apple-darwin', 'Darwin arm64'), 'macos-x86_64': ('macos-x86_64-none', 'x86_64-apple-darwin', 'Darwin x86_64'), 'linux-x86_64': ('linux-x86_64-gnu', 'x86_64-unknown-linux-gnu', 'Linux x86_64')}
APP = re.compile(r'^src/peerless/(?:[\w-]+\.py|data/[\w.-]+\.(?:json|txt)|web/[\w.-]+\.(?:html|css|js|svg|woff2|txt))$')          # everything else stays out
DOCS = re.compile(r'^(?:LICENSE|README\.md|CHANGELOG\.md|SECURITY\.md|SUPPORT\.md|CONTRIBUTING\.md|docs/(?:media/)?[\w.-]+\.(?:md|png|gif|svg)|skills/peerless/SKILL\.md|\.claude-plugin/\w+\.json|\.codex-plugin/plugin\.json)$')
BROWSER = '# macOS marks files that came through a browser and blocks programs without an Apple signature. Say so before anything is run.\nQ="$(xattr -p com.apple.quarantine "$H/runtime/bin/python" 2>/dev/null | cut -d\';\' -f1)"\nif [ -n "$Q" ] && [ $((0x$Q & 0x40)) -eq 0 ]; then\n  echo "macOS would block this copy: it came through a browser, and Peerless is not signed by Apple." >&2\n  echo "Use the download command from the README instead. It also checks the file. Nothing was run or changed." >&2; exit 1\nfi\n'
# Needed only by the sign-in part of the MCP client library, which a local server never loads. No Intel Mac build exists.
LEAVE_OUT = ('cryptography', 'cffi', 'pycparser', 'pyjwt')
DROP = ('test', 'idlelib', 'turtledemo', 'tkinter', 'lib2to3', 'ensurepip', 'pydoc_data', 'distutils')


def sh(*a, **k): return subprocess.run([str(x) for x in a], check=True, **k)
def out(*a, **k): return subprocess.run([str(x) for x in a], check=True, capture_output=True, text=True, **k).stdout.strip()


def source(folder):
    """Committed files only."""
    if out('git', 'status', '--porcelain', cwd=ROOT): print('note: uncommitted changes are NOT part of this build', file=sys.stderr)
    data = subprocess.run(['git', 'archive', 'HEAD'], cwd=ROOT, check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as t: t.extractall(folder, filter='data')
    return out('git', 'rev-parse', 'HEAD', cwd=ROOT), int(out('git', 'log', '-1', '--format=%ct', cwd=ROOT))


def packages(lock, target):
    """The same pinned hashes, without the packages that are left out."""
    keep, skip = [], False
    for l in lock.read_text().splitlines():
        if re.match(r'^[a-z]', l): skip = l.split('==')[0].split('[')[0] in LEAVE_OUT
        if not skip or not l.strip(): keep.append(l)
    target.write_text('\n'.join(keep) + '\n'); return target


def notices(site, runtime, target):
    parts = ['This download contains Peerless (MIT, see LICENSE) and the unmodified third-party software below.\n']
    for d in sorted(site.glob('*.dist-info')):
        meta = (d / 'METADATA').read_text(errors='replace').partition('\n\n')[0]; get = lambda k: (re.search(rf'^{k}: (.+)$', meta, re.M) or [None, 'not stated'])[1]; texts = [f for f in d.rglob('*') if f.is_file() and re.search(r'(?i)licen[cs]e|copying|notice', f.name)]
        parts.append(f"\n{'=' * 78}\n{get('Name')} {get('Version')}\nLicence: {get('License-Expression') if 'License-Expression' in meta else get('License')}\n\n" + '\n\n'.join(f.read_text(errors='replace').strip() for f in texts))
    lic = next((p for p in runtime.rglob('LICENSE.txt')), None); parts.append(f"\n{'=' * 78}\nPython {PYTHON}, standalone build by the python-build-standalone project\n\n" + (lic.read_text(errors='replace') if lic else 'Python Software Foundation License, https://docs.python.org/3/license.html')); target.write_text('\n'.join(parts))


def bundle(name, src, commit, when, version, work):
    key, wheel, system = TARGETS[name]; top = work / f'peerless-{version}-{name}'; top.mkdir(); got = work / ('py-' + name); sh('uv', 'python', 'install', '--quiet', '--no-bin', '--install-dir', got, f'cpython-{PYTHON}-{key}', env=os.environ | dict(UV_PYTHON_INSTALL_DIR=str(got)))
    real = next(p for p in got.iterdir() if p.is_dir() and not p.is_symlink() and p.name.startswith('cpython-')); runtime = top / 'runtime'; shutil.copytree(real, runtime, symlinks=True); lib = next(runtime.glob('lib/python3.*')); site = lib / 'site-packages'
    for d in DROP: shutil.rmtree(lib / d, ignore_errors=True)
    for p in [*site.iterdir(), *runtime.glob('lib/*.a'), *([runtime / 'lib/libpython3.13.dylib'] if 'apple' in wheel else []), *lib.glob('config-*'), *runtime.glob('lib/tcl*'), *runtime.glob('lib/tk*'), *runtime.glob('lib/libtcl*'), *runtime.glob('lib/libtk*'), *runtime.glob('lib/itcl*'), *runtime.glob('lib/thread*'), *lib.glob('lib-dynload/_tkinter*'), *lib.glob('lib-dynload/*test*'), runtime / 'include', runtime / 'share', runtime / 'lib/pkgconfig', lib / 'EXTERNALLY-MANAGED']:
        if p.is_dir() and not p.is_symlink(): shutil.rmtree(p)
        else: p.unlink(missing_ok=True)
    for p in (runtime / 'bin').iterdir():
        if not re.fullmatch(r'python(?:3(?:\.13)?)?', p.name): p.unlink()
    sh('uv', 'pip', 'install', '--quiet', '--python', sys.executable, '--python-version', '3.13', '--python-platform', wheel, '--target', site, '--no-deps', '--require-hashes', '--only-binary', ':all:', '--no-compile-bytecode', '-r', packages(src / 'requirements.lock', work / 'bundle.lock')); shutil.rmtree(site / 'bin', ignore_errors=True); (site / '.lock').unlink(missing_ok=True)
    for p in [*runtime.rglob('__pycache__'), *(t for t in site.glob('*/tests') if t.is_dir())]: shutil.rmtree(p, ignore_errors=True)
    for p in site.glob('*.dist-info/RECORD'):                              # start scripts are not shipped, and their checksum depends on the Python that builds
        p.write_text(''.join(l for l in p.read_text().splitlines(True) if not re.match(r'"?(?:\.\./)*bin/', l)))
    for p in lib.glob('_sysconfigdata*.py'): p.write_text(p.read_text().replace(str(real), '/peerless-runtime').replace(str(got), '/peerless-runtime'))          # the build folder's name does not belong in a download
    # Some libraries were built on GitHub's Macs and name that home folder themselves, so on CI only the folders of this build count.
    own = (work, ROOT) if os.environ.get('CI') else (work, ROOT, Path.home())
    for p in runtime.rglob('*'):
        if p.is_file() and not p.is_symlink() and any(str(x).encode() in p.read_bytes() for x in own): raise SystemExit(f'a path of this computer is inside {p.relative_to(top)}')
    for f in sorted(p for p in src.rglob('*') if p.is_file()):
        rel = str(f.relative_to(src))
        if APP.match(rel): to = top / 'app' / rel.removeprefix('src/')
        elif DOCS.match(rel): to = top / rel
        else: continue
        to.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, to)
    shutil.copy2(src / 'requirements.lock', top / 'app/requirements.lock'); shutil.copy2(src / 'scripts/bundle_install.sh', top / 'install.sh'); (top / 'install.sh').chmod(0o755); (top / 'VERSION').write_text(version + '\n'); (top / 'SYSTEM').write_text(system + '\n'); (top / 'COMMIT').write_text(commit + '\n')
    (top / 'peerless').write_text('#!/bin/sh\n# Run Peerless from this folder without installing it.\nH=$(cd "$(dirname "$0")" && pwd -P)\n' + BROWSER + 'exec "$H/runtime/bin/python" -I -B -c \'import sys;sys.path.insert(0,sys.argv.pop(1));from peerless.cli import run_cli;run_cli()\' "$H/app" "$@"\n'); (top / 'peerless').chmod(0o755); notices(site, runtime, top / 'THIRD_PARTY_NOTICES.txt')
    files = sorted(p for p in top.rglob('*') if p.is_file() and not p.is_symlink()); (top / 'CONTENTS.sha256').write_text('\n'.join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(top)}" for p in files) + '\n'); return pack(top, when)


def pack(top, when):
    """The same input gives the same bytes: sorted names, one date, no user names."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w', format=tarfile.PAX_FORMAT) as t:
        for p in [top, *sorted(top.rglob('*'))]:
            i = t.gettarinfo(str(p), str(p.relative_to(top.parent))); i.uid = i.gid = 0; i.uname = i.gname = ''; i.mtime = when; i.mode = 0o755 if p.is_dir() or i.mode & 0o100 else 0o644
            if i.isreg():
                with open(p, 'rb') as f: t.addfile(i, f)
            else: t.addfile(i)
    to = DIST / f'{top.name}.tar.gz'
    with open(to, 'wb') as f, gzip.GzipFile('', 'wb', 9, f, mtime=0) as z: z.write(raw.getvalue())
    return to


def main():
    here = {'Darwin arm64': 'macos-arm64', 'Darwin x86_64': 'macos-x86_64', 'Linux x86_64': 'linux-x86_64'}.get(f'{platform.system()} {platform.machine()}'); names = sys.argv[1:] or [here]
    if not names[0] or set(names) - set(TARGETS): raise SystemExit('platforms: ' + ', '.join(TARGETS))
    DIST.mkdir(exist_ok=True); made = []
    with tempfile.TemporaryDirectory() as t:
        work = Path(t).resolve(); src = work / 'src'; src.mkdir(); commit, when = source(src); version = re.search(r"__version__ = '(.+?)'", (src / 'src/peerless/__init__.py').read_text())[1]
        for n in names: made.append(bundle(n, src, commit, when, version, work))
        env = os.environ | dict(SOURCE_DATE_EPOCH=str(when)); sh('uv', 'build', '--quiet', '--wheel', '--out-dir', DIST, src, env=env); made.append(next(DIST.glob(f'peerless_mcp-{version}-*.whl')))
        import zipfile
        inside = set(zipfile.ZipFile(made[-1]).namelist()); lost = [r for p in (src / 'src/peerless').rglob('*') if p.is_file() and APP.match(str(p.relative_to(src))) and (r := str(p.relative_to(src / 'src'))) not in inside]
        if lost: raise SystemExit('the wheel is missing: ' + ', '.join(sorted(lost)))
    sums = DIST / 'SHA256SUMS'; old = dict(reversed(l.split('  ')) for l in sums.read_text().splitlines()) if sums.exists() else {}; old |= {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in made}; sums.write_text(''.join(f'{v}  {k}\n' for k, v in sorted(old.items()) if (DIST / k).exists()))
    for p in made: print(f'{p.name:40} {p.stat().st_size / 1e6:6.1f} MB')
    print('from commit', commit)


if __name__ == '__main__': main()
