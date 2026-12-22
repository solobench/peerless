"""Run a command the user named, on an exact copy of the staged, working or committed files.

The command gets no network, cannot read the original project folder or common credential folders, and can only write
inside its throwaway copy. The result counts for exactly the bytes it ran on.
"""
import unicodedata
import os, re, shlex, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
from . import staged
from .evidence import BASE, HARD, HOME, STATE, Refused, clean, digest, pack, preferences, root_of, scrub
from .journal import Journal

PRIVATE = ('.ssh', '.aws', '.gnupg', '.config/gh', '.netrc', '.docker', '.kube', '.azure', '.codex', '.claude', '.gemini', '.config/gcloud', '.config/op', '.config/git', '.git-credentials', '.npmrc', '.pypirc', '.m2/settings.xml', '.gradle/gradle.properties', 'Library/Keychains', 'Library/Application Support/Peerless', 'Library/Messages', 'Library/Mail', 'Library/Cookies')

# The home folder is closed for a test. Only tools live there that a test may need, never the files that hold their logins.
TOOLS = ('.pyenv', '.nvm', '.fnm', '.volta', '.nodenv', '.bun', '.deno', '.rustup', '.cargo', 'go/pkg', 'go/bin', '.goenv', '.rbenv', '.rvm', '.gem', '.bundle', '.asdf', '.sdkman', '.jenv', '.m2/repository', '.gradle/wrapper', '.gradle/caches', '.dotnet', '.nuget/packages',
         '.juliaup', '.julia', '.ghcup', '.elan', '.swiftly', '.pub-cache', '.pnpm-store', '.npm-global', '.virtualenvs', '.venvs', '.local/bin', '.local/lib', '.local/pipx', '.local/share/mise', '.local/share/uv', '.local/share/fnm', '.local/share/pnpm', '.local/share/virtualenvs',
         'miniconda3', 'anaconda3', 'miniforge3', 'mambaforge', '.conda', 'Library/Python', 'Library/pnpm', 'Library/Java', 'Library/Android/sdk', 'Library/Developer/Toolchains')
LOGINS = ('.cargo/credentials', '.cargo/credentials.toml', '.cargo/config', '.cargo/config.toml', '.gem/credentials', '.bundle/config', '.conda/.condarc', '.sdkman/etc/config', '.pub-cache/credentials.json', '.julia/servers', '.julia/logs', '.local/share/uv/credentials')
# Files with these names stay closed everywhere in the home folder, also inside a tool's folder or one the person added.
NAMES = r'/(\.env(\.[^/]*)?|\.?npmrc|\.?condarc|\.?netrc|\.pypirc|\.git-credentials|auth\.(toml|json)|[^/]*_history(\.[^/]*)?|id_(rsa|dsa|ecdsa|ed25519)|credentials(\.(toml|json|ya?ml|xml|ini|db))?)$'
# Where such a tool keeps its versions and packages. A test has an empty home folder of its own, so the tool has to be told.
PLACES = dict(CARGO_HOME='.cargo', RUSTUP_HOME='.rustup', GOMODCACHE='go/pkg/mod', PYENV_ROOT='.pyenv', RBENV_ROOT='.rbenv', NODENV_ROOT='.nodenv', VOLTA_HOME='.volta', NVM_DIR='.nvm', ASDF_DATA_DIR='.asdf', MISE_DATA_DIR='.local/share/mise', SDKMAN_DIR='.sdkman', JULIA_DEPOT_PATH='.julia', NUGET_PACKAGES='.nuget/packages')
SERVICES = ('com.apple.SecurityServer', 'com.apple.securityd.xpc', 'com.apple.securityd.general', 'com.apple.secd', 'com.apple.pasteboard.1', 'com.apple.nsurlsessiond')          # keychain, clipboard, and downloads in somebody else's name


