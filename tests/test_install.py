"""Installing: a stop in the middle, unusual home folders, wrong options and sudo. Offline, in throwaway homes."""
import json, os, shutil, signal, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from peerless import __version__, install
from peerless.evidence import Refused

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.t = Path(d.name).resolve(); (self.t / 'bin').mkdir()
        env = patch.dict(os.environ, {'PEERLESS_BIN_DIR': str(self.t / 'bin'), 'PEERLESS_HOME': '', 'PEERLESS_NO_HOSTS': ''}); env.start(); self.addCleanup(env.stop)

    def home(self, name='home', versions=(__version__,)):
        h = self.t / name; h.mkdir()
        for v in versions:
            p = h / '.peerless/releases' / v / 'peerless'; p.mkdir(parents=True); (p / '__init__.py').touch(); (p / 'cli.py').write_text(f'import sys\ndef run_cli(): print("{v}", *sys.argv[1:])\n')
        return h


class Rewritten(Base):
    """What an update meets on a computer in use: entries of the version before, and files an assistant has written again."""
    def codex(self, h, text, enable=True): return install.transform(h, install.FILES['codex'], text.encode(), enable)
    def again(self, h):
        """The way the Codex app writes the file: same meaning, no comments, lists on several lines."""
        text = self.codex(h, 'model = "own"\n').decode(); text = ''.join(l + '\n' for l in text.splitlines() if not l.startswith('#')).replace('args = ["serve", "codex"]', 'args = [\n    "serve",\n    "codex",\n]').replace('approval_mode = "approve"\n', 'approval_mode = "approve"\n\n')
        return text + '[desktop]\nmode = "STEPS"\nrows = [\n  [1, 2],\n]\n'

    def test_an_update_knows_what_every_earlier_version_wrote_for_gemini(self):
        h = self.home(); rel = install.FILES['antigravity']; want = install.entry(h, 'antigravity')
        for tools in (install.LEGACY, install.TOOLS_5, [k for k in install.TOOLS if k != 'talk'], install.TOOLS):
            old = json.dumps(dict(mcpServers=dict(peerless=want | dict(tools={k: dict(eager=True) for k in tools}), other=dict(command='x')))).encode()
            self.assertEqual(json.loads(install.transform(h, rel, old, True))['mcpServers'], dict(peerless=want, other=dict(command='x'))); self.assertEqual(json.loads(install.transform(h, rel, old, False))['mcpServers'], dict(other=dict(command='x')))
        for strange in (want | dict(command='/tmp/other'), want | dict(args=['serve', 'x']), want | dict(tools=dict(task=dict(eager=False))), want | dict(env=dict(A='1')), want | dict(tools=[]), 'x'):
            with self.assertRaises(Refused): install.transform(h, rel, json.dumps(dict(mcpServers=dict(peerless=strange))).encode(), True)

    def test_a_codex_file_without_our_comments_is_still_ours(self):
        import tomllib
        h = self.home(); text = self.again(h); self.assertNotIn('#', text); self.assertIn('peerless', tomllib.loads(text)['mcp_servers'])
        self.assertEqual(self.codex(h, text).decode(), text); own = text.replace('[desktop]', '[mcp_servers.peerless.tools.talk]\napproval_mode = "approve"\n\n[desktop]').replace('tool_timeout_sec = 240', 'tool_timeout_sec = 300'); self.assertEqual(self.codex(h, own).decode(), own)
        for x in (text, own): self.assertEqual(tomllib.loads(self.codex(h, x, False).decode()), dict(model='own', desktop=dict(mode='STEPS', rows=[[1, 2]])))
        self.assertIsNone(self.codex(h, text[text.index('[mcp'):text.index('[desktop]')], False))

    def test_a_choice_made_inside_our_codex_part_survives_an_update(self):
        import tomllib
        h = self.home(); text = self.codex(h, 'model = "own"\n').decode(); own = text.replace('# <<< Peerless', '[mcp_servers.peerless.tools.talk]\napproval_mode = "approve"\n# <<< Peerless'); self.assertNotEqual(own, text)
        self.assertEqual(self.codex(h, own).decode(), own); left = self.codex(h, own, False).decode(); self.assertEqual(tomllib.loads(left), dict(model='own')); self.assertNotIn('Peerless', left)

    def test_someone_elses_codex_server_with_our_name_is_left_alone(self):
        h = self.home(); text = '[mcp_servers.peerless]\ncommand = "/tmp/other"\nargs = ["serve", "codex"]\n'
        with self.assertRaises(Refused) as e: self.codex(h, text)
        self.assertIn('name collision', str(e.exception)); self.assertEqual(self.codex(h, text, False).decode(), text)


