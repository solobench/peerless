"""What is staged in the opened folder, read from Git's index and never from the working files.

The same code can observe the working files or one commit, so that results for different bytes never mix.

Reviews of scope "staged" run on a private miniature repository: HEAD is the folder's committed content and the
files are the staged bytes. Every evidence reader can then work as usual and cannot see the working copy by mistake.
Git reads the index as a trusted local operation. Only paths inside the opened folder are ever requested, so nothing
here can tell whether a neighbouring folder has staged changes. The user's index, files and refs are never written.
"""
import contextlib, os, shutil, stat, tempfile, time
from pathlib import Path
from .evidence import STATE, Refused, boundary, digest, eligible, git, git_bytes, hook_index, pack, repository, root_of

FILES, TOTAL, ONE = 2000, 12_000_000, 4_000_000          # a review view. Local checks use larger limits.
KINDS = {'000000': 'unreadable file', '100644': 'file', '100755': 'file', '120000': 'symbolic link', '160000': 'submodule'}
AUTHOR = {f'GIT_{who}_{k}': v for who in ('AUTHOR', 'COMMITTER') for k, v in (('NAME', 'Peerless'), ('EMAIL', 'view@peerless.invalid'), ('DATE', '2000-01-01T00:00:00Z'))}


def rows(data):
    for row in data.rstrip('\0').split('\0') if data else ():
        meta, path = row.split('\t', 1); yield meta.split(), path


def index(root):
    """path -> (mode, blob). Paths with an unresolved merge are listed apart."""
    out, conflicts = {}, set()
    for (mode, oid, stage), path in rows(git(root, 'ls-files', '-z', '--stage', '--', '.')):
        if stage == '0': out[path] = (mode, oid)
        else: conflicts.add(path)
    return out, conflicts


def tree(root, rev='HEAD'):
    if not git(root, 'rev-parse', '--verify', '-q', rev + '^{commit}', ok=(0, 1, 128)).strip(): return {}
    return {path: (meta[0], meta[2]) for meta, path in rows(git(root, 'ls-tree', '-rz', rev, '--', '.'))}


def moment(root):
    """The last commit and the index as they are right now. Cheap to compare before and after reading."""
    at, _, head = git(root, 'rev-parse', '--git-path', 'index', 'HEAD', ok=(0, 128)).partition('\n')
    try: s = os.stat(Path(root) / at); return head, s.st_ino, s.st_size, s.st_mtime_ns
    except OSError: return head, None, None, None


def sizes(root, oids):
    oids = sorted(set(oids))
    if not oids: return {}
    out = {}
    for line in git(root, 'cat-file', '--batch-check=%(objectname) %(objecttype) %(objectsize)', stdin='\n'.join(oids).encode() + b'\n').splitlines():
        x = line.split()
        if len(x) == 3 and x[1] == 'blob': out[x[0]] = int(x[2])
    return out                                           # a missing object (partial clone) is simply absent


def blobs(root, oids, limit=TOTAL):
    """Exact blob bytes, without line-ending conversion, filters or text decoding."""
    oids = sorted(set(oids)); out = {}
    if not oids: return out
    raw = git_bytes(root, 'cat-file', '--batch', stdin='\n'.join(oids).encode() + b'\n', limit=limit * 2 + 200 * len(oids), timeout=60); at = 0
    while at < len(raw):
        end = raw.index(b'\n', at); head = raw[at:end].split(); at = end + 1
        if len(head) == 3: n = int(head[2]); out[head[0].decode()] = raw[at:at + n]; at += n + 1
    return out