def program(path):
    """What this program needs in order to start: itself, the file behind a link, its interpreter, and the libraries next to them. Never the whole folder it lives in."""
    out, todo, seen, home = [], [Path(path)], set(), HOME.resolve()
    while todo and len(seen) < 9:
        p = todo.pop(); q = Path(os.path.realpath(p))
        if q in seen or not q.is_file(): continue
        seen.add(q)
        for x in dict.fromkeys((p, q)):
            if home not in x.parents: continue          # outside the home folder nothing is closed
            out.append(x)
            if x.parent.name in ('bin', 'Scripts'): out += [y for y in (x.parent.parent / n for n in ('bin', 'lib', 'lib64', 'libexec', 'include', 'pyvenv.cfg')) if y.exists()]
        try:
            with q.open('rb') as f: first = f.readline(300)
        except OSError: continue
        if first.startswith(b'#!'): todo += [Path(w) for w in first[2:].decode(errors='replace').split() if w.startswith('/')]
    return out


def readable(command=''):
    """Folders in the home folder that a test may read: known tools, what is on PATH there, programs the command names in full, and what the person added."""
    home = HOME.resolve(); out = [home / t for t in TOOLS if (home / t).exists()]
    for d in os.environ.get('PATH', '').split(':'):
        p = Path(d)
        if not d or not p.is_absolute() or home not in p.resolve().parents: continue
        out += [p, p.resolve()]
        if p.name == 'bin': out += [y for y in (p.resolve().parent / n for n in ('lib', 'lib64', 'libexec', 'include', 'pyvenv.cfg')) if y.exists()]
    out += [Path(os.environ[k]) for k in PLACES if os.path.isabs(os.environ.get(k, '')) and home in Path(os.environ[k]).resolve().parents]
    try: words = shlex.split(command)
    except ValueError: words = command.split()
    for w in words:
        if w.startswith('/') and os.access(w, os.X_OK) and Path(w).is_file(): out += program(w)
    return list(dict.fromkeys(out + [Path(x) for x in preferences()['test_read']]))


def may_read(paths):
    """Let tests read these folders from now on. What holds keys or logins stays closed anyway."""
    home = HOME.resolve(); known = preferences()['test_read']; new = []
    for x in paths:
        p = Path(x).expanduser().resolve()
        if not p.exists(): raise Refused(f'{x} does not exist')
        if p == home or p in home.parents or p in [home / x for x in ('Library', '.config', '.local', '.local/share', 'Library/Application Support')]: raise Refused('name the folder of one tool. This one holds the data and logins of many programs')
        new.append(str(p))
    preferences(test_read=list(dict.fromkeys(known + new))); return new


SECRET = re.compile(r'(?i)(?:secret|token|password|passwd|api_?key)\s*=|\bsk-|\bgh[pousr]_|AKIA|\beyJ|-----BEGIN')          # a path in a command is fine


def moved():
    """The logins of a tool whose folder the person moved somewhere else."""
    return [Path(os.environ[k]) / x[len(v) + 1:] for k, v in PLACES.items() if os.path.isabs(os.environ.get(k, '')) for x in LOGINS if x.startswith(v + '/')]


def profile(copy, root, read=(), command=''):
    q = lambda p: '"' + str(p).replace('\\', '\\\\').replace('"', '\\"') + '"'
    home = HOME.resolve(); deny = [root, STATE, BASE, *(home / p for p in PRIVATE + LOGINS), *moved()]
    return '\n'.join(['(version 1)', '(allow default)', '(deny network*)', '(deny file-write*)', '(deny signal)', '(allow signal (target same-sandbox))', '(deny lsopen)', '(deny appleevent-send)', '(deny job-creation)', '(deny user-preference-read)', '(deny user-preference-write)',
                      '(deny mach-lookup ' + ' '.join(f'(global-name {q(s)})' for s in SERVICES) + ' (global-name-prefix "com.apple.metadata.mds"))', f'(deny file-read-data (subpath {q(home)}))', *(f'(allow file-read-data (subpath {q(p)}))' for p in readable(command)), *(f'(deny file-read* file-read-data (subpath {q(p)}))' for p in deny),          # both names: a rule for the narrower one wins over the wider one
                      f'(deny file-read* file-read-data (require-all (subpath {q(home)}) (regex #"{NAMES}")))',
                      *(f'(allow file-read* file-read-data (subpath {q(p)}))' for p in read),
                      *(f'(allow file-read-metadata (literal {q(p)}))' for p in Path(os.path.realpath(copy)).parents),          # Git asks for the names above it, and reads nothing there
                      f'(allow file-read* file-read-data file-write* (subpath {q(copy)}))', '(allow file-write* (literal "/dev/null") (literal "/dev/tty") (literal "/dev/stdout") (literal "/dev/stderr"))'])