class Stopped(Base):
    def setUp(self):
        super().setUp(); self.h = self.home(versions=('4.8.0', '4.9.0', __version__)); self.b = self.h / '.peerless'
        (self.b / 'current').symlink_to('releases/4.9.0'); (self.b / 'previous').symlink_to('releases/4.8.0')
        (self.h / '.codex').mkdir(); (self.h / '.codex/config.toml').write_text('model = "own"\n'); (self.h / '.claude.json').write_text('{"keep":1}')

    def links(self): return [os.readlink(self.b / x) for x in ('current', 'previous')]
    def files(self): return {str(p): p.read_bytes() for p in self.h.rglob('*') if p.is_file() and not p.is_symlink() and 'backups' not in p.parts and p.name != 'install.lock'}

    def test_a_signal_while_files_are_written_undoes_everything(self):
        before = self.files(); put = install.put
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(sig.name):
                def arrive(*_): raise KeyboardInterrupt
                usual = signal.signal(sig, arrive); self.addCleanup(signal.signal, sig, usual); sent = []
                def write(path, old, new):
                    put(path, old, new)
                    if path == self.h / '.codex/config.toml' and not sent: sent.append(1); os.kill(os.getpid(), sig)
                with patch.object(install, 'put', write), self.assertRaises(KeyboardInterrupt): install.manage(self.h, 'install')
                self.assertEqual((sent, self.links(), self.files()), ([1], ['releases/4.9.0', 'releases/4.8.0'], before))
                self.assertFalse(signal.pthread_sigmask(signal.SIG_BLOCK, []) & {sig})          # signals work again
        install.manage(self.h, 'install'); self.assertEqual(self.links(), ['releases/' + __version__, 'releases/4.9.0'])

    def test_a_signal_that_the_user_ignores_does_not_stop_it(self):
        self.addCleanup(signal.signal, signal.SIGHUP, signal.signal(signal.SIGHUP, signal.SIG_IGN)); put = install.put          # as under nohup
        def write(*a): put(*a); os.kill(os.getpid(), signal.SIGHUP)
        with patch.object(install, 'put', write): self.assertTrue(install.manage(self.h, 'install')['enabled'])

    def test_a_signal_after_the_last_step_does_not_deny_the_installation(self):
        def arrive(*_): raise KeyboardInterrupt
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, arrive)); real = install.registered; hosts = []
        def last(h, p): hosts.append(p); os.kill(os.getpid(), signal.SIGINT); return real(h, p)          # the check after the last file
        with patch.object(install, 'registered', last), patch.object(install, 'present', lambda h, p: p == 'claude'): self.assertTrue(install.manage(self.h, 'install')['enabled'])
        self.assertEqual((hosts, self.links()[0]), (['claude'], 'releases/' + __version__))

    def test_an_older_release_that_hangs_leaves_this_version_active(self):
        (self.b / 'releases/4.9.0/peerless/install.py').touch(); (self.b / 'runtime/bin').mkdir(parents=True); (self.b / 'runtime/bin/python').touch(); install.manage(self.h, 'install')
        for hangs in ('uninstall', 'install'):
            ran = []
            def program(a, hangs=hangs, ran=ran, **k):
                ran.append(a[-1])
                if a[-1] == hangs and ran.count(hangs) == 1: raise subprocess.TimeoutExpired(a, 120)
                return subprocess.CompletedProcess(a, 0, '', '')
            with patch.object(subprocess, 'run', program), self.assertRaises(install.Refused) as e: install.manage(self.h, 'rollback')
            self.assertEqual(ran[-1], 'install'); self.assertIn('this version is active again', str(e.exception))

    def test_a_moved_program_folder_registers_the_launcher_that_exists(self):
        with patch.dict(os.environ, {'PEERLESS_HOME': str(self.h / 'elsewhere')}):
            wrong = str(self.h / 'elsewhere/bin/peerless'); right = str(self.h / '.peerless/bin/peerless'); entry = install.entry(self.h, 'claude'); self.assertEqual(entry['command'], right)
            old = json.dumps({'mcpServers': {'peerless': entry | {'command': wrong}}}).encode(); self.assertIn(right.encode(), install.transform(self.h, '.claude.json', old, True)); self.assertIsNone(install.transform(self.h, '.claude.json', old, False))

    def test_the_way_back_is_written_before_the_switch(self):
        order = []; replace = os.replace
        def note(a, b): order.append(Path(b).name); replace(a, b)
        with patch.object(install.os, 'replace', note): install.manage(self.h, 'install')
        self.assertEqual(order[:2], ['previous', 'current'])

    def test_sudo_is_refused_before_anything_is_written(self):
        before = self.files()
        with patch.object(install.os, 'geteuid', lambda: 0), self.assertRaisesRegex(Refused, 'without sudo'): install.manage(self.h, 'install')
        self.assertEqual((self.files(), (self.b / 'backups').exists()), (before, False))


