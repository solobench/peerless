"""The live view: who may read it, what it shows, notes that stay private and challenges that are sent once."""
import hashlib, http.client, importlib.util, io, json, re, sys, threading, time, unittest
from unittest.mock import patch
from peerless import decision, peers, room, staged, trace, track, viewer
from peerless.evidence import Refused, config
from peerless.engine import run
from peerless.journal import Journal
from test_work import Work

MARKS = {'claude.svg': '05082a41cb75c1a6', 'codex.svg': '38bdfae377145143', 'gemini.svg': 'bc05f3b7c9b81be8'}          # the approved files, so a mix-up cannot pass

BAD = dict(path='app/expiry.txt', line=1, severity='high', kind='source', issue='Codex thinks it accepts the exact deadline', evidence='x', impact='x', fix='x', test='now equals expiry')


class Page(Work):
    def setUp(self):
        super().setUp(); self.stage_bug(); self.job(lambda p, x, n, c: self.reply(x, n, findings=[BAD] if p == 'codex' else [], disposition='changes' if p == 'codex' else 'approve'), task='Review only what I staged', participation='both')
        self.v = viewer.Viewer(self.s, self.r); threading.Thread(target=self.v.server.serve_forever, daemon=True).start(); self.addCleanup(lambda: (self.v.server.shutdown(), self.v.server.server_close())); self.cookie = f'peerless{self.v.port}={self.v.session}'; self.host = f'127.0.0.1:{self.v.port}'

    def ask(self, path, body=None, **headers):
        c = http.client.HTTPConnection('127.0.0.1', self.v.port, timeout=30); h = {'Host': self.host, 'Cookie': self.cookie, 'X-Peerless': self.v.token} | ({'Origin': 'http://' + self.host} if body is not None else {}) | {k.replace('_', '-'): v for k, v in headers.items()}
        c.request('GET' if body is None else 'POST', path, None if body is None else json.dumps(body), {k: v for k, v in h.items() if v}); r = c.getresponse(); data = r.read(); c.close(); return r.status, dict(r.getheaders()), data

    def js(self, path, body=None, code=200): s, _, d = self.ask(path, body); self.assertEqual(s, code, d[:300]); return json.loads(d)

    def test_the_address_works_once_and_nothing_is_readable_without_it(self):
        self.assertEqual(self.ask('/api/state', Cookie='')[0], 401); self.assertEqual(self.ask('/', Cookie='peerless=wrong')[0], 401); self.assertEqual(self.ask('/open?key=wrong', Cookie='')[0], 403)
        s, h, _ = self.ask('/open?key=' + self.v.key, Cookie=''); self.assertEqual((s, h['Location']), (303, '/#k=' + self.v.token)); self.assertNotIn(self.v.token, h['Set-Cookie']); self.assertIn(f'peerless{self.v.port}=', h['Set-Cookie']); self.assertIn('HttpOnly; SameSite=Strict', h['Set-Cookie']); self.assertEqual(self.ask('/open?key=' + self.v.key, Cookie='')[0], 403)
        self.assertEqual(self.v.server.server_address[0], '127.0.0.1')

    def test_other_pages_cannot_read_or_post(self):
        self.assertEqual(self.ask('/api/state', Host='evil.example')[0], 403); self.assertEqual(self.ask('/', Host=f'evil.example:{self.v.port}')[0], 403)
        for bad, code in ((dict(Origin='http://evil.example'), 403), (dict(Origin=''), 403), (dict(X_Peerless=''), 401), (dict(X_Peerless='1'), 401), (dict(X_Peerless=self.v.session), 401)): self.assertEqual(self.ask('/api/note', dict(text='x'), **bad)[0], code)
        self.assertEqual(room.notes(self.s, self.r), []); _, h, page = self.ask('/'); self.assertIn("default-src 'none'", h['Content-Security-Policy']); self.assertEqual(h['X-Frame-Options'], 'DENY'); self.assertFalse(re.search(rb'https?://|<script>|style=|onclick=', page))          # nothing external, nothing inline
        for p in ('/../engine.py', '/main.js/../../cli.py', '/%2e%2e/cli.py', '/state'): self.assertEqual(self.ask(p)[0], 404)

    def test_a_stolen_cookie_is_not_enough(self):
        """Browsers send a cookie of 127.0.0.1 to every port, so another local server can read it. It still gets neither data nor the second secret."""
        for path in ('/api/state', '/api/desk/reviews', '/api/desk/receipt'): self.assertEqual(self.ask(path, X_Peerless='')[0], 401)
        for path in ('/', '/main.js', '/live.js'): self.assertNotIn(self.v.token.encode(), self.ask(path, X_Peerless='')[2])

    def test_two_pages_in_one_browser_keep_their_own_session(self):
        other = viewer.Viewer(self.s, self.r); self.addCleanup(other.server.server_close); self.assertEqual(self.ask('/api/state', Cookie=f'{self.cookie}; peerless{other.port}={other.session}')[0], 200); self.assertEqual(self.ask('/api/state', Cookie=f'peerless{self.v.port}={other.session}')[0], 401)

    def test_a_task_from_another_window_is_news(self):
        n = self.js('/api/state'); Journal(self.s, self.r).current(label='made elsewhere'); d = self.js(f"/api/state?run={n['run']['id']}&wait=0"); self.assertNotEqual(d['stamp'], n['stamp']); self.assertIn('made elsewhere', [r['label'] for r in d['runs']]); self.assertEqual(d['run']['id'], n['run']['id'])          # listed, but the task on screen stays

    def test_odd_requests_get_an_answer(self):
        for body in ([1], dict(args=[1]), dict(args=dict(with_=5), what=5), dict(what='review', args={'with': 5}), dict(what='compare', args=dict(ids=5)), dict(what='build', args=dict(builders=True)), 'text', 5, dict(run=['x'], what='new')):
            with self.subTest(body): self.assertIn(self.ask('/api/ask', body)[0], (400, 409))
        self.assertEqual(self.ask('/api/note', dict(text='x', run='deleted long ago'))[0], 409); self.assertEqual(self.ask('/api/state')[0], 200)

    def test_the_page_never_builds_markup_from_text(self):
        files = {f.name: f.read_text() for f in viewer.WEB.glob('*.js')}; self.assertEqual(set(files), {'main.js', 'ui.js', 'icons.js', 'live.js', 'demo.js'})
        for name, code in files.items():
            with self.subTest(name):
                self.assertFalse(re.search(r'innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function|javascript:', code)); self.assertFalse(re.search(r'sessionStorage|indexedDB|document\.cookie|https?://(?!www\.w3\.org/2000/svg)', code))
                if name == 'live.js': self.assertEqual(sorted(re.findall(r'localStorage\.\w+\([^)]*\)', code)), ["localStorage.getItem('peerlessKey')", "localStorage.setItem('peerlessKey', pass)"]); self.assertEqual(code.count('localStorage'), 2)          # the key of this one page, nothing of yours
                elif name != 'demo.js': self.assertNotIn('localStorage', code)          # the scripted example remembers only its own place
        self.assertNotIn('demo.js', files['live.js']); self.assertNotIn('/api/', files['demo.js']); self.assertNotIn('fetch(', files['demo.js'])          # two sources that cannot mix

    def test_everything_the_page_needs_is_served_and_packaged(self):
        spec = importlib.util.spec_from_file_location('build_release', viewer.WEB.parents[2] / 'scripts/build_release.py'); build = importlib.util.module_from_spec(spec); spec.loader.exec_module(build); names = {f.name for f in viewer.WEB.iterdir() if f.is_file()}
        self.assertEqual([n for n in names if not build.APP.match('src/peerless/web/' + n)], []); text = ''.join((viewer.WEB / n).read_text() for n in names if n.endswith(('.js', '.css', '.html'))); self.assertEqual({n for n in names if n not in text}, {'index.html', 'notices.txt'})          # nothing is packaged that nobody uses
        self.js('/api/state')
        for n in sorted(names):
            with self.subTest(n): self.assertEqual(self.ask('/' + n)[0], 200)
        self.assertEqual({n: hashlib.sha256((viewer.WEB / n).read_bytes()).hexdigest()[:16] for n in MARKS}, MARKS)

    def test_state_matches_the_terminal_decision_and_uses_no_call(self):
        with patch.object(peers, 'invoke', side_effect=AssertionError('a call')): d = self.js('/api/state')
        self.assertEqual(d['standing']['decision'], track.standing(self.s, self.r)['decision']); self.assertEqual([i['title'] for i in d['items'] if i['kind'] == 'review.answered'], ['Asks for changes', 'No objection']); again = self.js('/api/state?after=' + str(d['last'])); self.assertEqual(again['items'], [])          # reconnecting does not repeat anything

    def test_waiting_for_news_ends_when_something_happens(self):
        d = self.js('/api/state'); threading.Timer(0.6, lambda: room.note(self.s, self.r, 'hello')).start(); t = time.time(); n = self.js(f"/api/state?wait=10&after={d['last']}&seen={d['stamp']}"); self.assertLess(time.time() - t, 6); self.assertEqual([i['title'] for i in n['items']], ['Private note'])
        self.f.write_bytes(b'x\n'); self.g('add', '.'); self.assertNotEqual(self.js('/api/state')['stamp'], n['stamp'])          # a new staged version is news too

    def test_a_diff_shows_the_staged_version_without_secrets(self):
        (self.app / 'limits.py').write_text('a = 1\ntoken = "abcdef"\n'); self.g('add', 'app/limits.py'); d = self.js('/api/desk/diff?path=app/expiry.txt'); self.assertIn('now <= expiry', json.dumps(d)); self.assertNotIn('abcdef', json.dumps(self.js('/api/desk/diff?path=app/limits.py'))); self.assertEqual(self.ask('/api/desk/diff?path=../x')[0], 409); self.assertEqual(self.ask('/api/desk/diff?path=other.txt')[0], 409)

    def test_notes_are_private_and_collected_once(self):
        self.js('/api/note', dict(text='PRIVATE words')); self.assertIn('PRIVATE', json.dumps(self.js('/api/state')['items'])); self.assertEqual([n['state'] for n in room.notes(self.s, self.r)], ['queued']); got = room.notes(self.s, self.r, collect=True); self.assertEqual(len(got), 1); self.assertEqual(room.notes(self.s, self.r, collect=True), [])
        room.handled(self.s, self.r, got[0]['id']); self.assertEqual(room.notes(self.s, self.r)[0]['state'], 'handled'); sent = []
        self.job(lambda p, x, n, c: sent.append(json.dumps(x)) or self.reply(x, n), task='Review only what I staged again', participation='both'); self.assertTrue(sent); self.assertNotIn('PRIVATE', ''.join(sent)); self.assertNotIn('PRIVATE', json.dumps(Journal(self.s, self.r).events(Journal(self.s, self.r).current())))

    def test_text_view_and_replay_make_no_call(self):
        out = io.StringIO()
        with patch.object(peers, 'invoke', side_effect=AssertionError('a call')): viewer.terminal(self.s, self.r, seconds=-1, out=out); viewer.terminal(self.s, self.r, replay=True, speed=1e6, out=out)
        self.assertEqual(out.getvalue().count('Asks for changes'), 2); self.assertNotIn('\033', out.getvalue())


