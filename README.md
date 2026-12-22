<a href="https://hcheckpoint007-coder.github.io/peerless/"><picture>
  <source media="(max-width: 600px)" srcset="docs/media/hero-phone.png">
  <img src="docs/media/hero.png" width="100%" alt="Your AI wrote it. Let another one check it. Below it, the Peerless workspace: Codex and Gemini answer Claude, and the review asks for changes. Scripted example with simulated reviewers.">
</picture></a>

**Peerless is a free command-line tool for Mac that also plugs into your coding assistants.** Your assistant says it tested the code? Peerless runs your tests on exactly what Git will commit, and has a second AI look at it: Claude Code, Codex or Gemini.

```sh
curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh -s demo
```

This downloads Peerless, checks the file, plays a scripted demo and cleans up. It installs nothing, needs no account and sends nothing. **[Or click around in the workspace in your browser](https://hcheckpoint007-coder.github.io/peerless/)** · [Install](#install)

## A real review

The real Codex and Gemini got a small sample project with one planted bug: an invitation that expires at 10 still opens at exactly 10. This is what came back, recorded with version 6.0.0.

```console
STOP  Changes requested
deadline failed on staged version A.
Codex and Gemini saw version A.
Staged and working files differ:
invites/expiry.py. This is about
what is staged.

  - F-c90b3c: The inclusive comparison
    violates the deadline requirement.
    (invites/expiry.py:5)
  - deadline fails on version A

Next  Fix the failing check, stage the
      fix, then: peerless test
```

One sample does not say how often a reviewer finds a bug. `peerless demo --with codex` runs the same sample with your own Codex, and shows what would be sent first.

## One character got through

You fixed the bug in your editor and forgot to `git add` it. Your test passed on the fixed file. Git still had the old line.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/media/story-phone-dark.gif">
  <source media="(max-width: 600px)" srcset="docs/media/story-phone-light.gif">
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/story-dark.gif">
  <img src="docs/media/story-light.gif" width="100%" alt="On your screen the code says now is less than expiry and your test passes. Git still has less than or equal, and the same test fails. Codex objects, Gemini misses it, and Peerless says stop. You stage the fix, both look again, and the change is reviewed and checked. Example with simulated reviewers.">
</picture>

## Why you'll want it

- **Your tests, on Git's version.** Not on the file in your editor, and not on your assistant's word. This works with no AI at all.
- **A second opinion.** An assistant that checks its own code brings its own blind spots. Peerless asks a different one. If you have only one, a fresh session of it reviews, and Peerless says so.
- **Proof first.** Problems that a failing test shows, or that two companies' AIs reported separately, come before the ones only one reviewer named.
- **No old approvals.** Change the staged code and the earlier review no longer counts.

## Only the lines that matter

Every token you send counts against your plan. Peerless picks the changed lines and the code that uses what changed, and leaves the rest at home. Before anything goes out you see which assistant and model were picked, why, and how large it is.

| Staged change in this repository | Changed files in full | What each reviewer gets |
| --- | --- | --- |
| one line in a large file | 24,119 | 2,832 |
| three lines in each of three files | 12,550 | 5,152 |
| 40 lines in one file | 9,134 | 4,662 |
| a file and its test | 4,163 | 5,095 |
| one line in a page of text | 2,541 | 2,725 |
| a new file of 24 lines | 114 | 2,576 |

Estimated tokens, one for every three bytes, with about 2,200 for the instructions included. A few tokens differ from run to run. **For small files Peerless sends more than the files themselves.** The gain comes with large ones. Fewer tokens is not proof of an equally good review. Peerless names the linked files it left out, and [33 test cases](tests/test_selection.py) check that the line a change breaks in another file still reaches the reviewer. Measure it yourself with [`tools/measure_tokens.py`](tools/measure_tokens.py), and see your own numbers with `peerless savings`.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh
```

This installs Peerless for you and **connects the assistants it finds**. For each one it adds the connection, a short instruction, session hooks, and permission for its review tools to run. It lists the settings files it changed. To leave your assistants alone, end the line with `sh -s no-hosts`. [Read the script first](get.sh) if you like.

Then restart your assistant and say:

> Ask Codex and Gemini to review what I staged.

**You need** macOS 15 or later and Git. For reviews, at least one of Claude Code, Codex or Antigravity, signed in. Antigravity is Google's command-line tool, and Gemini runs inside it. Peerless is not signed by Apple, so use the line above and not a browser download.

[Every way to install](docs/install.md#one-line) · [What the installer changes](docs/install.md#what-the-installer-changes) · [Update or roll back](docs/install.md#update-and-go-back) · [Remove](docs/install.md#remove)

## More you can do

| You want to | Start with |
| --- | --- |
| Stop a commit that nobody reviewed | [`peerless check`](docs/guide.md#stop-an-unreviewed-commit), an exit code for a hook or script |
| Settle a disagreement | [`peerless settle`](docs/guide.md#settle-a-disagreement) turns it into one test. [See it in 55 seconds](docs/disagreement.md) |
| Let another assistant build it | [`peerless build`](docs/guide.md#let-another-assistant-build) works in a private copy and is inspected by someone else |
| Continue in another assistant | [`peerless handoff`](docs/guide.md#continue-in-another-assistant) and `peerless resume` |
| Watch it happen | [`peerless live`](docs/guide.md#watch-and-replay) opens a local page |

`peerless help` lists everything. [What was tested, and how](docs/capabilities.md)

## When something simpler is enough

For a quick look at your staged diff, use `git diff --cached`. Peerless helps when you want to **run checks against that diff**, know whether a review still applies, or hand work to another assistant.

## What leaves your Mac

- **Nothing, for local work.** Status, tests, checks, findings, savings and the demo send nothing. Peerless has no account and no telemetry.
- **For a review:** your question, the changed lines, related lines, some file paths and open findings, to the assistants you choose. In Terminal you see a preview and confirm it. Inside an assistant, asking for a review is your yes, and no second question comes.
- **Cost and privacy.** Reviews use the plan you already have with each provider, and their rules apply. Recognised secrets are replaced, but a filter can miss things. [Exactly what is sent](docs/privacy.md)

## Limits

A passing check only covers the tests you ran. AI reviewers can miss bugs, and "reviewed" does not mean safe. Peerless covers staged changes in the opened folder; later edits, hooks and other folders can still affect what lands. Reviews and builds need the macOS sandbox, so there is no Windows or Linux version of them.

[Get help](SUPPORT.md) · [Report a security issue privately](SECURITY.md) · [Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
