"""The live view: a page on this computer only, for one opened folder.

Watching and replaying never call a model. Only a confirmed challenge does. The address contains a one-time key that is
swapped for a cookie, so other programs and web pages cannot read the task. Nothing is loaded from the internet.
"""
import difflib, hmac, json, os, re, secrets, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from . import room, staged
from .desk import Desk
from .evidence import Refused, digest, pack, root_of, scrub
from .journal import Journal

WEB = Path(__file__).parent / 'web'
TYPES = {'index.html': 'text/html; charset=utf-8', 'inter.woff2': 'font/woff2', 'notices.txt': 'text/plain; charset=utf-8'} | {n: 'text/css; charset=utf-8' for n in ('look.css', 'extra.css')} | {n: 'text/javascript; charset=utf-8' for n in ('main.js', 'ui.js', 'live.js', 'demo.js', 'icons.js')} | {n: 'image/svg+xml' for n in ('icon.svg', 'claude.svg', 'codex.svg', 'gemini.svg')}
POLICY = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; font-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def diff(store, root, path, side='staged'):
    """Aligned lines for one changed file of the version on show, without lines that look like secrets."""
    s = staged.Scope(root, store.settings(root), side=side); x = next((x for x in s.changes if x['path'] == path), None)
    if not x: raise Refused('this file is not part of the shown version')
    data = s.blobs([m[p][1] for m, p in ((s.base, x.get('was', path)), (s.now, path)) if p in m])
    try: a, b = (data[m[p][1]].decode().splitlines() if p in m else [] for m, p in ((s.base, x.get('was', path)), (s.now, path)))
    except UnicodeDecodeError: raise Refused('not a text file') from None
    clean = lambda l: scrub(l)[0][:400]; rows = []
    for tag, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == 'equal':
            same = [[i + n + 1, clean(a[i + n]), k + n + 1, clean(b[k + n]), ''] for n in range(j - i)]; rows += same if len(same) <= 6 else same[:3] + [[None, f'{len(same) - 6} unchanged lines', None, '', 'gap']] + same[-3:]
        else: rows += [[i + n + 1 if i + n < j else None, clean(a[i + n]) if i + n < j else '', k + n + 1 if k + n < l else None, clean(b[k + n]) if k + n < l else '', 'change'] for n in range(max(j - i, l - k))]
    return dict(path=path, change=x['change'], was=x.get('was'), rows=rows[:3000], cut=len(rows) > 3000)