class Challenges(Work):
    def setUp(self):
        super().setUp(); self.stage_bug(); self.job(lambda p, x, n, c: self.reply(x, n, findings=[BAD] if p == 'codex' else [], disposition='changes' if p == 'codex' else 'approve', verdict=f'{p} verdict'), task='Review only what I staged', participation='both'); self.i = track.standing(self.s, self.r)['findings'][0]['id']

    def answer(self, q, status='persists', **kw):
        sent = []; run(self.s, self.r, 'claude', q['job'], q['owner'], lambda p, x, n, c, *a: (sent.append(json.loads(json.dumps(x))), (dict(provider=p, nonce=x['nonce'], round=n, status='ok'), self.reply(x, n, disposition='no_opinion', closures=[dict(id='CLAIM', status=status, evidence='line 1')])))[1]); return sent

    def test_preview_then_one_dispatch(self):
        p = room.preview(self.s, self.r, 'claude', self.i, 'is it really'); self.assertEqual((p['reviewer'], p['kind']), ('antigravity', 'tie-break')); text = json.dumps(p['sent']); self.assertNotRegex(text, r'(?i)codex|gemini'); self.assertIn('[name]', text); self.assertIn('now <= expiry', text)          # no names, and the staged lines
        before = track.standing(self.s, self.r)['decision']; q = room.confirm(self.s, self.r, 'claude', p['preview'], launch=False); sent = self.answer(q); self.assertEqual(sent[0]['challenge'], p['sent'])                                                    # exactly what was shown
        for again in (p['preview'], 'P-unknown'):
            with self.assertRaises(Refused): room.confirm(self.s, self.r, 'claude', again, launch=False)
        item = next(i for i in room.state(self.s, self.r)['items'] if i['kind'] == 'challenge.answered'); self.assertEqual(item['title'], 'The claim holds'); self.assertEqual(track.standing(self.s, self.r)['decision'], before)                                      # advice changes nothing

    def test_changed_files_and_old_previews_are_refused(self):
        p = room.preview(self.s, self.r, 'claude', self.i); self.f.write_bytes(b'now <= expiry # changed\n'); self.g('add', '.')
        with self.assertRaisesRegex(Refused, 'changed'): room.confirm(self.s, self.r, 'claude', p['preview'], launch=False)
        p = room.preview(self.s, self.r, 'claude', self.i); self.assertTrue(p['outdated'])
        with patch.object(room.time, 'time', return_value=time.time() + 400), self.assertRaisesRegex(Refused, 'expired'): room.confirm(self.s, self.r, 'claude', p['preview'], launch=False)

    def test_later_messages_and_the_speaker_are_left_out(self):
        first = Journal(self.s, self.r).events(Journal(self.s, self.r).current()); e = next(x for x in first if x['kind'] == 'review.answered' and x['data']['reviewer'] == 'codex'); room.say(self.s, self.r, 'LATER summary'); room.note(self.s, self.r, 'SECRET note'); p = room.preview(self.s, self.r, 'claude', e['id']); self.assertNotIn('LATER', json.dumps(p['sent'])); self.assertNotIn('SECRET', json.dumps(p['sent']))
        for who in ('codex', 'claude'):
            with self.assertRaises(Refused): room.preview(self.s, self.r, 'claude', self.i, reviewer=who)

    def test_stop_keeps_what_arrived(self):
        self.f.write_bytes(b'now <= expiry # v2\n'); self.g('add', '.'); q = self.s.start(self.r, 'claude', 'Review only what I staged now', launch=False, memory='none', participation='both', budget=2)
        def answer(p, x, n, *a):
            if p == 'antigravity': time.sleep(0.6); self.s.view(self.r, 'claude', q['job'], 'cancel'); time.sleep(0.5); return dict(provider=p, round=n, status='cancelled or deadline'), None
            return dict(provider=p, nonce=x['nonce'], round=n, status='ok'), self.reply(x, n)
        run(self.s, self.r, 'claude', q['job'], q['owner'], answer); d = track.standing(self.s, self.r); self.assertEqual({r['reviewer']: r['state'] for r in d['reviewers']}, {'codex': 'current', 'antigravity': 'older version'}, d['reasons'])