class Scope:
    """One observation of the staged, working or committed content of the opened folder."""
    def __init__(self, root, c, commit='', side='staged'):
        self.root = root_of(root); self.c = c; self.at = time.time(); self.commit = commit; self.side = 'commit' if commit else side; self.own = {}
        if not repository(self.root): raise Refused('this folder is not in a Git repository, so nothing can be staged')
        if os.environ.get('GIT_INDEX_FILE') and not commit and not hook_index(self.root): raise Refused('Git was told to use the index in GIT_INDEX_FILE, and that one does not belong to this repository')
        parent = commit + '^' if commit else 'HEAD'
        for _ in range(4):
            seen = moment(self.root); self._look(commit, parent)
            if commit or moment(self.root) == seen: return          # nothing moved between the first and the last question
        raise Refused('Git is changing this project right now. Try again in a moment')

    def _look(self, commit, parent):
        c, side = self.c, self.side if not commit else ''; self.own = {}
        before = tree(self.root, parent)
        if commit: after, conflicts = tree(self.root, commit), set()
        else: after, conflicts = index(self.root)
        if side == 'working' and not commit: after, conflicts = self._working(after, conflicts)
        self.omitted = []; self.base = {}; self.now = {}; self.other = {}; self.hidden = []; self.private = {}; self.links = {}; self.absent = []; edges = {}; sealed = []; left = []
        def allowed(path):
            for p in reversed(Path(path).parents):
                if str(p) == '.': continue
                if p not in edges: edges[p] = 'link' if (self.root / p).is_symlink() else os.path.lexists(self.root / p / '.git') or boundary(self.root, self.root / p, c)
                if edges[p] == 'link': return True                            # what is on disk there belongs to another place. Git's own content is unaffected
                if edges[p]: return False
            return True
        withheld = 0
        for path in sorted(set(before) | set(after) | conflicts):
            old, new = before.get(path), after.get(path); changed = old != new or path in conflicts
            text = eligible(path, c)                                          # the full rule first: it is true for nearly every file
            inside = allowed(path)
            if path in conflicts: self.absent.append(path)
            elif new and inside and new[0] == '120000': self.links[path] = new
            elif new and (not inside or KINDS.get(new[0]) != 'file'): self.absent.append(path); left.append([path, new])
            elif new and not text and not eligible(path, c, True): self.private[path] = new          # withheld from reviewers, but part of what is tested here
            if not inside or not text and not eligible(path, c, True): withheld += changed; self.hidden += [path] if changed else []; sealed += [[path, old, new]] if changed else []; continue
            kinds = {KINDS.get(x[0], 'unknown object') for x in (old, new) if x}
            if kinds - {'file'}:
                if changed: self.omitted.append(dict(path=path, reason='/'.join(sorted(kinds - {'file'})) + ', content not followed')); sealed.append([path, old, new])
                continue
            if not text:
                self.other[path] = new                                        # still part of the version and of local checks
                if changed: self.omitted.append(dict(path=path, reason='file type is not reviewed as text'))
                continue
            if path in conflicts: self.omitted.append(dict(path=path, reason='unresolved merge conflict')); continue
            if old: self.base[path] = old
            if new: self.now[path] = new
        if withheld: self.omitted.append(dict(count=withheld, reason='changed, withheld by name or by your exclusions. To see which: peerless allow'))
        self._added_without_content()
        self.sealed = digest(pack(sealed)) if sealed else ''                      # never read, but another link target or private file is another version
        self.beside = digest(pack([sorted(self.private.items()), sorted(self.links.items()), left])) if self.private or self.links or left else ''          # unchanged ones too: tests run with them
        self.changes = self._changes()
        self.identity = digest(pack(['scope-3', self.side, self.commit, sorted(self.now.items()), sorted(self.base.items()), self.omitted, sorted((p, v) for p, v in self.other.items() if v), c.get('exclude'), c.get('boundaries'), c.get('allow', []), self.sealed, self.beside]))

    def _added_without_content(self):
        """`git add -N` records a path but stages no content. It would not be committed."""
        empty = [p for p, v in [*self.now.items(), *self.other.items(), *self.private.items()] if v and p not in self.base and v[1].startswith(('e69de29bb2d1d6434b8b29ae775ad8c2e48c5391', '473a0f4c3be8a93681a267e3b1e9a7dcda1185436fe141f7749120a303721813'))]
        if not empty or self.side != 'staged': return
        head = git(self.root, 'rev-parse', '--verify', '-q', 'HEAD^{commit}', ok=(0, 1, 128)).strip() or git(self.root, 'hash-object', '-t', 'tree', '--stdin', stdin=b'').strip()
        real = set(git(self.root, 'diff-index', '--cached', '--ita-invisible-in-index', '--name-only', '--relative', '--no-renames', '-z', head, '--', '.').split('\0'))
        for p in empty:
            if p in real: continue
            for m in (self.now, self.other, self.private): m.pop(p, None)
            if eligible(p, self.c, True): self.omitted.append(dict(path=p, reason='added with --intent-to-add, no content staged'))

    def _working(self, after, conflicts):
        """Replace index entries by the bytes on disk, for tracked files that differ and for new files."""
        listed = lambda *a: set(git(self.root, *a).split('\0')) - {''}
        extra = listed('ls-files', '-z', '--others', '--exclude-standard', '--', '.'); out = dict(after)
        for path in sorted(listed('diff-files', '-z', '--name-only', '--relative', '--', '.') | extra | conflicts):
            if not eligible(path, self.c) and not eligible(path, self.c, True):          # private by name: not read, only noticed
                try: s = os.lstat(self.root / path); out[path] = ('100755' if s.st_mode & 0o100 else '100644', f'withheld-{s.st_size}-{s.st_mtime_ns}')
                except OSError: out.pop(path, None)
                continue
            try: raw = plain(self.root, path)
            except FileNotFoundError: out.pop(path, None); continue
            except (OSError, Refused):
                try: raw = os.fsencode(os.readlink(self.root / path))          # where a link leads is what Git would store
                except OSError: out[path] = ('000000', 'unreadable'); continue
                oid = blob_id(raw, next((o for _, o in after.values()), '')); self.own[oid] = raw; out[path] = ('120000', oid); continue
            oid = blob_id(raw, next((o for _, o in after.values()), '')); self.own[oid] = raw
            out[path] = ('100755' if os.access(self.root / path, os.X_OK) else '100644', oid)
        return out, set()

    def sizes(self, oids): return sizes(self.root, [o for o in oids if o not in self.own]) | {o: len(self.own[o]) for o in oids if o in self.own}
    def blobs(self, oids, limit=TOTAL): return blobs(self.root, [o for o in oids if o not in self.own], limit) | {o: self.own[o] for o in oids if o in self.own}

    def _changes(self):
        out = []
        for path in sorted(set(self.base) | set(self.now)):
            old, new = self.base.get(path), self.now.get(path)
            if old == new: continue
            kind = 'added' if not old else 'deleted' if not new else 'mode' if old[1] == new[1] else 'modified'
            out.append(dict(path=path, change=kind))
        gone = {}
        for x in out:
            if x['change'] == 'deleted': gone.setdefault(self.base[x['path']][1], []).append(x)
        for x in out:
            same = gone.get(self.now[x['path']][1]) if x['change'] == 'added' else None
            if same: y = same.pop(0); x.update(change='renamed', was=y['path']); y['change'] = 'moved away'
        return [x for x in out if x['change'] != 'moved away']

    def content(self):
        """The same for a staged version and for the commit made from it. Says nothing about where it was seen."""
        pick = lambda m: sorted((p, list(v)) for p, v in m.items())
        touched = {x['path'] for x in self.changes} | {x['was'] for x in self.changes if 'was' in x}
        extra = [self.sealed] if self.sealed else []; beside = [self.beside] if getattr(self, 'beside', '') else []
        return dict(full=digest(pack([pick(self.base), pick(self.now), sorted((p, list(v)) for p, v in self.other.items() if v)] + extra + beside)), patch=digest(pack([[p, self.base.get(p), self.now.get(p)] for p in sorted(touched)] + extra)))

    def summary(self):
        return dict(scope=self.side, identity=self.identity, observed=self.at, changes=self.changes, omitted=self.omitted)

    def divergent(self):
        """Staged paths whose working file now has other bytes. Reads only paths that are in this scope."""
        out = []
        for x in self.changes:
            mode, oid = self.now.get(x['path'], ('', ''))
            try: raw = plain(self.root, x['path'])
            except FileNotFoundError: raw = None
            except (OSError, Refused): out.append(dict(path=x['path'], working='not readable')); continue
            if (raw is None) != (not oid) or raw is not None and blob_id(raw, oid) != oid: out.append(dict(path=x['path'], working='deleted' if raw is None else 'different'))
        return out

    def select(self, everything=False):
        """Which unchanged files go into a review view: all of them when small, else those near or named by the change."""
        changed = {x['path'] for x in self.changes} | {x['was'] for x in self.changes if 'was' in x}
        size = self.sizes([o for m in (self.base, self.now) for _, o in m.values()])
        keep, total, dropped = set(), 0, []
        def weight(p): return sum(size.get(m[p][1], 0) for m in (self.base, self.now) if p in m)
        def add(p):
            nonlocal total
            if any(p in m and m[p][1] not in size for m in (self.base, self.now)): dropped.append(dict(path=p, reason='content not available in this clone')); return
            if max(size[m[p][1]] for m in (self.base, self.now) if p in m) > (200_000_000 if everything else ONE): dropped.append(dict(path=p, reason='too large for a review')); return
            if not everything and total + weight(p) > 2 * TOTAL: dropped.append(dict(path=p, reason='too much changed content for one review')); return
            keep.add(p); total += weight(p)
        for p in sorted(changed & (set(self.base) | set(self.now))): add(p)
        rest = [p for p in self.now if p not in changed]; files, limit = (40_000, 600_000_000) if everything else (FILES, TOTAL)
        if len(rest) + len(keep) > files or total + sum(weight(p) for p in rest) > limit:
            near = {str(Path(p).parent) for p in changed}; words = {Path(p).stem.lower() for p in changed}
            rest.sort(key=lambda p: (str(Path(p).parent) not in near, not any(w in p.lower() for w in words if len(w) > 2), p.count('/'), p))
            if everything: raise Refused('this folder is too large to copy for a check')
        unseen = 0
        for p in rest:
            if len(keep) >= files or total + weight(p) > limit: unseen += 1; continue
            add(p)
        dropped = [d for d in dropped if d['path'] in changed]
        return keep, dropped, unseen