class Viewer:
    def __init__(self, store, root, caller='claude', port=0, side='staged', example=False):
        self.store, self.root, self.caller, self.side, self.example = store, root_of(root), caller, side, example
        self.key, self.session, self.used, self.lock, self.begin = secrets.token_urlsafe(24), secrets.token_urlsafe(32), False, threading.Lock(), time.time(); self.log = Journal(store, self.root, caller); self.token = secrets.token_urlsafe(32); self.desk = Desk(store, self.root, caller, side, self.log); me = self
        class Handler(BaseHTTPRequestHandler):
            server_version, sys_version, protocol_version = 'Peerless', '', 'HTTP/1.1'
            def log_message(self, *a): pass
            def do_GET(self): me.get(self)
            def do_POST(self): me.post(self)
        ports = [port] if port else [0]; self.server = None
        for p in ports: self.server = ThreadingHTTPServer(('127.0.0.1', p), Handler)
        self.server.daemon_threads = True; self.port = self.server.server_address[1]; self.hosts = {f'127.0.0.1:{self.port}', f'localhost:{self.port}'}

    @property
    def url(self): return f'http://127.0.0.1:{self.port}/open?key={self.key}'

    # --- requests
    def send(self, h, code, body=b'', kind='application/json', extra=()):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode(); h.send_response(code)
        for k, v in (('Content-Type', kind), ('Content-Length', str(len(data))), ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'no-referrer'), ('Content-Security-Policy', POLICY), ('Cross-Origin-Resource-Policy', 'same-origin'), ('X-Frame-Options', 'DENY'), *extra): h.send_header(k, v)
        h.end_headers()
        if h.command != 'HEAD': h.wfile.write(data)

    def known(self, h):
        """Right host name, right cookie. Stops other web pages and other local programs."""
        if h.headers.get('Host', '') not in self.hosts: self.send(h, 403, dict(error='wrong host')); return False
        cookie = re.search(rf'(?:^|;\s*)peerless{self.port}=([\w-]+)', h.headers.get('Cookie', ''))          # browsers share cookies between ports, so each page has its own name
        if not cookie or not hmac.compare_digest(cookie[1], self.session): self.send(h, 401, b'Open the address that Peerless printed in your terminal.', 'text/plain; charset=utf-8'); return False
        return True

    def trusted(self, h):
        """Data and actions also need the secret that only this page has. Another local server may see the cookie, but never this."""
        if hmac.compare_digest(h.headers.get('X-Peerless', '').encode(), self.token.encode()): return True
        self.send(h, 401, dict(error='This tab was not opened with the address that Peerless printed.')); return False

    def get(self, h):
        url = urlsplit(h.path); q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == '/open':
                with self.lock:
                    good = h.headers.get('Host', '') in self.hosts and not self.used and hmac.compare_digest(q.get('key', ''), self.key); self.used = self.used or good
                if not good: return self.send(h, 403, b'This address was already used or is wrong. Start peerless live again.', 'text/plain; charset=utf-8')
                return self.send(h, 303, b'', 'text/plain', (('Location', '/#k=' + self.token), ('Set-Cookie', f'peerless{self.port}={self.session}; HttpOnly; SameSite=Strict; Path=/')))          # what follows # never travels with a request
            if not self.known(h): return
            if url.path in ('/', '/example') or url.path[1:] in TYPES: n = url.path[1:] if url.path[1:] in TYPES else 'index.html'; return self.send(h, 200, (WEB / n).read_bytes(), TYPES[n])
            if url.path.startswith('/api/') and not self.trusted(h): return
            if url.path == '/api/state': return self.send(h, 200, self.state(q))
            if url.path.startswith('/api/desk/'): return self.send(h, 200, self.desk.read(url.path.removeprefix('/api/desk/'), q))
            self.send(h, 404, dict(error='not found'))
        except Refused as e: self.send(h, 409, dict(error=str(e)))
        except (BrokenPipeError, ConnectionResetError): pass
        except Exception as e: self.send(h, 500, dict(error='Peerless could not read this task: ' + type(e).__name__))

    def state(self, q):
        """Waits until something new happened, at most 20 seconds, so the page does not have to ask all the time."""
        after = int(q.get('after', 0) or 0); run = q.get('run', ''); until = time.time() + min(20, float(q.get('wait', 0) or 0)); known = q.get('seen', '')
        while True:
            r = self.log.current(create=False, label=run); n = 0
            if r:
                with self.store.db() as db: n = db.execute('SELECT COALESCE(MAX(seq),0) FROM events WHERE run=?', (r,)).fetchone()[0]
            with self.store.db() as db: others = digest(pack([list(x) for x in db.execute('SELECT id,label,closed FROM runs WHERE project=? ORDER BY id', (self.log.project,))]))[:12]          # a task made in another window belongs in the list at once
            stamp = f'{r}:{n}:{others}:{self.version()}:' + ','.join(f"{k}{v['state']}" for k, v in list(self.desk.jobs.items())[-8:])
            if stamp != known or time.time() >= until: break
            time.sleep(0.4)
        return room.state(self.store, self.root, self.caller, run, after, self.side, self.log, max(0, min(100_000, int(q.get('limit', 0) or 0)))) | dict(stamp=stamp, now=time.time(), side=self.side, example=self.example, **self.desk.extras(r))

    def version(self):
        """Cheap sign that the index, HEAD or the plan moved. The exact comparison happens when it changes."""
        out = []
        try: s = (self.root / 'PLAN.md').lstat(); out.append(f'{s.st_mtime_ns}.{s.st_size}')
        except OSError: out.append('-')
        for p in (self.root, *self.root.parents):
            g = p / '.git'
            if g.exists():
                d = g if g.is_dir() else Path(g.read_text().partition('gitdir:')[2].strip()) if g.is_file() else g
                for f in ('index', 'HEAD'):
                    try: s = (d / f).stat(); out.append(f'{s.st_mtime_ns}.{s.st_size}')
                    except OSError: out.append('-')
                break
        return '/'.join(out)

    def post(self, h):
        try:
            n = int(h.headers.get('Content-Length', 0) or 0)
            if n > 40_000: return self.send(h, 413, dict(error='too large'), extra=(('Connection', 'close'),))
            raw = h.rfile.read(n)
            if not self.known(h): return
            if h.headers.get('Origin', '') not in {f'http://{x}' for x in self.hosts}: return self.send(h, 403, dict(error='request from another page refused'))
            if not self.trusted(h): return
            d = json.loads(raw or b'{}')
            if not isinstance(d, dict) or not isinstance(d.get('args') or {}, dict): raise ValueError
            act = urlsplit(h.path).path.removeprefix('/api/'); s, r, c, run = self.store, self.root, self.caller, str(d.get('run', '') or '')
            if run and not self.log.current(create=False, label=run): raise Refused('this task no longer exists')
            if act == 'note': out = dict(id=room.note(s, r, str(d.get('text', '')), c, run))
            elif act == 'note/handled': out = room.handled(s, r, str(d.get('id', '')), c, run) or {}
            elif act == 'stop': out = room.stop(s, r, c, bool(d.get('after_round')), run)
            elif act == 'label':
                if not run: raise Refused('there is no open task')
                self.log.label(run, str(d.get('text', ''))); out = {}
            elif act == 'ask': out = self.desk.ask(str(d.get('what', '')), dict(d.get('args') or {}), run)
            elif act == 'do': out = self.desk.do(str(d.get('key', '')))
            else: return self.send(h, 404, dict(error='not found'))
            self.send(h, 200, out)
        except Refused as e: self.send(h, 409, dict(error=str(e)))
        except (ValueError, KeyError, TypeError, AttributeError): self.send(h, 400, dict(error='request not understood'))
        except (BrokenPipeError, ConnectionResetError): pass

    def serve(self, show=True):
        print(f'Live view for {self.root.name}: {self.url}\nOnly this computer can open it, once. Stop with Ctrl+C.', flush=True)
        if show and not os.environ.get('PEERLESS_NO_BROWSER'): threading.Thread(target=webbrowser.open, args=(self.url,), daemon=True).start()
        try: self.server.serve_forever(poll_interval=0.3)
        except KeyboardInterrupt: pass
        finally: self.server.server_close()


