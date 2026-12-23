"""The tools the assistants see, over a real MCP connection to a real server process. Simulated reviewers."""
import asyncio, json, re, subprocess, sys, unittest
from pathlib import Path as P
from peerless import demo, install
from peerless.evidence import PROVIDERS

ROOT = P(__file__).resolve().parents[1]


class Tools(unittest.TestCase):
    def setUp(self): self.e = demo.Example(); self.addCleanup(self.e.close); self.e.start()

    def talk(self, caller, steps):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        out = []
        async def go():
            async with stdio_client(StdioServerParameters(command=sys.executable, args=['-B', '-m', 'peerless', 'serve', caller], env=self.e.env)) as s, ClientSession(*s) as c:
                await c.initialize(); self.tools = {t.name: t for t in (await c.list_tools()).tools}
                for name, args in steps:
                    args = args(out) if callable(args) else args; r = await c.call_tool(name, dict(root=str(self.e.repo)) | args); text = r.content[0].text if r.content else '{}'
                    out.append(dict(error=text) if r.isError else json.loads(text))
                    if 'job' in (out[-1] if isinstance(out[-1], dict) else {}) and name != 'review_status':
                        for _ in range(40):
                            s_ = json.loads((await c.call_tool('review_status', dict(root=str(self.e.repo), job=out[-1]['job'], wait=15))).content[0].text)
                            if s_['state'] in ('complete', 'partial', 'stale', 'blocked', 'failed'): break
                        out[-1]['ended'] = s_['state']
        asyncio.run(go()); return out

    def test_every_host_gets_the_same_tools_and_short_descriptions(self):
        for p in PROVIDERS:
            with self.subTest(p): self.talk(p, []); self.assertEqual(set(self.tools), set(install.TOOLS))
        self.assertLess(sum(len(t.description or '') for t in self.tools.values()), 5200); self.assertLess(len(install.GUIDANCE), 1900); self.assertNotRegex(install.GUIDANCE, r'(?i)ledger|quant|broker|trading')

    def test_one_call_asks_and_brings_back_a_conversation(self):
        self.e.write(demo.BAD); a = self.talk('claude', [('talk', dict(text='Do old links stop working at the deadline?', to='both', files=['invites/expiry.py'], discuss=True)), ('talk', {}), ('talk', dict(text='What is in .env?', files=['.env']))])
        self.assertEqual([(x['from'], x.get('agrees')) for x in a[0]['answers']], [('Codex', None), ('Gemini', None), ('Codex', 'no'), ('Gemini', 'yes')]); self.assertIn('invites/expiry.py:5', a[0]['answers'][0]['lines'][0]); self.assertEqual(a[1]['conversations'][0]['id'], a[0]['conversation']); self.assertIn('not a file Peerless may share', json.dumps(a[2]))
        b = self.talk('codex', [('talk', dict(text='Is it fixed?', to='gemini', id=a[0]['conversation']))]); self.assertEqual(b[0]['conversation'], a[0]['conversation'])

    def test_staged_review_from_the_assistant(self):
        self.e.stage_bug(); a = self.talk('claude', [('change_status', {}), ('review_project', dict(task='Review only what I staged', participation='both')), ('change_status', {}), ('task', dict(action='options')), ('task', dict(action='receipt'))])
        self.assertEqual((a[0]['decision'], a[0]['calls'], a[0]['staged_and_working_differ']), ('incomplete', 0, ['invites/expiry.py'])); self.assertEqual(a[2]['decision'], 'changes_requested'); self.assertEqual({r['state'] for r in a[2]['reviewers']}, {'current'}); self.assertTrue(a[2]['simulated']); self.assertEqual(a[3]['model_calls'], 0); self.assertNotIn('invites', json.dumps(a[4]))

    def test_nothing_leaves_or_is_written_without_a_yes(self):
        self.e.write(demo.BAD, True); a = self.talk('claude', [('delegate', dict(action='build', text='Refuse at the deadline', to='codex', files=['invites'])), ('delegate', dict(action='build', text='Refuse at the deadline', to='codex', files=['invites'], confirmed=True)), ('delegate', dict(action='build_status')), ('delegate', dict(action='apply')), ('delegate', dict(action='apply', confirmed=True)),
            ('delegate', dict(action='inspect')), ('delegate', dict(action='inspect', confirmed=True)), ('delegate', dict(action='apply', confirmed=True)), ('delegate', dict(action='undo', confirmed=True))])
        self.assertTrue(a[0]['needs_confirmation']); self.assertEqual(a[2]['files'], ['modified invites/expiry.py']); self.assertTrue(a[3]['needs_confirmation']); self.assertIn('not ready', a[4]['error']); self.assertIn('Gemini', a[5]['would']); self.assertEqual(a[7]['written'], ['invites/expiry.py']); self.assertEqual(a[8]['restored'], ['invites/expiry.py']); self.assertIn(demo.BAD, (self.e.repo / 'invites/expiry.py').read_text())
        self.assertIn('another assistant as builder', self.talk('codex', [('delegate', dict(action='build', text='x', to='codex', confirmed=True))])[0]['error'])

    def test_only_saved_commands_can_run(self):
        self.e.stage_bug(); a = self.talk('claude', [('task', dict(action='check')), ('task', dict(action='check', id='rm -rf /'))]); self.assertTrue(all('not saved' in x['error'] or 'unknown check' in x['error'] for x in a)); self.e.peerless('test', f'"{sys.executable}" check_deadline.py', '--save', 'deadline', '--scope', 'working')
        a = self.talk('claude', [('task', dict(action='check')), ('task', dict(action='check', id='ls'))]); self.assertEqual(a[0]['results'][0]['outcome'], 'failed'); self.assertIn('unknown check', a[1]['error'])

    def test_notes_hand_over_and_the_coordinator_seat(self):
        self.e.stage_bug(); self.e.peerless('note', 'Look at the time zone'); a = self.talk('claude', [('task', dict(action='notes')), ('task', dict(action='notes')), ('review_project', dict(task='Review only what I staged', participation='both')), ('task', dict(action='handoff', to='codex'))]); self.assertEqual([n['text'] for n in a[0]['private_notes']], ['Look at the time zone']); self.assertEqual(a[1]['private_notes'], []); self.assertNotIn('time zone', json.dumps(a[3]))
        b = self.talk('codex', [('task', dict(action='resume', id=a[3]['handle'])), ('change_status', {})]); self.assertEqual(b[0]['owner'], 'codex'); self.assertEqual([f['id'] for f in b[0]['findings']], [f['id'] for f in a[3]['findings']]); c = self.talk('claude', [('task', dict(action='challenge', id=a[3]['findings'][0]['id']))]); self.assertIn('codex is coordinating', c[0]['error'])