class Pair(Scope):
    """A private base folder and its changed version, read exactly like staged content."""
    def __init__(self, base, work, c, name):
        self.root = Path(work); self.c = {k: v for k, v in c.items() if k not in ('boundaries', 'registered')}; self.at = time.time(); self.commit = ''; self.side = name
        self.own = {}; self.omitted = []; self.hidden = []; self.other = {}; self.base, self.now = {}, {}; self.raw = []; self.sealed = ''
        private = set()
        for folder, out in ((Path(base), self.base), (Path(work), self.now)):
            every = {}
            for at, dirs, files in os.walk(folder, followlinks=False):
                dirs.sort()
                for f in sorted(files):
                    path = str((Path(at) / f).relative_to(folder)); full = Path(at) / f
                    if not eligible(path, self.c, True): private.add(path); continue          # neither read nor named. It is never written to the project either
                    if full.is_symlink() or not full.is_file(): self.omitted.append(dict(path=path, reason='symbolic link, content not followed')); continue
                    raw = full.read_bytes(); oid = blob_id(raw); self.own[oid] = raw; every[path] = ('100755' if os.access(full, os.X_OK) else '100644', oid)
                    if eligible(path, self.c): out[path] = every[path]
            self.raw.append(every)
        old, new = self.raw
        for path in sorted(set(old) | set(new)):
            if path not in self.base and path not in self.now:
                if new.get(path): self.other[path] = new[path]
                if old.get(path) != new.get(path): self.omitted.append(dict(path=path, reason='file type or name is not reviewed as text'))
        self.hidden = sorted(private)
        if private: self.omitted.append(dict(count=len(private), reason='withheld by name'))
        self.changes = self._changes()
        self.identity = digest(pack(['pair-1', sorted(new.items()), sorted(old.items())]))
    def divergent(self): return []


