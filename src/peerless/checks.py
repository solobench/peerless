"""Run a command the user named, on an exact copy of the staged, working or committed files.

The command gets no network, cannot read the original project folder or common credential folders, and can only write
inside its throwaway copy. The result counts for exactly the bytes it ran on.
"""
import os, re, shlex, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
from . import staged
from .evidence import BASE, HOME, STATE, Refused, clean, digest, pack, root_of, scrub
from .journal import Journal

PRIVATE = ('.ssh', '.aws', '.gnupg', '.config/gh', '.netrc', '.docker', '.kube', '.codex', '.claude', '.gemini', 'Library/Keychains', 'Library/Application Support/Peerless', 'Library/Messages', 'Library/Mail', 'Library/Cookies')

SECRET = re.compile(r'(?i)(?:secret|token|password|passwd|api_?key)\s*=|\bsk-|\bgh[pousr]_|AKIA|\beyJ|-----BEGIN')          # a path in a command is fine


def profile(copy, root):
    q = lambda p: '"' + str(p).replace('\\', '\\\\').replace('"', '\\"') + '"'
    deny = [root, STATE, BASE, *(HOME / p for p in PRIVATE)]
    return '\n'.join(['(version 1)', '(allow default)', '(deny network*)', '(deny file-write*)', *(f'(deny file-read* (subpath {q(p)}))' for p in deny),
                      f'(allow file-read* file-write* (subpath {q(copy)}))', '(allow file-write* (literal "/dev/null") (literal "/dev/tty") (literal "/dev/stdout") (literal "/dev/stderr"))'])


def wrapped(args, copy, root, unsafe=False):
    """The command inside the strongest isolation this system offers, and its name for the record."""
    if unsafe: return args, 'no isolation'
    if sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').exists(): return ['/usr/bin/sandbox-exec', '-p', profile(copy, root), *args], 'macOS sandbox, no network'
    tool = shutil.which('bwrap', path='/usr/bin:/bin:/usr/local/bin')
    if tool:
        hide = [x for p in (root, STATE, BASE, *(HOME / p for p in PRIVATE)) if Path(p).is_dir() for x in ('--tmpfs', str(p))]
        return [tool, '--ro-bind', '/', '/', '--dev', '/dev', '--proc', '/proc', *hide, '--bind', str(copy), str(copy), '--unshare-net', '--unshare-pid', '--die-with-parent', '--chdir', str(copy / 'files'), *args], 'bubblewrap, no network'
    raise Refused('no sandbox is available on this system. Install bubblewrap, or repeat with --no-sandbox if you trust this command')


def run(root, c, command, side='staged', commit='', extra=(), timeout=300, unsafe=False, folder=None, identity='', stop=lambda: False):
    """Execute once. Returns facts only: nothing is recorded here."""
    root = root_of(root)
    if not command.strip() or len(command) > 2000: raise Refused('name the command to run, for example: peerless test "python -m pytest -q"')
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700); home = Path(tempfile.mkdtemp(dir=STATE, prefix='worker-check-')).resolve(); copy = home / 'files'
    try:
        mixed = []
        if folder: shutil.copytree(folder, copy, symlinks=True); scope, dropped = None, []
        else: scope, dropped = staged.export(root, c, copy, commit, side)
        for rel in extra:
            src = root / rel
            if Path(rel).is_absolute() or '..' in Path(rel).parts or src.is_symlink() or not src.exists(): raise Refused('--with needs a file or folder inside this project')
            (copy / rel).parent.mkdir(parents=True, exist_ok=True)
            if subprocess.run(['/bin/cp', *(['-c'] if sys.platform == 'darwin' else []), '-R', str(src), str(copy / rel)], capture_output=True).returncode: shutil.copytree(src, copy / rel, symlinks=True) if src.is_dir() else shutil.copy2(src, copy / rel)
            mixed.append(rel)
        (home / 'home').mkdir(); (home / 'tmp').mkdir()
        env = dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), HOME=str(home / 'home'), TMPDIR=str(home / 'tmp'), LANG='en_US.UTF-8', PYTHONDONTWRITEBYTECODE='1', NO_COLOR='1', CI='1', PEERLESS_CHECK='1')
        args, isolation = wrapped(['/bin/sh', '-c', ': > "$TMPDIR/.started"; exec /bin/sh -c "$1"', 'sh', command], home, root, unsafe); begin = time.time()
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
        child.stdout.close(); code = child.returncode; text = out.decode(errors='replace').replace(str(copy), '.')
        if not (home / 'tmp' / '.started').exists(): why = why or 'the isolation could not start, so the command never ran'
        outcome = 'error' if why or code in (126, 127) else 'passed' if code == 0 else 'failed'
        return dict(outcome=outcome, exit=code, seconds=round(time.time() - begin, 2), why=why or ('command not found in the isolated copy' if code == 127 else ''), tail='\n'.join(scrub(clean(l, 400))[0] for l in text.splitlines()[-25:]),
                    identity=scope.identity if scope else identity, target=scope.side if scope else side, environment='mixed' if mixed else 'copy', mixed=mixed, isolation=isolation, dropped=dropped, files={} if not scope else {x['path']: [(scope.base.get(x.get('was', x['path'])) or [0, None])[1], (scope.now.get(x['path']) or [0, None])[1]] for x in scope.changes}, omitted=scope.omitted if scope else [])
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
    with store.db() as db:
        b = store.bind(db, root_of(root), caller); db.execute('INSERT OR REPLACE INTO commands VALUES(?,?,?,?,?)', (b['project'], name, command, '\0'.join(extra), int(required)))


def record(store, root, command, caller='claude', name='', side='staged', commit='', extra=(), required=True, covers=(), timeout=300, unsafe=False, label=''):
    """Run and add the result to the current task."""
    log = Journal(store, root, caller); run_id = log.current(label=label); k = key(command, extra); name = name or called(saved(store, root, caller), command, extra)
    log.append(run_id, 'check.started', dict(check=k, name=name))
    r = run(root, store.settings(root_of(root)), command, side, commit, extra, timeout, unsafe)
    log.append(run_id, 'scope.seen', dict(identity=r['identity'], scope=r['target'], files=r['files'], omitted=r['omitted']), id=f"seen-{r['target']}-{r['identity']}")
    log.append(run_id, 'check.finished', dict(check=k, name=name, outcome=r['outcome'], exit=r['exit'], seconds=r['seconds'], identity=r['identity'], target=r['target'], environment='mixed' if unsafe else r['environment'], mixed=r['mixed'], isolation=r['isolation'], required=required, covers=list(covers)))
    return r | dict(check=k, name=name, task=run_id)
