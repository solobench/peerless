"""Finding provider CLIs and running npm-style (Node script) CLIs inside the sandbox. Offline."""
import os, shutil, subprocess, tempfile, unittest
from pathlib import Path as P
from unittest.mock import patch
from peerless import peers

NODE = shutil.which('node', path='/usr/local/bin:/opt/homebrew/bin')
SCRIPT = """#!/usr/bin/env node
const fs = require('fs'); const path = require('path');
if (process.argv.includes('--version')) {
  console.log(fs.readFileSync(path.join(__dirname, '..', 'VERSION'), 'utf8').trim()); process.exit(0);
}
if (process.argv.includes('--certs')) {
  const tls = require('tls'); console.log((tls.getCACertificates ? tls.getCACertificates('default') : tls.rootCertificates).length > 50 ? 'CERTS' : 'NONE'); process.exit(0);
}
process.exit(64);
"""


class Discovery(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.t = P(d.name).resolve()
        clear = patch.dict(os.environ, {'PEERLESS_BIN_DIR': ''}); clear.start(); self.addCleanup(clear.stop)

    def test_per_provider_override_wins(self):
        f = self.t / 'my-codex'; f.write_text('#!/bin/sh\n'); f.chmod(0o755)
        with patch.dict(os.environ, {'PEERLESS_CODEX_BIN': str(f)}):
            self.assertEqual(peers.binary('codex'), f)

    def test_overrides_reach_background_workers(self):
        from peerless.evidence import location_env
        names = ('PEERLESS_BIN_DIR', 'PEERLESS_CODEX_BIN', 'PEERLESS_CLAUDE_BIN', 'PEERLESS_AGY_BIN')
        with patch.dict(os.environ, {n: '/opt/x' for n in names}):
            self.assertEqual({n: location_env().get(n) for n in names}, {n: '/opt/x' for n in names})

    def test_newest_nvm_node_folder_is_searched(self):
        home = self.t / 'home'
        for v in ('v20.1.0', 'v22.3.0', 'v9.9.9'):
            b = home / '.nvm/versions/node' / v / 'bin'; b.mkdir(parents=True)
            f = b / 'claude'; f.write_text('#!/bin/sh\n'); f.chmod(0o755)
        with patch.object(peers, 'HOME', home), patch.object(peers, 'SEARCH', ()):
            self.assertIn('v22.3.0', str(peers.binary('claude')))

    def script(self, shebang):
        f = self.t / 'cli'; f.write_text(shebang + '\n'); f.chmod(0o755); return f

    def tool(self, folder, mode=0o755):
        folder.mkdir(parents=True, exist_ok=True); f = folder / 'node'; f.write_text('#!/bin/sh\n'); f.chmod(mode); return f

    def test_interpreter_lookup_handles_env_options_nvm_and_permissions(self):
        home = self.t / 'home'; node = self.tool(home / '.nvm/versions/node/v22.3.0/bin')
        self.tool(self.t, 0o644)                       # a non-executable decoy next to the CLI
        with patch.object(peers, 'HOME', home), patch.object(peers, 'SEARCH', ()):
            for line in ('#!/usr/bin/env node', '#!/usr/bin/env -S node --no-warnings', '#!/usr/bin/env -S NODE_ENV=x node'):
                cli = self.script(line)
                self.assertIn(node.resolve(), peers.script_runtime(cli, cli)[0], line)

    def test_non_executable_cli_is_not_available(self):
        f = self.t / 'codex'; f.write_text('x'); f.chmod(0o644)
        with patch.dict(os.environ, {'PEERLESS_CODEX_BIN': str(f)}):
            self.assertIn('not executable', peers.available({'disabled': []})['codex'])

    def test_native_binary_needs_nothing_extra(self):
        self.assertEqual(peers.script_runtime(P('/bin/ls'), P('/bin/ls')), ([], [], []))

    @unittest.skipUnless(NODE, 'node not installed')
    def test_npm_style_cli_runs_inside_the_sandbox(self):
        pkg = self.t / 'lib/node_modules/@acme/fake-cli'; (pkg / 'bin').mkdir(parents=True)
        (pkg / 'VERSION').write_text('9.9.9-fake\n')
        script = pkg / 'bin/cli.js'; script.write_text(SCRIPT); script.chmod(0o755)
        bindir = self.t / 'bin'; bindir.mkdir()
        (bindir / 'codex').symlink_to(script); (bindir / 'node').symlink_to(NODE)
        with patch.dict(os.environ, {'PEERLESS_CODEX_BIN': str(bindir / 'codex')}):
            # Homebrew's Node defaults to a certificate file the sandbox blocks, so ask for the built-in ones.
            (self.t / 'env').mkdir(); self.assertEqual(peers.sandbox('codex', self.t / 'env')[1]['NODE_OPTIONS'], '--use-bundled-ca')
            execs, packages, dirs = peers.script_runtime(bindir / 'codex', script)
            self.assertEqual(packages, [pkg])
            self.assertIn(str(bindir), dirs)
            work = self.t / 'call'; work.mkdir()
            prefix, env, cwd = peers.sandbox('codex', work)
            out = subprocess.run(prefix + ['--version'], env=env, cwd=cwd, capture_output=True, text=True, timeout=20)
            self.assertEqual(out.stdout.strip(), '9.9.9-fake', out.stderr[-400:])
            # Starting is not enough: without trusted certificates it could never reach its provider.
            out = subprocess.run(prefix + ['--certs'], env=env, cwd=cwd, capture_output=True, text=True, timeout=20)
            self.assertEqual(out.stdout.strip(), 'CERTS', out.stderr[-400:])
            # The sandbox still blocks reading outside the package, e.g. this test's other files.
            secret = self.t / 'secret.txt'; secret.write_text('nope')
            probe = self.t / 'lib/node_modules/@acme/fake-cli/bin/read.js'
            probe.write_text("#!/usr/bin/env node\ntry{require('fs').readFileSync(process.argv[2]);console.log('READ')}catch(e){console.log('DENIED')}\n")
            probe.chmod(0o755)
            prefix[-1] = str(probe)
            out = subprocess.run(prefix + [str(secret)], env=env, cwd=cwd, capture_output=True, text=True, timeout=20)
            self.assertEqual(out.stdout.strip(), 'DENIED', out.stderr[-400:])

    @unittest.skipUnless(shutil.which('clang', path='/usr/bin'), 'clang not installed')
    def test_interpreter_with_a_separate_library_runs_but_reads_nothing_else(self):
        """Homebrew's Node loads libnode from ../lib. The sandbox must allow that library and no other file."""
        keg = self.t / 'Cellar/node/1.0'; (keg / 'bin').mkdir(parents=True); (keg / 'lib').mkdir()
        (self.t / 'lib.c').write_text('const char*word(void){return "library loaded";}')
        (self.t / 'node.c').write_text('#include <stdio.h>\n#include <stdlib.h>\nconst char*word(void);int main(int c,char**v){'
                                       'char*s=getenv("OPENSSL_CONF");if(!s||!fopen(s,"r"))return 9;'
                                       'FILE*f=fopen(v[c-1],"r");printf("%s, %s\\n",word(),f?"READ":"DENIED");return 0;}')
        lib = keg / 'lib/libnode.1.dylib'
        for args in (['-dynamiclib', 'lib.c', '-install_name', '@rpath/libnode.1.dylib', '-o', str(lib)],
                     ['node.c', str(lib), '-Wl,-rpath,@loader_path/../lib', '-o', str(keg / 'bin/node')]):
            subprocess.run(['/usr/bin/clang', *args], cwd=self.t, check=True, capture_output=True, timeout=60)
        private = keg / 'lib/private.txt'; private.write_text('nope')
        bindir = self.t / 'bin'; bindir.mkdir(); (bindir / 'node').symlink_to(keg / 'bin/node')
        pkg = self.t / 'lib/node_modules/fake-cli'; pkg.mkdir(parents=True)
        script = pkg / 'cli.js'; script.write_text('#!/usr/bin/env node\n'); script.chmod(0o755)
        (bindir / 'codex').symlink_to(script)
        with patch.dict(os.environ, {'PEERLESS_CODEX_BIN': str(bindir / 'codex')}):
            work = self.t / 'call'; work.mkdir()
            prefix, env, cwd = peers.sandbox('codex', work)
            out = subprocess.run(prefix + [str(private)], env=env, cwd=cwd, capture_output=True, text=True, timeout=20)
        self.assertEqual(out.stdout.strip(), 'library loaded, DENIED', out.stderr[-400:])


if __name__ == '__main__':
    unittest.main()