class Launcher(Base):
    def test_unusual_home_folders(self):
        for name in ("Ann's Mac", 'a "b" c', 'cost $HOME $(touch pwned)', 'back`touch pwned`tick', 'back\\slash'):
            with self.subTest(name):
                h = self.home(name); run = h / '.peerless/runtime/bin'; run.mkdir(parents=True); (run / 'python').write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n'); (run / 'python').chmod(0o755)
                install.manage(h, 'install'); go = lambda: subprocess.run([str(h / '.peerless/bin/peerless'), 'a b'], cwd=self.t, capture_output=True, text=True, timeout=60)
                r = go(); self.assertEqual((r.stdout, (self.t / 'pwned').exists()), (__version__ + ' a b\n', False), r.stderr)
                install.manage(h, 'uninstall'); self.assertEqual(go().stdout, __version__ + ' a b\n'); install.manage(h, 'install')

    def test_ordinary_paths_keep_the_bytes_that_older_releases_accept(self):
        h = self.home('First Last'); rel = '.peerless/bin/peerless'; b = str(h / '.peerless')
        own = f'#!/bin/sh\nB="{b}"\nR=$(cd "$B/current" && pwd -P) || exit 1\nP="$R/runtime/bin/python"; [ -x "$P" ] || P="$B/runtime/bin/python"\n' + "exec \"$P\" -I -c 'import sys;sys.path.insert(0,sys.argv.pop(1));from peerless.cli import run_cli;run_cli()' \"$R\" \"$@\"\n"
        old = f'#!/bin/sh\nexec "{b}/runtime/bin/python" -I -c ' + f"'import sys;sys.path.insert(0,\"{b}/current\");from peerless.cli import run_cli;run_cli()' \"$@\"\n"
        self.assertEqual(install.transform(h, rel, None, True).decode(), own); self.assertEqual(install.transform(h, rel, old.encode(), True).decode(), own)          # 6.0, and an upgrade from 5.3
        (h / '.peerless/runtime/bin').mkdir(parents=True); (h / '.peerless/runtime/bin/python').touch(); self.assertEqual(install.transform(h, rel, own.encode(), False).decode(), old)          # back to 5.3


class Scripts(Base):
    def setUp(self):
        super().setUp(); self.d = self.t / 'download'; self.h = self.t / 'home'; self.h.mkdir()
        for f, text in {'app/peerless/a.py': 'x = 1\n', 'app/requirements.lock': 'lock\n', 'runtime/lib/b.py': 'y = 1\n', 'runtime/bin/python': '#!/bin/sh\n[ -n "$3" ] || exit 0\necho "hosts off: ${PEERLESS_NO_HOSTS:-no}"\n', 'VERSION': '1.2.3\n', 'SYSTEM': f'{os.uname().sysname} any\n'}.items():
            (self.d / f).parent.mkdir(parents=True, exist_ok=True); (self.d / f).write_text(text)
        (self.d / 'runtime/bin/python').chmod(0o755); shutil.copy2(SCRIPTS / 'bundle_install.sh', self.d / 'install.sh')

    def run_(self, *a, script=None, **env):
        r = subprocess.run(['sh', str(script or self.d / 'install.sh'), *a], env=dict(HOME=str(self.h), PATH=f'{self.t}/bin:/usr/bin:/bin') | env, capture_output=True, text=True, timeout=60); return r.returncode, r.stdout + r.stderr

    def test_only_the_known_option_is_accepted(self):
        for a in (['--no-host'], ['--help'], ['--no-hosts', 'x'], ['']):
            code, out = self.run_(*a); self.assertEqual((code, list(self.h.iterdir())), (1, []), a); self.assertIn('Nothing was changed', out)
        self.assertEqual(self.run_(), (0, 'hosts off: no\n')); self.assertEqual(self.run_('--no-hosts'), (0, 'hosts off: 1\n')); self.assertEqual(self.run_(PEERLESS_NO_HOSTS='1'), (0, 'hosts off: 1\n'))
        code, out = self.run_('--no-hosts', script=SCRIPTS / 'install.sh'); self.assertEqual(code, 1); self.assertIn('takes no options', out)

    def test_an_existing_release_is_compared_whole(self):
        self.assertEqual(self.run_()[0], 0); rel = self.h / '.peerless/releases/1.2.3'; (rel / 'runtime/lib/__pycache__').mkdir(); self.assertEqual(self.run_()[0], 0)
        for f in ('peerless/a.py', 'requirements.lock', 'runtime/lib/b.py'):
            was = (rel / f).read_text(); (rel / f).write_text('changed'); code, out = self.run_(); self.assertEqual((code, (rel / f).read_text()), (1, 'changed')); self.assertIn('different or missing files', out); (rel / f).write_text(was)
        shutil.rmtree(rel / 'runtime'); code, out = self.run_(); self.assertEqual(code, 1); self.assertIn('(runtime)', out)

    def test_sudo_is_refused(self):
        (self.t / 'bin/id').write_text('#!/bin/sh\necho 0\n'); (self.t / 'bin/id').chmod(0o755)
        for s in (None, SCRIPTS / 'install.sh'): code, out = self.run_(script=s); self.assertEqual((code, list(self.h.iterdir())), (1, []), out); self.assertIn('without sudo', out)


if __name__ == '__main__': unittest.main()
