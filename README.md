<h1 align="center"><img src="docs/media/peerless-cover.png" width="100%" alt="Peerless: review what Git will commit. Works with Claude Code, Codex and Antigravity."></h1>

<p align="center">
  <strong><a href="#install">Try&nbsp;the&nbsp;offline&nbsp;demo ↓</a></strong> &nbsp; · &nbsp;
  <a href="#how-it-works">How&nbsp;it&nbsp;works</a> &nbsp; · &nbsp;
  <a href="#live-workspace">Workspace</a> &nbsp; · &nbsp;
  <a href="https://github.com/hcheckpoint007-coder/peerless/releases/tag/v6.0.0">Downloads</a>
</p>

## Your tests passed. Did you stage the fix?

You staged a file, spotted a bug and fixed it. The tests pass in your editor. **Git still has the bug.**

**Peerless runs your tests on the staged code.** Ask Claude Code, Codex or Gemini for a second opinion and Peerless remembers exactly which version each one saw.

**Try it here.** An invitation expires at 10. At exactly 10, will the code you're about to commit let someone in?

| Where you look | The rule |
| --- | --- |
| Your editor | `now < expiry` |
| Staged for commit | `now <= expiry` |

<details>
<summary><strong>Reveal the answer and watch the demo</strong></summary>

**Yes.** The staged rule accepts equality. The correction is still sitting in your editor. Here's what the same test reports on the two copies.

```console
PASSED  deadline  on the working files, 0.07 s
FAILED  deadline  on the staged files, 0.07 s
```

Stage the intended fix and rerun the test. The test now passes, but the reviewers saw the previous version. Ask them to check the new one.

![Offline demo. A staged test fails, the fix passes, and the review is renewed for the corrected version.](docs/media/demo.gif)

The Git changes and test runs are real. The two reviewers in this demo are simulated. [Read the full transcript](docs/walkthrough.md)

</details>

## How it works

Run a test locally, request a review, or do both. Peerless keeps the results tied to the files you staged in this folder.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/peerless-flow-dark.png">
  <img src="docs/media/peerless-flow-light.png" width="100%" alt="Staged changes feed a local test and optional AI review. Fix failures, refresh old reviews and check that both apply to the current version before committing.">
</picture>

Three common outcomes are shown above. If a reviewer times out or a required check is missing, the result stays incomplete. [See every status and exit code](docs/guide.md#stop-an-unreviewed-commit)

<details>
<summary><strong>What happens when I edit a fix tomorrow?</strong></summary>

In the [offline example](docs/walkthrough.md), B and C are consecutive versions of the staged files. Peerless can tell you why a passing test still leaves a review open.

```console
$ peerless status
  OLD  Latest change needs review
  SIMULATED REVIEWERS, offline example
  deadline passed on staged version C. Codex and Gemini saw version B.
```

Run `peerless review` for a fresh review. To revisit just the earlier findings, use `peerless recheck`. A focused recheck leaves the full review separate.

</details>

## Install

**Try before installing.** The offline demo runs in a temporary project. No AI account, administrator access or assistant setup required.

The main download targets **macOS 15+ on Apple silicon**. Peerless is not Apple-signed. Use the documented Terminal download and verify the checksum before extracting. [Intel Mac and Python options](docs/install.md#which-download)

**1. Download and verify** in an empty directory.

```sh
base=https://github.com/hcheckpoint007-coder/peerless/releases/download/v6.0.0
pkg=peerless-6.0.0-macos-arm64
curl -fLO "$base/$pkg.tar.gz" &&
curl -fLO "$base/SHA256SUMS" &&
shasum -a 256 -c SHA256SUMS --ignore-missing &&
tar -xzf "$pkg.tar.gz"
```

**2. Run the offline demo** after the archive passes verification.

```sh
./peerless-6.0.0-macos-arm64/peerless demo
```

**3. Keep it if it's useful.** This installs the command without changing assistant settings.

```sh
./peerless-6.0.0-macos-arm64/install.sh --no-hosts
```

From a Git project with staged changes, inspect the current version. This command doesn't run tests.

```sh
~/.peerless/bin/peerless status
```

[Connect assistants](docs/install.md#what-the-installer-changes) · [Update or roll back](docs/install.md#update-and-go-back) · [Disconnect or remove](docs/install.md#remove)

## Use it from your assistant

To connect the assistants the installer finds, run the included `install.sh` without `--no-hosts`. Restart the assistant and follow the [setup guide](docs/install.md). Each reviewer needs its own signed-in command-line tool.

> Review only what I staged.

| Your setup | What to try |
| --- | --- |
| No assistant | [Run your own test](docs/guide.md#test-what-is-staged) on a private copy of the staged files. |
| One assistant | Ask for a fresh review. Peerless labels a new session of the same assistant. |
| Multiple assistants | Ask Codex and Gemini to review the same change. [Turn a disagreement into a test](docs/guide.md#settle-a-disagreement). |

<details>
<summary><strong>Read a real Codex and Gemini review</strong> · sample project</summary>

The published sample includes this result from real reviewers.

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

After staging the fix, ask “Which of your findings still apply?” To try a real review on the example first, `peerless demo --with codex` previews what it would send. It uses your provider plan.

</details>

## Live workspace

Run `peerless live` to see the exact line under review, each assistant's response and the checks still missing. Use `peerless replay` to revisit the decision locally.

[![Peerless live workspace showing an invitation deadline change, two simulated reviewers and a failing check.](docs/media/page.png)](docs/guide.md#watch-and-replay)

*Offline sample with simulated reviewers. [Explore the workspace](docs/guide.md#watch-and-replay)*

## When you want more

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