def plain(root, path):
    """Working bytes of one file without following any link."""
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        parts = Path(path).parts
        for x in parts[:-1]: child = os.open(x, os.O_NOFOLLOW | os.O_DIRECTORY, dir_fd=fd); os.close(fd); fd = child
        with os.fdopen(os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), 'rb') as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode): raise Refused('not a regular file')
            return f.read(200_000_001)
    finally: os.close(fd)


def blob_id(raw, like=''):
    import hashlib
    return hashlib.new('sha1' if len(like) in (0, 40) else 'sha256', b'blob %d\0' % len(raw) + raw).hexdigest()


def write(folder, files, data, mode=0o400):
    for path, (m, oid) in files.items():
        f = folder / path; f.parent.mkdir(parents=True, exist_ok=True)
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), 'wb') as out: out.write(data[oid])
        f.chmod(mode | (0o100 if m == '100755' else 0))


def changed_lines(scope, data):
    """Line ranges of the new version that the change touches. A reviewer must receive all of them. The scope also keeps how
    many lines were removed, which changes nobody can read, and which lines contain our own marker for hidden text."""
    import difflib
    out, binary = {}, []; scope.removed, scope.unread, scope.marked, scope.marked_removed, scope.notes = {}, {}, {}, {}, {}
    def text(oid):
        raw = data[oid]
        if b'\0' in raw: return None, 'binary content'
        try: return raw.decode(), ''
        except UnicodeDecodeError: return None, 'not UTF-8 text'
    for x in scope.changes:
        path = x['path']
        was, now = (m.get(p, ('', ''))[1] for m, p in ((scope.base, x.get('was', path)), (scope.now, path)))
        if any(o and o not in data for o in (was, now)): scope.unread[path] = 'too large or not available'; continue
        (a, bad), (b, worse) = (text(o) if o else ('', '') for o in (was, now))
        if bad or worse: scope.unread[path] = bad or worse; binary.append(path); continue
        full, a, b = (a.splitlines(True), b.splitlines(True)), a.splitlines(), b.splitlines(); ends = 0; note = []
        spans = []; gone = own = 0; mark = lambda l: '[redacted]' in l or '[withheld]' in l
        for tag, n, o, i, j in difflib.SequenceMatcher(None, a, b, autojunk=len(a) * len(b) > 4_000_000).get_opcodes():
            if tag == 'equal': ends += sum(p != q for p, q in zip(full[0][n:o], full[1][i:j]))
            if tag != 'equal' and b: lo, hi = (i + 1, j) if j > i else (max(1, i), min(len(b), i + 1)); spans.append([lo, hi])
            if tag in ('replace', 'delete'): gone += o - n; own += sum(map(mark, a[n:o]))
        modes = [m[p][0] if p in m else '' for m, p in ((scope.base, x.get('was', path)), (scope.now, path))]
        if 'was' in x: note.append('renamed from ' + x['was'])
        if modes[1] == '100755' != modes[0]: note.append('is now executable')
        elif modes == ['100755', '100644']: note.append('is no longer executable')
        if now and ends: note.append(f'{ends} otherwise unchanged lines have another line ending, or the last newline came or went')
        crlf = [sum(l.endswith('\r\n') for l in side) for side in full]
        if now and crlf[1] and not crlf[0]: note.append(f'{crlf[1]} lines now end in CRLF, which numbered lines do not show')
        if note: scope.notes[path] = '; '.join(note)
        scope.removed[path] = gone; scope.marked[path] = {n: l for n, l in enumerate(b, 1) if mark(l)}; scope.marked_removed[path] = own
        if now: out[path] = spans
    return out, binary