class EvidenceMap(Work):
    def setUp(self):
        super().setUp(); (self.r / 'lib').mkdir(); (self.r / 'lib/limits.py').write_text('def limit(x):\n    return x < 10\n'); (self.r / 'lib/mail.py').write_text('def greet(name):\n    return "hi " + name\n'); (self.r / 'lib/door.py').write_text('from limits import limit\n\ndef is_open(x):\n    return limit(x)\n'); self.g('add', '.'); self.g('commit', '-qm', 'lib')
        for r, p, s in (('R1', 'lib/door.py', 'is_open'), ('R2', 'lib/mail.py', 'greet')): trace.declare(self.s, self.r, 'claude', r, p, s, 'check ' + r, 'text ' + r)
        (self.r / 'lib/new.py').write_text('x = 1\n'); self.g('add', '.')
        self.prove()

    def prove(self):
        log = Journal(self.s, self.r); d = track.observe(self.r, self.s.settings(self.r)); log.append(log.current(), 'scope.seen', dict(identity=d['identity'], scope='staged', files=d['files']), id='s' + d['identity'])
        for r in ('R1', 'R2'): log.append(log.current(), 'check.finished', dict(check=r, name='check ' + r, outcome='passed', identity=d['identity'], target='staged', environment='copy', required=True, covers=[r]))

    def rows(self): return {r['id']: r for r in trace.trace(self.s, self.r)['requirements']}

    def test_a_changed_helper_reopens_only_what_uses_it(self):
        self.assertEqual({k: r['state'] for k, r in self.rows().items()}, dict(R1='proven', R2='proven')); (self.r / 'lib/limits.py').write_text('def limit(x):\n    return x <= 10\n'); self.g('add', '.'); r = self.rows(); self.assertEqual((r['R1']['state'], r['R2']['state']), ('reopened', 'still proven')); self.assertIn('lib/door.py', r['R1']['missing'][0])
        t = trace.trace(self.s, self.r); self.assertIn('lib/door.py', t['widen']); self.assertEqual({x['basis'] for x in r['R1']['links'] if x['kind'] == 'affected'}, {'inferred from imports and calls'}); s = trace.trace(self.s, self.r, select='limit'); self.assertEqual((s['found_in'], s['used_by'], [x['id'] for x in s['requirements']]), (['lib/limits.py'], ['lib/door.py'], ['R1']))

    def test_renamed_symbol_deleted_file_and_dynamic_loading_stay_visible(self):
        (self.r / 'lib/door.py').write_text('from limits import limit\n\ndef opens(x):\n    return limit(x)\n'); self.g('add', '.'); self.assertIn('no longer defined', json.dumps(self.rows()['R1']['links'])); self.g('rm', '-qf', 'lib/mail.py'); self.assertEqual(self.rows()['R2']['state'], 'broken')
        self.g('reset', '-q', '--hard'); (self.r / 'lib/mail.py').write_text('import importlib\n\ndef greet(name):\n    return importlib.import_module(name).hello()\n'); (self.r / 'lib/new.py').write_text('x = 2\n'); self.g('add', '.'); r = self.rows()['R2']; self.assertNotIn(r['state'], ('proven', 'still proven')); self.assertIn('dynamically', json.dumps(r['links']))


if __name__ == '__main__': unittest.main()
