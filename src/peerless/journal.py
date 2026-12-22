"""Append-only record of what happened to one task in one folder.

Events are facts ("this reviewer answered for this version"). Opinions about them live in decision.py and are always
recomputed, so a late, repeated or reordered event cannot leave a wrong status behind. Nothing here is sent anywhere.
No prompts, replies in full, reasoning, credentials or source lines are stored.
"""
import json, re, time, uuid
from .evidence import PROVIDERS, Refused, clean, config, digest, pack, preferences, root_of, scrub

SCHEMA = """CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, project TEXT, label TEXT, created REAL, updated REAL, owner TEXT, epoch INT, lease REAL, closed REAL);
CREATE TABLE IF NOT EXISTS events(run TEXT, seq INT, id TEXT, project TEXT, kind TEXT, at REAL, actor TEXT, data TEXT, PRIMARY KEY(run,seq), UNIQUE(run,id));
CREATE TABLE IF NOT EXISTS commands(project TEXT, name TEXT, command TEXT, extra TEXT, required INT, PRIMARY KEY(project,name));
CREATE TABLE IF NOT EXISTS allowed(project TEXT, path TEXT, PRIMARY KEY(project,path));
CREATE INDEX IF NOT EXISTS event_project ON events(project,run,seq)"""
KINDS = set('''run.opened run.labelled scope.seen review.requested review.answered review.failed review.finished review.cancelled call.started call.finished
 check.started check.finished check.set_aside finding.decided finding.linked waived revoked imported requirement.added note.queued note.collected note.handled
 plan.saved plan.reviewed plan.approved plan.withdrawn build.started build.produced build.checked build.inspected build.integrated build.rolled_back
 handoff.offered handoff.taken owner.released message challenge.previewed challenge.sent challenge.answered branch.created trace.declared stop.requested'''.split())
PRIVATE = {'note.queued', 'note.collected', 'note.handled'}          # never sent to a reviewer and never exported
LEASE = 120


def allowed(db, root):
    return [r[0] for r in db.execute('SELECT a.path FROM allowed a JOIN projects p ON p.id=a.project WHERE p.path=? ORDER BY a.path', (str(root),))]


def init(db):
    for s in SCHEMA.split(';'): db.execute(s)
    keep = 86400 * config()['retention_days'] if preferences()['keep_history'] else 1200; now = time.time()          # without history, only what a running command needs
    old = [r[0] for r in db.execute('SELECT id FROM runs WHERE updated<?', (now - keep,))]
    for r in old: db.execute('DELETE FROM events WHERE run=?', (r,)); db.execute('DELETE FROM runs WHERE id=?', (r,))


IDS = set('identity review packet content id target files check job plan build base artifact same_as covers closures preview digest baseline twins sha before_sha after_sha'.split())


def safe(x, key=''):
    """Scrubbed and bounded. Anything that looks private is replaced, not stored. Content digests are kept in ID fields."""
    if isinstance(x, str): return x if key in IDS and re.fullmatch(r'[0-9a-f]{12,64}', x) else clean(scrub(x)[0], 1200)
    if isinstance(x, (list, tuple)): return [safe(v, key) for v in x[:400]]
    if isinstance(x, dict): return {str(k)[:200]: safe(v, 'files' if key == 'files' else str(k)) for k, v in list(x.items())[:400]}
    return x


class Lost(Refused):
    """Someone else now coordinates this task."""


PERSON = ':person'          # someone typing in a terminal. A command names an assistant as sender, but nobody else is at work


def holder(owner): return 'someone in a terminal' if owner.endswith(PERSON) else owner.split(':')[0]