def removals(scope, paths):
    """What the change removes from these files. Whole files are sent as numbered lines, and those cannot show what is gone."""
    from .evidence import diff_parts, removed_lines, scrub
    parts, count = [], {}
    for x in scope.changes:
        if x['path'] not in paths or not getattr(scope, 'removed', {}).get(x['path']): continue
        ids = scope.base[x.get('was', x['path'])][1], scope.now[x['path']][1]; data = scope.blobs(ids)
        pieces = diff_parts('staged', *(scrub(data[i].decode())[0] for i in ids)); count[x['path']] = sum(len(removed_lines(p)) for p in pieces)
        parts += [dict(path=x['path'], first=1, lines=[], changes=p) for p in pieces]
    return parts, count


def unseen(scope):
    """Changes that numbered lines cannot show: permissions and line endings. Sent next to them, so many that a request stays small."""
    return [dict(path=p, change=n) for p, n in sorted(getattr(scope, 'notes', {}).items())[:60]]


class View:
    """A private copy of the staged content that the evidence code can read like a project."""
    def __init__(self, root, c, commit='', side='staged', scope=None):
        self.scope = scope or Scope(root, c, commit, side); keep, self.dropped, self.unseen = self.scope.select()
        STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.folder = Path(tempfile.mkdtemp(dir=STATE, prefix='worker-view-')).resolve()
        try: self._build(keep)
        except BaseException: self.close(); raise
        # Paths are already filtered. Inside the view there are no other projects to hide.
        self.settings = {**c, 'registered': [], 'boundaries': []}
    def _build(self, keep):
        base = {p: v for p, v in self.scope.base.items() if p in keep}; now = {p: v for p, v in self.scope.now.items() if p in keep}; d = self.folder
        data = self.scope.blobs([o for m in (base, now) for _, o in m.values()]); self.lines, binary = changed_lines(self.scope, data)
        self.scope.unread.update({d['path']: d['reason'] for d in self.dropped}); self.dropped += [dict(path=p, reason=self.scope.unread[p]) for p in binary]
        git(d, 'init', '-q', '--initial-branch=staged', '--object-format=' + ('sha256' if any(len(o) == 64 for o in data) else 'sha1'))
        self._store(d, data)
        def load(files):
            git(d, 'read-tree', '--empty'); git(d, 'update-index', '-z', '--index-info', stdin=b''.join(f'{m} {o}\t{p}\0'.encode() for p, (m, o) in files.items()))
        load(base); root = git(d, 'write-tree').strip()
        commit = git_bytes(d, 'commit-tree', root, stdin=b'staged base\n', extra=AUTHOR).decode().strip(); git(d, 'update-ref', 'HEAD', commit)
        load(now)
        for p, v in now.items():
            try: write(d, {p: v}, data)
            except (FileExistsError, NotADirectoryError, IsADirectoryError): self.scope.unread[p] = 'its name and that of another file are the same on this disk'; self.dropped.append(dict(path=p, reason=self.scope.unread[p]))
    @staticmethod
    def _store(d, data):
        """Write many blobs in one Git process."""
        pile = d / '.git' / 'incoming'; pile.mkdir(); names = []
        for i, raw in enumerate(data.values()): (pile / str(i)).write_bytes(raw); names.append(f'.git/incoming/{i}')
        git_bytes(d, 'hash-object', '-w', '--no-filters', '--stdin-paths', stdin='\n'.join(names).encode() + b'\n', timeout=60); shutil.rmtree(pile)
    def describe(self):
        return self.scope.summary() | dict(lines=self.lines, omitted=self.scope.omitted + self.dropped, unchanged_files_not_searched=self.unseen)
    def close(self):
        shutil.rmtree(self.folder, ignore_errors=True)
    def __enter__(self): return self
    def __exit__(self, *a): self.close()


