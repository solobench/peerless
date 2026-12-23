# Peerless

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/media/cover-phone-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/media/cover-phone.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/cover-dark.svg">
  <img src="docs/media/cover.svg" width="100%" alt="Stop being the messenger. Now you run back and forth between Claude, Codex and Gemini. With Peerless you ask Claude, and Claude asks Codex and Gemini.">
</picture>

**Claude Code, Codex and Gemini check each other's work, so you stop copying answers between them.** Stay in the one you like and say:

> Ask Codex and Gemini if this is right, and let them discuss it.

```text
Codex
  No. A guest can still get in exactly at the deadline. Use < instead of <=.
    invites/expiry.py:5  return now <= expiry

Gemini
  Yes. It compares the time with the deadline, so old links stop working.

Codex, disagrees
  Look at the equals sign. At the exact deadline the link still opens.

Gemini, agrees
  I missed that. Codex is right.
```

That is the demo, with simulated answers. Play it yourself, no account, nothing installed:

```sh
curl -fsSL https://raw.githubusercontent.com/solobench/peerless/main/get.sh | sh -s demo
```

**[Install](#install)** or [try it in the browser](https://solobench.github.io/peerless/). Free, for Mac.

## What happens when you ask

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/media/flow-phone-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/media/flow-phone.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/flow-dark.svg">
  <img src="docs/media/flow.svg" width="100%" alt="You ask. A small note is sent: the changed lines, not whole files. Each AI answers alone. If they disagree, each checks the other's points. You get one answer.">
</picture>

You can also [just ask, without a review](docs/guide.md#ask-discuss-or-have-files-read), [hand a task to another AI](docs/guide.md#continue-in-another-assistant), [let one build and another inspect](docs/guide.md#let-another-assistant-build), [settle a disagreement with a test](docs/disagreement.md), and [watch it live](docs/guide.md#watch-and-replay). `peerless help --all` lists everything.

## What it does to your tokens

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/media/tokens-phone-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/media/tokens-phone.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/tokens-dark.svg">
  <img src="docs/media/tokens.svg" width="100%" alt="Estimated tokens each AI gets, whole files against Peerless. One line in a large file: 24,119 and 2,832. Three lines in each of three files: 12,550 and 5,152. 40 lines in one file: 9,134 and 4,662. A new file of 24 lines: 114 and 2,576.">
</picture>

**Long files? Let another AI read them.** Say "let Codex read these logs and tell me what failed". Your AI gets a short answer with the exact lines and never loads the files. In a real test with one made-up handbook, about 19,325 of 19,401 tokens stayed out of Claude. Codex used 17,711 of its own to read it, so this moves work to another plan. It does not make the total much smaller.

The chart is about reviews. A second opinion always costs something. Peerless keeps it small when the files are big, and says so when it is not worth it. In Terminal you see the size before anything is sent. `peerless savings` shows your own numbers. [How we measured](docs/capabilities.md#how-much-is-sent)

## A real run

The real Codex and Gemini looked at a small project with one planted bug. Both found it, in 39 seconds, without seeing each other's answer. The files were tiny, so this run saved no tokens.

```console
STOP  Changes requested
Codex and Gemini saw version A.
Staged and working files differ: invites/expiry.py. This is about what is staged.

  Confirmed (1)
  - F-03b123: The change incorrectly permits invitations at their exact deadline.
    (invites/expiry.py:5). Reported separately by OpenAI and Google
```

[The complete output and the recording](docs/real-review.md). One easy case does not show how often a reviewer finds a bug.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/solobench/peerless/main/get.sh | sh
```

You need macOS 15 or later, Git, and Claude Code, Codex or Gemini (through Antigravity), signed in with your own plan. API keys are not used.

**This changes settings of the assistants it finds:** a connection, a short instruction, session hooks, and permission for its review tools. It lists every file it changed. To leave them alone, end the line with `sh -s no-hosts`. [What it changes, updating and removing](docs/install.md)

Peerless is not signed by Apple, so use this line, not a browser download. [Read the script](get.sh) first if you like. Then restart your assistant and ask.

## What leaves your Mac

Nothing, until you ask. Then your question, the changed lines, related lines, some file paths and open findings go to the AIs you choose. Inside an assistant, asking is your yes. Recognised secrets are replaced, but a filter can miss things. No account, no telemetry. [Exactly what is sent](docs/privacy.md)

## Good to know

- **Reviewed does not mean safe.** AI reviewers miss bugs.
- **It looks at changes you staged in Git,** in the folder you opened. It can also [run your tests on them](docs/guide.md#test-what-is-staged), without any AI.
- **It is new, and Mac only.** Version 6.0.1 sometimes called a review finished when it was not. [What changed](CHANGELOG.md#602) · [What was tested](docs/capabilities.md)

[Guide](docs/guide.md) · [Help](SUPPORT.md) · [Security](SECURITY.md) · [Contribute](CONTRIBUTING.md) · [MIT license](LICENSE)