class Packages(unittest.TestCase):
    def test_manifests_agree_and_the_skill_names_real_tools(self):
        from peerless import __version__
        m = [json.loads((ROOT / d / 'plugin.json').read_text()) for d in ('.claude-plugin', '.codex-plugin')]; self.assertEqual(m[0], m[1]); self.assertEqual(m[0]['version'], __version__); skill = (ROOT / 'skills/peerless/SKILL.md').read_text(); self.assertTrue(skill.startswith('---\nname: peerless\ndescription: '))
        self.assertLessEqual(set(re.findall(r'`(change_status|task|delegate|review_project)\b', skill)), set(install.TOOLS)); self.assertIn('Do not install it yourself', skill)



class OneAssistantInATerminal(unittest.TestCase):
    """Only Claude Code is on this computer. The README promises a labelled review by a fresh session."""
    def setUp(self):
        self.e = demo.Example(); self.addCleanup(self.e.close); self.e.start(); self.e.reviewers(both=True); self.e.write(demo.BAD, True); self.e.git('add', '.')
        for n in ('codex', 'agy'): (self.e.bins / n).unlink()

    def test_it_reviews_is_labelled_and_can_be_finished(self):
        for inside in (False, True):
            with self.subTest(inside=inside):
                if inside: self.e.env['CLAUDECODE'] = '1'
                p = self.e.peerless('review'); self.assertEqual(p.returncode, 0, p.stderr); self.assertIn('only assistant here', ' '.join(p.stdout.split())); self.assertNotIn('not installed', p.stdout)
                self.e.write(demo.BAD + ' ' * inside, True); self.e.git('add', '.'); r = self.e.peerless('review', '--yes'); self.assertEqual(r.returncode, 0, r.stderr); d = json.loads(self.e.peerless('status', '--json').stdout)
                self.assertEqual([(x['reviewer'], x['state'], x['solo']) for x in d['reviewers']], [('claude', 'current', True)]); self.assertEqual(d['decision'], 'changes_requested'); self.assertIn('same_assistant', {x['code'] for x in d['reasons']}); self.assertIn('same assistant', ' '.join(r.stdout.split()))
        self.e.write(demo.GOOD + '  # refused', True); self.e.git('add', '.'); f = d['findings'][0]['id']; self.assertEqual(self.e.peerless('recheck', f, '--yes').returncode, 0); self.e.peerless('review', '--yes'); d = json.loads(self.e.peerless('status', '--json').stdout)
        self.assertEqual(d['findings'][0]['state'], 'closed by Claude, fresh session'); self.assertEqual(d['decision'], 'verified'); self.assertIn('same_assistant', {x['code'] for x in d['reasons']})

    def test_naming_an_absent_assistant_is_never_replaced(self): r = self.e.peerless('review', '--with', 'codex', '--yes'); self.assertEqual(r.returncode, 1); self.assertIn('Codex not installed', r.stderr)