def nothing(side, omitted=()):
    """Why there is nothing to review. A staged picture is staged, only not reviewed as text."""
    if not omitted: return 'nothing is staged in this folder' if side == 'staged' else 'there are no changes in this folder'
    named = [f"{o.get('path') or str(o.get('count')) + ' files'} ({o['reason']})" for o in omitted[:3]]; rest = len(omitted) - 3
    return ('there are staged changes' if side == 'staged' else 'there are changes') + ', but none that a reviewer can read: ' + '; '.join(named) + (f'; and {rest} more' if rest > 0 else '')


@contextlib.contextmanager
def source(root, c, scope, subject=None):
    """The folder that evidence is read from: the project itself, or a view of what is staged or proposed."""
    if scope not in ('staged', 'candidate'): yield root, c; return
    with view(root, c, scope, subject) as v: yield v.folder, v.settings


def view(root, c, scope, subject=None):
    if scope == 'staged': return View(root, c)
    from .builds import pair
    return View(root, c, scope=pair(root, c, subject))


def mark(scope):
    """What a result was based on, small enough to keep with it."""
    return dict(identity=scope.identity, observed=scope.at, files={x['path']: [scope.base.get(x.get('was', x['path'])), scope.now.get(x['path'])] for x in scope.changes})


def difference(root, c, manifest, scope='staged', subject=None):
    """Staged paths that changed since a result. Empty means the result still describes what is staged."""
    old = (manifest or {}).get('staged')
    if not old: return ['no evidence']
    if scope == 'candidate':
        from .builds import pair
        now = mark(pair(root, c, subject))
    else: now = mark(Scope(root, c))
    if now['identity'] == old['identity']: return []
    a, b = old['files'], now['files']
    return sorted(p for p in set(a) | set(b) if [list(x) if x else None for x in a.get(p, ())] != [list(x) if x else None for x in b.get(p, ())]) or ['committed base or unchanged files']


