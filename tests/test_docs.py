"""Public pages may only show commands, links and version numbers that are real."""
import argparse, re, shlex, sys, unittest
from pathlib import Path
from unittest.mock import patch
from peerless import __version__, cli, help as H

ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted([*ROOT.glob('*.md'), *ROOT.glob('docs/*.md'), *ROOT.glob('skills/*/SKILL.md')])
VERBS = {v for _, rows in H.GROUPS for v, _ in rows} | {'help'}


class Parsed(Exception): pass


def commands(text):
    """Commands in code blocks of shell type, and in `inline code`."""
    for block in re.findall(r'```sh\n(.*?)```', text, re.S):
        for line in block.splitlines():
            m = re.match(r'\s*(?:\S*/)?peerless (.+)$', line.split('     ')[0])
            if m: yield m[1].split(' || ')[0].split(' #')[0]
    for code in re.findall(r'`([^`\n]+)`', re.sub(r'```.*?```', '', text, flags=re.S)):
        m = re.match(r'(?:\S*/)?peerless ([a-z].*)$', code)
        if m: yield m[1].split(' || ')[0]


def parses(line):
    real = argparse.ArgumentParser.parse_args
    def stop(self, *a, **k): real(self, *a, **k); raise Parsed
    with patch.object(sys, 'argv', ['peerless', *shlex.split(line.replace('"..."', '"x"'))]), patch.object(argparse.ArgumentParser, 'parse_args', stop), patch.object(argparse.ArgumentParser, 'exit', lambda *a: None), patch.object(argparse.ArgumentParser, 'error', lambda self, m: (_ for _ in ()).throw(ValueError(m))), patch('builtins.print'):
        try: cli.main()
        except Parsed: return ''
        except ValueError as e: return str(e)
    return ''


class Pages(unittest.TestCase):
    def test_every_command_shown_is_accepted_by_the_real_parser(self):
        seen = 0
        for page in PAGES:
            for line in commands(page.read_text()):
                if line.split()[0] not in VERBS and not line.startswith('-'): self.fail(f'{page.name}: no such command: peerless {line}')
                seen += 1; bare = line.split()[0] in ('settle', 'challenge', 'build', 'receipt', 'waive', 'plan', 'adapter', 'visual', 'branch', 'compare', 'learn', 'evidence', 'project', 'handoff', 'resume') and len(line.split()) == 1          # a mention of the name, not a call
                if not bare: self.assertEqual(parses(line), '', f'{page.name}: peerless {line}')
        self.assertGreater(seen, 30)

    def test_the_check_notices_an_invented_command(self):
        for bad in ('branch add other-fix', 'compare --all', 'review --fast', 'build go'): self.assertNotEqual(parses(bad), '', bad)
        self.assertEqual(list(commands('```sh\n~/.peerless/bin/peerless status\n```\nthen `peerless check || exit 1`')), ['status', 'check'])

    def test_links_and_headings_exist(self):
        slug = lambda h: re.sub(r'[^\w\- ]', '', h.lower()).strip().replace(' ', '-')
        for page in PAGES:
            for target in re.findall(r'\]\(([^)\s]+)\)', page.read_text()):
                if re.match(r'https?:|mailto:|\.\./\.\./', target): continue
                path, _, anchor = target.partition('#'); file = (page.parent / path).resolve() if path else page
                self.assertTrue(file.exists(), f'{page.name}: {target}')
                if anchor: self.assertIn(anchor, [slug(h) for h in re.findall(r'^#+ (.+)$', file.read_text(), re.M)], f'{page.name}: {target}')

    def test_versions_and_private_words(self):
        for page in PAGES:
            text = page.read_text()
            if page.name != 'CHANGELOG.md': self.assertEqual(set(re.findall(r'(?:peerless-|peerless_mcp-|download/v)(\d+\.\d+\.\d+)', text)) - {__version__}, set(), page.name)
            self.assertIsNone(re.search(r'(?i)threeai|/Users/|\bTODO\b|\bTBD\b|council', text), page.name)


if __name__ == '__main__': unittest.main()
