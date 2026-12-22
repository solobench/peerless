<picture>
  <source media="(max-width: 600px)" srcset="docs/media/banner-phone.png">
  <img src="docs/media/banner.png" width="100%" alt="Your AI says it works. Check what Git will commit.">
</picture>

# Peerless

**Run your tests on exactly what Git will commit. Then let Claude Code, Codex or Gemini review that same version.** Free, for Mac. Tests never leave your computer.

<p>
<a href="https://github.com/hcheckpoint007-coder/peerless/releases/latest"><img src="https://img.shields.io/github/v/release/hcheckpoint007-coder/peerless?label=release&color=2f6b52" alt="Latest release"></a>
<a href="docs/install.md"><img src="https://img.shields.io/badge/macOS-15%2B-2f6b52" alt="macOS 15 or later"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2f6b52" alt="MIT license"></a>
<a href="docs/privacy.md"><img src="https://img.shields.io/badge/telemetry-none-2f6b52" alt="No telemetry"></a>
</p>

<picture>
  <source media="(max-width: 600px)" srcset="docs/media/real-test-phone.gif">
  <img src="docs/media/real-test.gif" width="100%" alt="Terminal: the test passes on the file on screen. Peerless runs the same test on the staged files, and it fails. After git add it passes, and Peerless says that nobody reviewed it yet.">
</picture>

<p align="center"><sub>A real run without any AI. Waiting shortened, long output trimmed. <a href="docs/real-test.md">See all of it, or try it yourself</a>.</sub></p>

You or your assistant fixed the bug. The test is green. But nobody ran `git add` again, so the commit still gets the broken line. **`peerless test` shows that before you commit**, when a test covers it.

## Try it without installing

```sh
curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh -s demo
```

