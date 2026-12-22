<a href="https://hcheckpoint007-coder.github.io/peerless/"><picture>
  <source media="(max-width: 600px)" srcset="docs/media/hero-phone.png">
  <img src="docs/media/hero.png" width="100%" alt="Your AI wrote it. Let another one check it. Below it, the Peerless workspace: Codex and Gemini answer Claude, and the review asks for changes.">
</picture></a>

Peerless gets Claude Code, Codex and Gemini to review each other's work before you commit, and runs your tests on exactly what you staged.

```sh
curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh -s demo
```

This plays the offline demo on your Mac. It installs nothing and needs no account. **[Or click around in the workspace in your browser](https://hcheckpoint007-coder.github.io/peerless/)**

<p align="center"><em>The workspace with a scripted example. <code>peerless live</code> opens it on your own project.</em></p>

## One character got through

You fixed it on screen, and the test passed. Git still had the old line.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/media/story-phone-dark.gif">
  <source media="(max-width: 600px)" srcset="docs/media/story-phone-light.gif">
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/story-dark.gif">
  <img src="docs/media/story-light.gif" width="100%" alt="On your screen the code says now is less than expiry and your test passes. Git still has less than or equal, and the same test fails. Codex objects, Gemini misses it, and Peerless says stop. You stage the fix, both look again, and the change is reviewed and checked. Example with simulated reviewers.">
</picture>

## Why you'll want it

**The one who wrote it won't see it.** An assistant that checks its own code brings its own blind spots. Peerless asks a different one.

**Your screen is not what Git commits.** Peerless runs your tests on Git's version, not on the one in your editor.

**An approval belongs to one version.** Change a line and the old review stops counting. You always see which version each reviewer looked at.

**A test ends the argument.** When two assistants disagree, [the claim becomes one test](docs/disagreement.md), and you see who was right.

**Nobody fails quietly.** If a reviewer times out, the answer is "not finished", never a green tick.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/hcheckpoint007-coder/peerless/main/get.sh | sh
```

This downloads the release, compares it with its published sum before anything runs, installs it for you and connects the assistants it finds. No administrator password. [Read the script first](get.sh) if you like.

Then restart your assistant and say:

> Ask Codex and Gemini to review what I staged.

You need macOS 15 or later. For reviews, at least one of Claude Code, Codex or Antigravity, signed in. Peerless has no account and no telemetry, and uses the assistant plans you already have.

[Install without touching my assistants' settings](docs/install.md#one-line) · [What the installer changes](docs/install.md#what-the-installer-changes) · [Update or roll back](docs/install.md#update-and-go-back) · [Remove](docs/install.md#remove)

## A real review

The real Codex and Gemini got a small sample project with one planted bug: an invitation that expires at 10 still opens at exactly 10. This is what came back.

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

`peerless demo --with codex` runs the same sample with a real reviewer. It shows what would be sent before anything is sent, and uses your provider plan.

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