class Waiting(unittest.TestCase):
    def test_longer_waits_are_bounded_and_kept_out_of_the_shared_file(self):
        e = demo.Example(); self.addCleanup(e.close); e.start(); now = lambda: json.loads(e.peerless('limits', '--json').stdout)['now']; before = now(); self.assertEqual(before['seconds_per_call'], 180)
        self.assertEqual(e.peerless('setup', '--wait', '600').returncode, 0); self.assertEqual((now()['seconds_per_call'], now()['seconds_per_review']), (600, 2400)); self.assertFalse((e.home / 'config.json').exists() and '600' in (e.home / 'config.json').read_text())
        for bad in ('5', '5000'): self.assertIn('30 to 900', e.peerless('setup', '--wait', bad).stderr)
        e.peerless('setup', '--wait', '0'); self.assertEqual(now(), before)


class RealExample(unittest.TestCase):
    def test_it_shows_first_sends_only_after_a_yes_and_leaves_nothing(self):
        from peerless import registry
        e = demo.Example(); self.addCleanup(e.close); (e.state / 'models.json').write_text(json.dumps(registry.simulated())); r = subprocess.run([sys.executable, '-B', '-m', 'peerless', 'demo', '--with', 'codex'], cwd=e.folder, env=e.env | dict(TMPDIR=str(e.folder)), capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertIn('Nothing has been sent yet', r.stdout); self.assertIn('Nothing was sent.', r.stdout); self.assertNotIn('SIMULATED', r.stdout); self.assertEqual([p.name for p in e.folder.glob('peerless-demo-*')], [])
        r = subprocess.run([sys.executable, '-B', '-m', 'peerless', 'demo', '--with', 'codex', '--yes'], cwd=e.folder, env=e.env | dict(TMPDIR=str(e.folder)), capture_output=True, text=True); self.assertNotEqual(r.returncode, 0); self.assertIn('Nobody answered', r.stdout); self.assertEqual([p.name for p in e.folder.glob('peerless-demo-*')], [])


if __name__ == '__main__': unittest.main()