def wrapped(args, copy, root, unsafe=False, read=(), command=''):
    """The command inside the strongest isolation this system offers, and its name for the record."""
    if unsafe: return args, 'no isolation'
    if sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').exists(): return ['/usr/bin/sandbox-exec', '-p', profile(copy, root, read, command), *args], 'macOS sandbox, no network'
    tool = shutil.which('bwrap', path='/usr/bin:/bin:/usr/local/bin')
    if tool:
        home = HOME.resolve(); hide = ['--tmpfs', str(home)] + [x for p in readable(command) for x in ('--ro-bind', str(p), str(p))] + [x for p in (root, STATE, BASE, *(home / p for p in PRIVATE + LOGINS), *moved()) for x in (('--tmpfs', str(p)) if Path(p).is_dir() else ('--ro-bind', '/dev/null', str(p)) if Path(p).is_file() else ())] + [x for p in read for x in ('--ro-bind', str(p), str(p))]
        return [tool, '--ro-bind', '/', '/', '--dev', '/dev', '--proc', '/proc', *hide, '--bind', str(copy), str(copy), '--unshare-net', '--unshare-pid', '--die-with-parent', '--chdir', str(copy / 'files'), *args], 'bubblewrap, no network'
    raise Refused('no sandbox is available on this system. Install bubblewrap, or repeat with --no-sandbox if you trust this command')


def spelled(root, rel):
    """The same path as the disk spells it. Links are left alone, so that the check for them still sees them."""
    plain = lambda n: unicodedata.normalize('NFC', n).casefold(); at = Path(root); out = []
    for part in Path(rel).parts:
        names = os.listdir(at) if at.is_dir() else []
        out.append(part if part in names else next((n for n in names if plain(n) == plain(part)), part)); at = at / out[-1]
    return str(Path(*out)) if out else rel


def advice(root, command, extra, copy, text):
    """The usual reasons why a command works in the project and not in the copy."""
    if str(root) + '/' in command: return 'The command names a file in the project folder itself, and a test cannot read that. Name it from here, such as .venv/bin/python, and add its folder with --with .venv'
    gone = [n for n in ('node_modules', '.venv', 'venv', 'vendor') if (root / n).is_dir() and n not in extra and not (copy / n).exists()]
    if gone: return f"{gone[0]} is not in the copy, because it is not staged. If the test needs it, repeat with: --with {gone[0]}" + (f'. Name its Python too: {gone[0]}/bin/python' if 'venv' in gone[0] and gone[0] + '/' not in command else '')
    if 'Operation not permitted' in text or 'PermissionError' in text: return 'A test cannot read your home folder, except for common tools. If this one needs a tool that lives there, name its folder once: peerless test --read FOLDER'
    return ''