This downloads Peerless (22 MB), compares the file with its published checksum, plays a scripted example and cleans up. No account, nothing sent, nothing left behind. Or [click around in your browser](https://hcheckpoint007-coder.github.io/peerless/).

## What you get

| | | Needs an AI? |
| --- | --- | --- |
| **`peerless test`** | Runs your tests on a private copy of what you staged, without network | No |
| **`peerless review`** | Asks another assistant to look for bugs. If only one is installed, a fresh session of it reviews, without your chat | Yes, one is enough |
| **`peerless check`** | One answer: was exactly this version reviewed, and is no required test missing or failing? Works in a script or a Git hook | No |

**An approval belongs to one version.** Change the staged code, and the old review no longer counts. If something could not be sent, or nobody gave an opinion, Peerless does not call it reviewed.

It works in Terminal, and inside Claude Code, Codex and Antigravity (Google's coding tool, where Gemini runs). Restart your assistant after installing, then just ask:

> Ask Codex and Gemini to review what I staged.

## A real review

We gave the real Codex and Gemini a small sample project with one planted bug: an invitation that expires at 10 still opens at exactly 10. Both found it in 39 seconds, each without seeing the other's answer. This is what Peerless 6.0.2 printed:

```console
STOP  Changes requested
Codex and Gemini saw version A.
Staged and working files differ: invites/expiry.py. This is about what is staged.

  Confirmed (1)
  - F-03b123: The change incorrectly permits invitations at their exact deadline.
    (invites/expiry.py:5). Reported separately by OpenAI and Google
```

[The complete output and the recording](docs/real-review.md). It was one easy case, so it does not say how often a reviewer finds a bug.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh
```

**This also connects the assistants it finds.** For each one it adds the connection, a short instruction, session hooks, and permission for its review tools to run, and it lists the settings files it changed. **Only want the tests?** End the line with `sh -s no-hosts`, and your assistants stay as they are.

[Read the script](get.sh) · [What it changes](docs/install.md#what-the-installer-changes) · [Remove it](docs/install.md#remove) · [Other ways to install](docs/install.md#one-line) · [Update or roll back](docs/install.md#update-and-go-back)

You need macOS 15 or later and Git. Reviews also need one of these, signed in with a subscription. API keys are not used:

| Assistant | Sign in | Plan |
| --- | --- | --- |
| Claude Code | `claude`, then `/login` | a Claude plan that includes Claude Code |
| Codex | `codex login` | ChatGPT. Which plans include Codex is up to OpenAI |
| Gemini | `agy` | Google. Gemini runs inside Antigravity, Google's coding tool |

`peerless setup` shows which of them are installed, and `peerless setup --probe codex` asks that program whether you are signed in.

Peerless is not signed by Apple, and macOS blocks such programs when they come through a browser. So use the line above, not a browser download.

## First use

In your own Git project:

```sh
git add .
peerless test "npm test" --with node_modules
peerless review
peerless check
```

- **`--with`** adds a folder that Git ignores, such as `node_modules`. For Python: `peerless test ".venv/bin/python -m pytest" --with .venv`.
- **`--save tests`** remembers the command and makes it required. After that, `peerless test` alone repeats it.
- **`check`** exits with 0 when exactly this version was reviewed and no required test is missing or failing. With `--tests-only` it needs a passing test and no review.
- **`peerless review --author codex`** tells Peerless who wrote the code, so that the author is not its own reviewer. In Terminal it usually assumes Claude Code.
- **`peerless demo --with codex`** tries a real review on a made-up project first. It shows what would be sent and asks.
- **Nothing blocks your commits** unless you [add it to a Git hook](docs/guide.md#stop-an-unreviewed-commit). That page also explains files that are not sent to reviewers, such as `.gitignore` and lock files.

## What leaves your Mac

- **Tests, checks and status: nothing.** No account, no telemetry.
- **A review:** your question, the changed lines, related lines, some file paths and open findings go to the assistants you choose. In Terminal you see a preview and confirm it.
- **Inside an assistant, asking is your yes.** When you ask for a review there, no second question comes.
- **What it costs:** Peerless is free. A review uses the plan you already have with that provider, and that provider's rules apply. For the sample above, Peerless estimated about 2,400 tokens sent to each reviewer, answers not included. A real change can take more. [How much is sent](docs/capabilities.md#how-much-is-sent)
- **Secrets:** recognised ones are replaced, but a filter can miss things. [Exactly what is sent](docs/privacy.md)

## More you can do

| You want to | Start with |
| --- | --- |
| Settle a disagreement between two AIs | [`peerless settle`](docs/guide.md#settle-a-disagreement) turns it into one test. [See it in 55 seconds](docs/disagreement.md) |
| Let another assistant build it | [`peerless build`](docs/guide.md#let-another-assistant-build) works in a private copy and is inspected by someone else |
| Continue in another assistant | [`peerless handoff`](docs/guide.md#continue-in-another-assistant) and `peerless resume` |
| Watch it happen | [`peerless live`](docs/guide.md#watch-and-replay) opens this page on your Mac |

<a href="https://hcheckpoint007-coder.github.io/peerless/"><img src="docs/media/page.png" width="100%" alt="The Peerless page in the browser. Scripted example with simulated reviewers."></a>
<p align="center"><sub>Not a real run: a scripted example with simulated reviewers.</sub></p>

## Good to know

- **Something simpler may be enough.** `git diff --cached` shows what you staged. If you only want your own assistant to look at it, ask it.
- **Reviewed does not mean safe.** A test only covers what it tests, and AI reviewers miss bugs. Peerless covers staged changes in the opened folder. Later edits, hooks and other folders can still affect what lands.
- **Mac only for now.** There is no Windows or Linux version yet.
- **It is new.** Version 6.0.1 sometimes called a review finished when it was not. [What was wrong, and what changed](CHANGELOG.md#602) · [What was tested, and how](docs/capabilities.md)

[Get help](SUPPORT.md) · [Report a security issue privately](SECURITY.md) · [Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