def terminal(store, root, caller='claude', run='', side='staged', replay=False, speed=1.0, seconds=0, out=sys.stdout):
    """The same timeline as plain text, live or replayed."""
    from . import show
    from .decision import name
    last, end = 0, time.time() + seconds if seconds else None; w = show.width(); on = show.color(out)
    def line(i):
        who = {'you': 'you', 'check': 'check', 'host': 'you'}.get(i['who'], name(i['who'])); mark = dict(good='+', bad='!', warn='~', running='>', private='#').get(i['tone'], ' ')
        print(show.paint(f"{time.strftime('%H:%M:%S', time.localtime(i['at']))} {mark} {who:7} {i['title']}", {'good': '32', 'bad': '31', 'warn': '33', 'private': '35'}.get(i['tone'], '0'), on), file=out)
        if i['text']: print(show.wrap(i['text'], ' ' * 11, w), file=out)
        for f in i['details'].get('findings', []) or []: print(show.wrap(f"{f.get('id', '')} {f['severity']}: {f['issue']} ({f['path']}:{f['line']})", ' ' * 13, w, ' ' * 11), file=out)
    if replay:
        items = room.state(store, root, caller, run, 0, side)['items']; before = None
        print(f'Replay of {len(items)} recorded steps. No assistant is called.', file=out)
        for i in items:
            if before: time.sleep(min(2.0, max(0, i['at'] - before)) / max(0.1, speed) if speed < 1000 else 0)
            line(i); before = i['at']; out.flush()
        return 0
    try:
        while True:
            s = room.state(store, root, caller, run, last, side)
            for i in s['items']: line(i)
            if s['last'] > last:
                last = s['last']; d = s['standing']
                if d and not s['activity']: print(show.standing(d, on, w), file=out)
            out.flush()
            if end and time.time() > end or seconds == -1: return 0
            time.sleep(0.7)
    except KeyboardInterrupt: return 0