class Journal:
    """The runs of exactly one opened folder."""
    def __init__(self, store, root, caller='claude', project=''):
        self.store = store; self.root = root_of(root); self.caller = caller
        if project: self.project = project
        else:
            with store.db() as db: self.project = store.bind(db, self.root, caller)['project']

    # --- runs
    def current(self, create=True, label=''):
        """The task being worked on in this folder: the latest open one, or the one with this label."""
        label = clean(scrub(label)[0], 60) if label else ''          # stored like this, so looked up like this
        with self.store.db() as db:
            q = 'SELECT * FROM runs WHERE project=?' + (' AND (label=? OR id=?)' if label else ' AND closed IS NULL') + ' ORDER BY updated DESC LIMIT 1'
            r = db.execute(q, (self.project, label, label) if label else (self.project,)).fetchone()
            if r or not create: return r['id'] if r else ''
            run = uuid.uuid4().hex[:12]; now = time.time()
            db.execute('INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,NULL)', (run, self.project, label or 'task', now, now, '', 0, 0))
        self.append(run, 'run.opened', dict(label=label or 'task')); return run
    def row(self, run):
        with self.store.db() as db: r = db.execute('SELECT * FROM runs WHERE id=? AND project=?', (run, self.project)).fetchone()
        if not r: raise Refused('no such task in this folder')
        return dict(r)
    def runs(self):
        with self.store.db() as db: return [dict(r) for r in db.execute('SELECT r.*,(SELECT COUNT(*) FROM events e WHERE e.run=r.id) AS events FROM runs r WHERE project=? ORDER BY updated DESC LIMIT 100', (self.project,))]
    def label(self, run, text):
        self.row(run); text = clean(scrub(text)[0], 60)
        with self.store.db() as db: db.execute('UPDATE runs SET label=? WHERE id=?', (text, run))
        self.append(run, 'run.labelled', dict(label=text))
    def close(self, run, closed=True):
        self.row(run)
        with self.store.db() as db: db.execute('UPDATE runs SET closed=?,updated=? WHERE id=?', (time.time() if closed else None, time.time(), run))

    # --- events
    def append(self, run, kind, data, id='', epoch=None, db=None):
        """Add one event. The same id is stored once. A writer that lost the task cannot add to it."""
        if kind not in KINDS: raise Refused('unknown event ' + kind)
        row = pack(safe(data)); key = id or uuid.uuid4().hex
        if len(row) > 120_000: raise Refused('event too large')
        def write(db):
            r = db.execute('SELECT epoch FROM runs WHERE id=? AND project=?', (run, self.project)).fetchone()
            if not r: raise Refused('this task was deleted')
            if epoch is not None and r['epoch'] != epoch: raise Lost('another assistant took over this task')
            if db.execute('SELECT 1 FROM events WHERE run=? AND id=?', (run, key)).fetchone(): return 0
            seq = db.execute('SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE run=?', (run,)).fetchone()[0]; now = time.time()
            db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?)', (run, seq, key, self.project, kind, now, self.caller, row))
            db.execute('UPDATE runs SET updated=? WHERE id=?', (now, run)); return seq
        if db is not None: return write(db)
        with self.store.db() as own: return write(own)
    def events(self, run, after=0, private=False, limit=-1):
        """Everything that was recorded. Cutting a long task short would hide its newest answers from the decision."""
        with self.store.db() as db:
            got = db.execute('SELECT * FROM events WHERE run=? AND project=? AND seq>? ORDER BY seq LIMIT ?', (run, self.project, after, limit)).fetchall()
        out = []
        for r in got:
            if r['kind'] in PRIVATE and not private: continue
            try: data = json.loads(r['data'])
            except ValueError: out.append(dict(seq=r['seq'], id=r['id'], kind='unreadable', at=r['at'], actor=r['actor'], data={})); continue
            out.append(dict(seq=r['seq'], id=r['id'], kind=r['kind'], at=r['at'], actor=r['actor'], data=data))
        return out

    # --- one coordinator at a time
    def take(self, run, who, force=False):
        """Become the coordinator. Works when the task is free, expired or already yours. Returns a fencing number."""
        if not re.fullmatch(r'[a-z]+:[A-Za-z0-9-]{4,80}', who) or who.split(':')[0] not in PROVIDERS: raise Refused('unknown coordinator')
        with self.store.db() as db:
            r = db.execute('SELECT * FROM runs WHERE id=? AND project=?', (run, self.project)).fetchone(); now = time.time()
            if not r: raise Refused('no such task in this folder')
            mine = r['owner'] == who; same = r['owner'].split(':')[0] == who.split(':')[0] or r['owner'].endswith(PERSON) and who.endswith(PERSON)          # a restart or a second window of the same assistant, or the same person
            if r['owner'] and not same and r['lease'] > now and not force: raise Refused(f"{holder(r['owner'])} is coordinating this task for another {int(r['lease'] - now)} seconds. To take over now: peerless resume --force")
            epoch = r['epoch'] + (not mine)
            db.execute('UPDATE runs SET owner=?,epoch=?,lease=? WHERE id=?', (who, epoch, now + LEASE, run))
            if not same and (r['owner'] or not who.endswith(PERSON)): self.append(run, 'handoff.taken', dict(by='you' if who.endswith(PERSON) else who.split(':')[0], previous=holder(r['owner'] or ''), epoch=epoch, forced=bool(force and r['owner'] and r['lease'] > now)), db=db)
        return epoch
    def renew(self, run, who, epoch):
        with self.store.db() as db:
            if not db.execute('UPDATE runs SET lease=? WHERE id=? AND project=? AND owner=? AND epoch=?', (time.time() + LEASE, run, self.project, who, epoch)).rowcount: raise Lost('another assistant took over this task')
    def release(self, run, who, epoch):
        with self.store.db() as db:
            if db.execute("UPDATE runs SET owner='',lease=0 WHERE id=? AND owner=? AND epoch=?", (run, who, epoch)).rowcount: self.append(run, 'owner.released', dict(by=who.split(':')[0]), db=db)

    def forget(self, run='', dry=False):
        """Delete one task, or all tasks of this folder."""
        with self.store.db() as db:
            ids = [r[0] for r in db.execute('SELECT id FROM runs WHERE project=?' + (' AND id=?' if run else ''), (self.project, run) if run else (self.project,))]
            count = sum(db.execute('SELECT COUNT(*) FROM events WHERE run=?', (i,)).fetchone()[0] for i in ids)
            if not dry:
                for i in ids: db.execute('DELETE FROM events WHERE run=?', (i,)); db.execute('DELETE FROM runs WHERE id=?', (i,))
        return dict(tasks=len(ids), events=count, deleted=not dry)