def export(root, c, folder, commit='', side='staged', whole=False):
    """Copy all staged files of the opened folder for a local check. Returns the scope and what was left out.
    whole: also files whose names keep them from reviewers, such as auth.py. Only for a test here. What it prints goes to whoever started it."""
    s = Scope(root, c, commit, side); keep, dropped, _ = s.select(everything=True); s.absent = set(s.absent) | set(s.now) - keep
    files = {p: v for p, v in s.now.items() if p in keep} | {p: v for p, v in s.other.items() if v}; folder.mkdir(parents=True, exist_ok=True)
    if whole:
        for p, (mode, oid) in s.private.items():
            if oid.startswith('withheld-'):
                try: raw = plain(s.root, p); at = os.lstat(s.root / p)
                except (OSError, Refused): s.absent.add(p); continue
                if oid != f'withheld-{at.st_size}-{at.st_mtime_ns}': raise Refused(f'{p} was changed while it was copied. Try again')
                oid = blob_id(raw, ''); s.own[oid] = raw
            files[p] = (mode, oid)
    data = s.blobs([o for _, o in files.values()], 600_000_000)
    for p, v in files.items():
        try: write(folder, {p: v}, data, 0o600)
        except (KeyError, FileExistsError, NotADirectoryError, IsADirectoryError): s.absent.add(p)          # not in this clone, or two names that are one on this disk
    if whole:
        made = []; targets = s.blobs([o for _, o in s.links.values()])
        for p, (_, oid) in s.links.items():
            to = os.fsdecode(targets.get(oid, b'/'))
            if os.path.isabs(to) or not place(folder, p): s.absent.add(p); continue
            try: os.symlink(to, folder / p); made.append(p)
            except (OSError, ValueError): s.absent.add(p)
        top = os.path.realpath(folder); bad = True
        while bad:                                                            # judged by where the disk really leads, once all are there
            bad = [p for p in made if not (os.path.realpath(folder / p) + '/').startswith(top + '/')]
            for p in bad: os.unlink(folder / p); made.remove(p); s.absent.add(p)
    s.absent = sorted(s.absent); return s, dropped


def place(folder, rel):
    """Make the folders above this path, never through a link: that could end outside the copy. False when it cannot be placed."""
    at = folder
    for part in Path(rel).parts[:-1]:
        at = at / part
        if at.is_symlink() or at.exists() and not at.is_dir(): return False
        at.mkdir(exist_ok=True)
    return not os.path.lexists(folder / rel)
