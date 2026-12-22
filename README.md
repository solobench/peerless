<a href="https://hcheckpoint007-coder.github.io/peerless/"><picture>
  <source media="(max-width: 600px)" srcset="docs/media/hero-phone.png">
  <img src="docs/media/hero.png" width="100%" alt="Your AI says it works. Check what Git will commit. Below it, the Peerless workspace: Codex and Gemini answer Claude, and the review asks for changes. Scripted example with simulated reviewers.">
</picture></a>

# Peerless

**Run your tests on exactly what Git will commit. Then let another AI review it.** A free command-line tool for Mac that also plugs into Claude Code, Codex and Antigravity (Gemini).

AI-written code is often almost right. Your assistant says the tests pass, and they do, on the files on your screen. What you staged can still be different.

```sh
curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh -s demo
```

This downloads Peerless (22 MB), checks the file, plays a scripted demo and cleans up. It installs nothing, needs no account and sends nothing. **[Or click around in the workspace in your browser](https://hcheckpoint007-coder.github.io/peerless/)** · [Install](#install)

The picture above shows a scripted example with simulated reviewers.

## One character got through

You fixed the bug in your editor and forgot to `git add` it. Your test passed on the fixed file. Git still had the old line.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/media/story-phone-dark.gif">
  <source media="(max-width: 600px)" srcset="docs/media/story-phone-light.gif">
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/story-dark.gif">
  <img src="docs/media/story-light.gif" width="100%" alt="On your screen the code says now is less than expiry and your test passes. Git still has less than or equal, and the same test fails. Codex objects, Gemini misses it, and Peerless says stop. You stage the fix, both look again, and the change is reviewed and checked. Example with simulated reviewers.">
</picture>

## What it does

- **Tests what you staged.** `peerless test "npm test"` runs your command on a private copy of the staged files, without network. This works with no AI at all.
- **Asks for a second opinion.** An assistant that checks its own code brings its own blind spots, so Peerless asks a different one. **One assistant is enough:** then a fresh session of it reviews, without your chat, and Peerless says so.
- **Keeps approvals honest.** A result counts for one exact version. Change the staged code and the earlier review no longer counts. A review where something could not be sent, or where nobody gave an opinion, is not finished.
- **Puts the strongest evidence first.** Problems that a failing test shows, or that two companies' AIs reported separately, come before the ones only one reviewer named.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh
```

This installs Peerless for you and **connects the assistants it finds**. For each one it adds the connection, a short instruction, session hooks, and permission for its review tools to run. It lists the settings files it changed. To leave your assistants alone, end the line with `sh -s no-hosts`. [Read the script first](get.sh) if you like.

**You need** macOS 15 or later and Git. That is all for tests. For reviews you also need one of these, signed in with a subscription. API keys are not used:

| Assistant | Sign in | Plan |
| --- | --- | --- |
| Claude Code | `claude`, then `/login` | a Claude plan that includes Claude Code |
| Codex | `codex login` | ChatGPT. Which plans include Codex is up to OpenAI |
| Gemini | `agy` | Google. Gemini runs inside Antigravity, Google's coding tool |

`peerless setup` shows which of them are installed. `peerless setup --probe codex` asks that program whether you are signed in. Peerless is not signed by Apple, so use the line above and not a browser download.

[Every way to install](docs/install.md#one-line) · [What the installer changes](docs/install.md#what-the-installer-changes) · [Update or roll back](docs/install.md#update-and-go-back) · [Remove](docs/install.md#remove)

## First use

In your own Git project:

```sh
git add .
peerless test "npm test" --with node_modules
peerless review
peerless check
```

The test runs on a private copy of what you staged. Folders that Git ignores, such as `node_modules`, are only there when you add them with `--with`. For Python that is `peerless test ".venv/bin/python -m pytest" --with .venv`. Add `--save tests` once it works, and `peerless test` alone repeats it.

`review` shows the files, the size and who gets them, and asks before it sends anything. `check` exits with 0 only when exactly this version was reviewed and your tests pass on it. No assistant? `peerless check --tests-only` needs only the tests. Some files, such as `.gitignore` and lock files, are not sent to reviewers unless you allow it. [What to do then](docs/guide.md#stop-an-unreviewed-commit).

Or restart your assistant and say:

> Ask Codex and Gemini to review what I staged.

## A real review

The real Codex and Gemini got a small sample project with one planted bug: an invitation that expires at 10 still opens at exactly 10. Both found it, each without seeing the other's answer. The run took 39 seconds, with version 6.0.2. Only the line breaks are changed here.

```console
STOP  Changes requested
Codex and Gemini saw version A.
Staged and working files differ:
invites/expiry.py. This is about
what is staged.

  Confirmed (1)
  - F-03b123: The change
    incorrectly permits
    invitations at their exact
    deadline.
    (invites/expiry.py:5).
    Reported separately by
    OpenAI and Google
```

[The complete output and the recording](docs/real-review.md). One sample does not say how often a reviewer finds a bug. `peerless demo --with codex` runs the same sample with your own Codex, and shows what would be sent first.

## More you can do

| You want to | Start with |
| --- | --- |
| Stop a commit that nobody reviewed | [`peerless check`](docs/guide.md#stop-an-unreviewed-commit), an exit code for a hook or script |
| Settle a disagreement | [`peerless settle`](docs/guide.md#settle-a-disagreement) turns it into one test. [See it in 55 seconds](docs/disagreement.md) |
| Let another assistant build it | [`peerless build`](docs/guide.md#let-another-assistant-build) works in a private copy and is inspected by someone else |
| Continue in another assistant | [`peerless handoff`](docs/guide.md#continue-in-another-assistant) and `peerless resume` |
| Watch it happen | [`peerless live`](docs/guide.md#watch-and-replay) opens a local page |

`peerless help` lists the commands you need most. [What was tested, and how](docs/capabilities.md)

## When something simpler is enough

`git diff --cached` shows what you staged. If you only want your own assistant to look at it, ask it. Peerless helps when you want to **run tests on that version**, ask someone who did not write it, or know later whether the review still applies.

## What leaves your Mac

- **Nothing, for local work.** Status, tests, checks, findings, savings and the plain demo send nothing. Peerless has no account and no telemetry.
- **For a review:** your question, the changed lines, related lines, some file paths and open findings, to the assistants you choose. In Terminal you see a preview and confirm it. Inside an assistant, asking for a review is your yes, and no second question comes.
- **Cost and privacy.** Reviews use the plan you already have with each provider, and their rules apply. Recognised secrets are replaced, but a filter can miss things. [Exactly what is sent](docs/privacy.md) · [How much is sent](docs/capabilities.md#how-much-is-sent)

## Limits

A passing test only covers what it tests. AI reviewers can miss bugs, and "reviewed" does not mean safe. Peerless covers staged changes in the opened folder; later edits, hooks and other folders can still affect what lands. There is no Windows or Linux version yet.

Peerless is new, and 6.0.1 sometimes called a review finished when it was not. [What was wrong, and what changed](CHANGELOG.md#602)

[Get help](SUPPORT.md) · [Report a security issue privately](SECURITY.md) · [Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