def finding_id(path, anchor, issue):
    words = sorted(set(re.findall(r'[a-z]{4,}', issue.lower())))[:12]
    return 'F-' + digest(pack([path, anchor, words]))[:6]


def match_finding(new, known, renamed=None, fresh=()):
    """Find the same issue from an earlier round. Moved lines and renamed files are fine, guesses are marked. Of two findings in the
    same answers (fresh), the same line is not enough: two different bugs can sit on one line, and neither may hide the other.
    They are about the same version, so similar words far apart are two places, and only marked as possibly the same."""
    words = lambda x: set(re.findall(r'[a-z]{4,}', x.lower())); mine = words(new['issue']); best = []; far = []
    for k in known:
        path = (renamed or {}).get(k['path'], k['path'])
        if path != new['path']: continue
        theirs = words(k['issue']); overlap = len(mine & theirs) / max(1, min(len(mine), len(theirs)))
        same = bool(k.get('anchor')) and k['anchor'] == new.get('anchor')
        score = overlap + (0.6 if same else 0) + (0.2 if abs(k['line'] - new['line']) <= 3 else 0)
        if any(k is x for x in fresh) and abs(k['line'] - new['line']) > 12: far += [k['id']] if overlap >= 0.6 else []; continue
        if score >= 0.6 and (overlap >= 0.25 or same and k['line'] == new['line'] and not any(k is x for x in fresh)): best.append((score, k['id']))
    best.sort(reverse=True)
    if not best: return '', far
    close = [i for s, i in best[1:] if best[0][0] - s < 0.15]
    return best[0][1], close
