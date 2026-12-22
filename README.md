<h1 align="center">
<picture>
  <source media="(max-width: 600px)" srcset="docs/media/peerless-cover-phone.png">
  <img src="docs/media/peerless-cover.png" width="100%" alt="Peerless. Your AI wrote it. Let another one check it. Works with Claude Code, Codex and Gemini.">
</picture>
</h1>

<p align="center">
  <strong>Claude Code, Codex and Gemini review each other's work before you commit.</strong><br>
  Your tests run on exactly what you staged. You get one clear answer about that exact version.
</p>

<p align="center">
  <strong><a href="#install">Try&nbsp;the&nbsp;offline&nbsp;demo&nbsp;↓</a></strong> &nbsp; · &nbsp;
  <a href="#a-real-review">See&nbsp;a&nbsp;real&nbsp;review</a> &nbsp; · &nbsp;
  <a href="#how-it-works">How&nbsp;it&nbsp;works</a> &nbsp; · &nbsp;
  <a href="https://github.com/hcheckpoint007-coder/peerless/releases/tag/v6.0.1">Downloads</a>
</p>

[![The live workspace. Codex asks for changes and shows the line, Gemini has no objection, and the test has failed.](docs/media/page.png)](docs/guide.md#watch-and-replay)

<p align="center"><em>Codex objects, Gemini approves, the test fails. <code>peerless live</code> shows it all in one place. Offline sample, simulated reviewers.</em></p>

## Why you'll want it

- **A second opinion, not a second guess.** An assistant that checks its own code brings its own blind spots. Peerless asks a different one.
- **It checks the code you're really committing.** You fixed the bug, the tests pass, and you forgot to stage the fix. Your editor looks fine. Git still has the bug. Peerless tests Git's version.
- **No stale approvals.** Change one line and the old review is marked as old. You always know which version each reviewer saw.
- **A test settles arguments, not a vote.** When two assistants disagree, [turn the claim into one test](docs/disagreement.md) and see who is right.
- **Nobody fails quietly.** If a reviewer times out, the answer is "not finished", never a green tick.

Free and open source. Runs on your Mac, with the assistant plans you already have. No Peerless account, no telemetry.

## Install

**Try it first.** Paste this in an empty folder. It downloads Peerless (15 MB), checks the file, and plays the demo in a temporary project. Nothing is installed, and no AI account is needed.

```sh
base=https://github.com/hcheckpoint007-coder/peerless/releases/download/v6.0.1
pkg=peerless-6.0.1-macos-arm64
curl -fLO "$base/$pkg.tar.gz" &&
curl -fLO "$base/SHA256SUMS" &&
shasum -a 256 -c SHA256SUMS --ignore-missing &&
tar -xzf "$pkg.tar.gz" &&
./$pkg/peerless demo
```

This is what you'll see: the tests pass on screen, fail on the staged version, and the review follows the fix.

![Offline demo. A staged test fails, the fix passes, and the review is renewed for the corrected version.](docs/media/demo.gif)

The Git changes and test runs are real. The two reviewers in the demo are simulated. [Read the transcript](docs/walkthrough.md)

**Like it?** Install it and connect the assistants it finds on your Mac:

```sh
./peerless-6.0.1-macos-arm64/install.sh
```

Add `--no-hosts` to leave your assistants' settings alone. For macOS 15 or later on Apple silicon. [Intel Mac or your own Python](docs/install.md#which-download) · [What the installer changes](docs/install.md#what-the-installer-changes) · [Update or roll back](docs/install.md#update-and-go-back) · [Remove](docs/install.md#remove)

Peerless is not signed by Apple, so use the commands above and not the browser. They check the file for you.

## Use it by asking

Restart your assistant, then say what you want in plain words:

> Ask Codex and Gemini to review what I staged.

> Which of your findings still apply?

One assistant is enough to start: Peerless opens a fresh session of it and labels the review that way. No assistant at all? `peerless test` still [runs your tests on the staged version](docs/guide.md#test-what-is-staged). Each reviewer needs its own signed-in command-line tool. [Setup guide](docs/install.md)

## A real review

A small sample project with one planted bug: an invitation that expires at 10 still opens at exactly 10. This is what came back from the real Codex and Gemini.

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

Try a real reviewer on the same sample: `peerless demo --with codex` shows what would be sent before anything is sent. It uses your provider plan.

## How it works

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/media/peerless-flow-phone-dark.png">
  <source media="(max-width: 600px)" srcset="docs/media/peerless-flow-phone-light.png">
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/peerless-flow-dark.png">
  <img src="docs/media/peerless-flow-light.png" width="100%" alt="Staged changes feed a local test and optional AI review. Fix failures, refresh old reviews and check that both apply to the current version before committing.">
</picture>

Results belong to one exact version of your staged files. Edit something, and Peerless tells you what has to be checked again. [Every status and exit code](docs/guide.md#stop-an-unreviewed-commit)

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

## What you need, and what leaves your computer

- **Local work.** The standard offline demo, status, tests and checks send nothing to an AI provider. Peerless has no account or telemetry.
- **AI reviews.** Selected code excerpts go to the assistants you choose. In Terminal, you see the files, size, recipients and planned calls before agreeing. Asking inside an assistant authorizes that review.
- **Cost and privacy.** Reviews use your provider plan. Pricing and retention depend on the provider. Filtering can miss sensitive content. [See exactly what gets sent](docs/privacy.md).

## Limits

A passing check only covers the tests you ran. AI reviewers can miss bugs. Peerless covers staged changes in the opened folder. Later edits, hooks and changes outside that folder can affect what lands. Reviews and builds need the macOS sandbox.

[Get help](SUPPORT.md) · [Report a security issue privately](SECURITY.md) · [Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
