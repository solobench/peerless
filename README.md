# Peerless

**Did anyone review the code you're about to commit?**

Check your staged changes, ask another coding assistant for a second opinion, and pick up unfinished reviews where you left off.

![A staged bug is found, fixed, and shown as not reviewed again until both reviewers have seen the fix](docs/media/demo.gif)

**[See the sample review](docs/walkthrough.md)** · **[Install Peerless](#install)**

After `git add` you can keep editing. Your tests then run on the file on screen, but the commit takes the one you added. Peerless looks at the one in the commit.

```console
$ peerless status
OLD  Latest change needs review
deadline passed on staged version C.
Codex and Gemini saw version B.
Changed since the last review:
invites/expiry.py

Next  peerless review
      preview the new version, ask again
```

Peerless calls the versions it has seen A, B, C and so on. Here the reviewers saw B, and C is staged. This comes from the offline example, where the reviewers are simulated.

## Install

For macOS 15 or later on Apple silicon. No administrator rights. Local checks need nothing else. For reviews you also need an assistant, see below.

```sh
curl -fLO https://github.com/hcheckpoint007-coder/peerless/releases/download/v6.0.0/peerless-6.0.0-macos-arm64.tar.gz
curl -fLO https://github.com/hcheckpoint007-coder/peerless/releases/download/v6.0.0/SHA256SUMS
shasum -a 256 -c SHA256SUMS --ignore-missing
tar -xzf peerless-6.0.0-macos-arm64.tar.gz
```

Try it before you install anything. The example is offline and needs no account:

```sh
./peerless-6.0.0-macos-arm64/peerless demo
```

Then install it and look at your own staged files. This is still local:

```sh
./peerless-6.0.0-macos-arm64/install.sh
```

```sh
~/.peerless/bin/peerless status
```

The installer adds Peerless to the assistants it finds and leaves the rest of their settings as they are. `install.sh --no-hosts` changes no assistant. [Other ways to install, Intel, each assistant, updating and removing](docs/install.md)

## What you need, and what leaves your computer

| | Account | What is sent |
| --- | --- | --- |
| `demo`, `status`, `check`, `test`, `findings` | none | nothing |
| `review`, and everything else that asks an assistant | at least one of Codex, Claude Code or Antigravity (Google's app for Gemini). Its command line program has to be installed and signed in | excerpts of the files in that change, to the assistants you name |

In a terminal you see the files, the size, who gets it and the number of calls first, and nothing goes out until you agree. In an assistant, asking for the review is that agreement. Likely secrets are removed first, and credential files are never read. That detection can miss things, and what a provider keeps is up to the provider. Reviews count against the plan you already have with that assistant. Peerless costs nothing and shows the size of each request, but not a price, because it does not know your plan. Peerless has no server and collects nothing. [Privacy in detail](docs/privacy.md)

## Use it from your assistant

Say it in Claude Code, Codex or Antigravity:

> Review only what I staged.

This one is not simulated. Codex and Gemini gave this answer on the small sample project:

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

Fix it, stage it, and ask *"Which of your findings still apply?"* Peerless keeps the answers with the version they were about. A fix is not "reviewed" because an older version was.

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

If you want one opinion on one change, ask the assistant you have, or use its own review command. Peerless is worth keeping when you edit **after** the review, stage only part of your work, or move between assistants. Then the question is not "was this reviewed" but "was this version reviewed".

**Only one assistant?** Local checks work fully. A review then comes from a fresh session of the same assistant and is labelled that way. It is weaker than a second opinion from a different one.

**First real review?** `peerless demo --with codex` sends the small sample project instead of your code, after showing you what it sends.

## Limits

- A review can miss bugs. "Reviewed and checked" means the named reviewers saw this version and your own check passed. It does not mean the code is safe.
- It covers staged changes in the folder you opened. Commit hooks, later edits and other folders can still change the commit.
- The reviewers' isolation uses the macOS sandbox, so reviews and builds need a Mac. The download is not signed by Apple.

[Questions and problems](SUPPORT.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [MIT licence](LICENSE)