def run(root, c, command, side='staged', commit='', extra=(), timeout=300, unsafe=False, folder=None, identity='', stop=lambda: False):
    """Execute once. Returns facts only: nothing is recorded here."""
    root = root_of(root)
    if not command.strip() or len(command) > 2000: raise Refused('name the command to run, for example: peerless test "python -m pytest -q"')
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700); home = Path(tempfile.mkdtemp(dir=STATE, prefix='worker-check-')).resolve(); copy = home / 'files'
    try:
        mixed = []; strange = False
        if folder: shutil.copytree(folder, copy, symlinks=True); scope, dropped = None, []
        else: scope, dropped = staged.export(root, c, copy, commit, side, whole=True)
        for rel in extra:
            src = root / rel
            if src.exists() and '..' not in Path(rel).parts and not Path(rel).is_absolute(): rel = spelled(root, rel); src = root / rel          # as the disk spells it, because Git asks for exactly that
            if Path(rel).is_absolute() or '..' in Path(rel).parts or src.is_symlink() or any((root / x).is_symlink() for x in Path(rel).parents) or not src.exists(): raise Refused('--with needs a file or folder inside this project')
            if not staged.place(copy, rel) and ((copy / rel).is_symlink() or not (copy / rel).exists()): raise Refused(f'--with {rel}: a link of the same name is staged')
            there = os.path.lexists(copy / rel); strange |= there          # it replaces or joins something staged
            if subprocess.run(['/bin/cp', *(['-c'] if sys.platform == 'darwin' else []), '-R', str(src) + ('/.' if there and src.is_dir() else ''), str(copy / rel)], capture_output=True).returncode: shutil.copytree(src, copy / rel, symlinks=True, dirs_exist_ok=True) if src.is_dir() else shutil.copy2(src, copy / rel)
            mixed.append(rel)
            # Folders that Git ignores, such as node_modules, can never be part of a commit. Anything else may be a file somebody forgot to stage.
            strange |= bool(staged.git(root, 'ls-files', '-z', '--', rel)) or not staged.git(root, 'check-ignore', '--', rel, ok=(0, 1)).strip()
        (home / 'home').mkdir(); (home / 'tmp').mkdir()
        env = dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), HOME=str(home / 'home'), TMPDIR=str(home / 'tmp'), LANG='en_US.UTF-8', PYTHONDONTWRITEBYTECODE='1', NO_COLOR='1', CI='1', PEERLESS_CHECK='1') | {k: os.environ.get(k) or str(HOME / v) for k, v in PLACES.items() if os.environ.get(k) or (HOME / v).is_dir()}
        args, isolation = wrapped(['/bin/sh', '-c', ': > "$TMPDIR/.started"; exec /bin/sh -c "$1"', 'sh', command], home, root, unsafe, command=command); begin = time.time()
        child = subprocess.Popen(args, cwd=copy, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        os.set_blocking(child.stdout.fileno(), False); out = b''; why = ''
        while True:
            try: out = (out + (os.read(child.stdout.fileno(), 65536) or b''))[-200_000:]
            except BlockingIOError: pass
            if child.poll() is not None and not why:
                try:
                    while chunk := os.read(child.stdout.fileno(), 65536): out = (out + chunk)[-200_000:]
                except BlockingIOError: pass
                break
            if why: break
            if time.time() - begin > timeout: why = f'stopped after {timeout} seconds'
            elif stop(): why = 'cancelled'
            time.sleep(0.02)
        if why or child.poll() is None:
            for s in (signal.SIGTERM, signal.SIGKILL):
                try: os.killpg(child.pid, s); child.wait(2)
                except (ProcessLookupError, subprocess.TimeoutExpired): pass
        else:
            try: os.killpg(child.pid, signal.SIGKILL)          # anything the command left running
            except (ProcessLookupError, PermissionError): pass
        child.stdout.close(); code = child.returncode; text = out.decode(errors='replace').replace(str(copy), '.'); hint = advice(root, command, extra, copy, text) if code or why else ''; text = text.replace(str(HOME.resolve()) + '/', '~/')          # a line with a full home path would be hidden as private
        if not (home / 'tmp' / '.started').exists(): why = why or 'the isolation could not start, so the command never ran'
        outcome = 'error' if why or code in (126, 127) else 'passed' if code == 0 else 'failed'
        return dict(outcome=outcome, exit=code, seconds=round(time.time() - begin, 2), why=why or ('command not found in the isolated copy' if code == 127 else ''), tail='\n'.join(scrub(clean(l, 400))[0] for l in text.splitlines()[-25:]),
                    identity=scope.identity if scope else identity, target=scope.side if scope else side, environment='mixed' if strange else 'copy', mixed=mixed, absent=scope.absent if scope else [], hint=hint if not unsafe else '', secrets=[p for p in scope.private if any(HARD.match(x) for x in Path(p).parts)] if scope else [], isolation=isolation, dropped=dropped, files={} if not scope else {x['path']: [(scope.base.get(x.get('was', x['path'])) or [0, None])[1], (scope.now.get(x['path']) or [0, None])[1]] for x in scope.changes}, omitted=scope.omitted if scope else [])
    finally: shutil.rmtree(home, ignore_errors=True)


def key(command, extra=()):
    """The same command with the same extra files is the same check, however it was started."""
    return digest(pack([command.strip(), sorted(map(str, extra))]))[:12]


def label(command):
    """A short readable name. A full path says where this computer keeps a program, not what the check does."""
    try: words = shlex.split(command)
    except ValueError: words = command.split()
    return ' '.join(Path(w).name if w.startswith('/') else re.sub(r'(?<![\w.~])/(?:[^\s"\'/]+/)+([^\s"\'/]+)', r'\1', w) for w in words)[:80]


def called(known, command, extra=()):
    return next((n for n, v in known.items() if key(v['command'], v['extra']) == key(command, extra)), '') or label(command)


def saved(store, root, caller='claude'):
    """Commands the user approved for this folder. Assistants may run these by name and nothing else."""
    with store.db() as db:
        b = store.bind(db, root_of(root), caller)
        return {r['name']: dict(command=r['command'], extra=[x for x in r['extra'].split('\0') if x], required=bool(r['required'])) for r in db.execute('SELECT * FROM commands WHERE project=? ORDER BY name', (b['project'],))}


def required(store, root, caller='claude'):
    return [dict(check=key(v['command'], v['extra']), name=n) for n, v in saved(store, root, caller).items() if v['required']]


def save(store, root, name, command, extra=(), required=True, caller='claude'):
    if not re.fullmatch(r'[a-z0-9][a-z0-9 _-]{0,39}', name): raise Refused('use a short lowercase name')
    if SECRET.search(command): raise Refused('the command looks like it contains a secret')
    old = saved(store, root, caller).get(name)
    with store.db() as db:
        b = store.bind(db, root_of(root), caller); db.execute('INSERT OR REPLACE INTO commands VALUES(?,?,?,?,?)', (b['project'], name, command, '\0'.join(extra), int(required)))
    if old and key(old['command'], old['extra']) != key(command, extra):          # the name now means another command. What the old one said is no longer asked, but it stays visible
        log = Journal(store, root, caller); run = log.current(create=False); gone = key(old['command'], old['extra'])
        was = [e['data']['outcome'] for e in log.events(run) if e['kind'] == 'check.finished' and e['data']['check'] == gone] if run else []
        if was: log.append(run, 'check.set_aside', dict(check=gone, name=name, reason=f"its command was {label(old['command'])}{', with ' + ', '.join(old['extra']) if old['extra'] else ''}, last result {was[-1]}. You saved another command under this name"))


def record(store, root, command, caller='claude', name='', side='staged', commit='', extra=(), required=True, covers=(), timeout=300, unsafe=False, label=''):
    """Run and add the result to the current task."""
    log = Journal(store, root, caller); run_id = log.current(label=label); k = key(command, extra); name = name or called(saved(store, root, caller), command, extra)
    log.append(run_id, 'check.started', dict(check=k, name=name))
    r = run(root, store.settings(root_of(root)), command, side, commit, extra, timeout, unsafe)
    log.append(run_id, 'scope.seen', dict(identity=r['identity'], scope=r['target'], files=r['files'], omitted=r['omitted']), id=f"seen-{r['target']}-{r['identity']}")
    log.append(run_id, 'check.finished', dict(check=k, name=name, outcome=r['outcome'], exit=r['exit'], seconds=r['seconds'], identity=r['identity'], absent=len(r.get('absent') or []), target=r['target'], environment='mixed' if unsafe else r['environment'], mixed=r['mixed'], isolation=r['isolation'], required=required, covers=list(covers)))
    return r | dict(check=k, name=name, task=run_id)
