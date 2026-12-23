<picture>
  <source media="(max-width: 600px)" srcset="docs/media/cover-phone.svg">
  <img src="docs/media/cover.svg" width="100%" alt="Green on your screen. Broken in your commit. The same test passes on the file you see and fails on the file Git will commit. Peerless catches it.">
</picture>

<h1 align="center">Peerless</h1>

<p align="center"><b>Claude Code, Codex and Gemini check each other's work before you commit.</b></p>

<p align="center">
<a href="https://github.com/solobench/peerless/releases/latest"><img src="https://img.shields.io/github/v/release/solobench/peerless?label=release&color=2f6b52&cacheSeconds=600" alt="Latest release"></a>
<a href="docs/install.md"><img src="https://img.shields.io/badge/macOS-15%2B-2f6b52" alt="macOS 15 or later"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2f6b52" alt="MIT license"></a>
<a href="docs/privacy.md"><img src="https://img.shields.io/badge/telemetry-none-2f6b52" alt="No telemetry"></a>
</p>

**Try it now.** One minute, no account, nothing installed:

```sh
curl -fsSL https://raw.githubusercontent.com/solobench/peerless/main/get.sh | sh -s demo
```

<p align="center"><a href="#install"><b>Install</b></a> · <a href="https://solobench.github.io/peerless/">Try it in the browser</a> · <a href="#save-your-credits">Save credits</a> · <a href="#everything-it-can-do">Features</a> · <a href="#what-leaves-your-mac">Privacy</a></p>

## See it catch one

The test is green, but nobody ran `git add` again. `peerless test` shows it, as long as a test covers the bug.

<picture>
  <source media="(max-width: 600px)" srcset="docs/media/real-test-phone.gif">
  <img src="docs/media/real-test.gif" width="100%" alt="Terminal: the test passes on the file on screen. Peerless runs the same test on the staged files, and it fails. After git add it passes, and Peerless says that nobody reviewed it yet.">
</picture>

<p align="center"><sub>A real run without any AI. Waiting shortened, long output trimmed. <a href="docs/real-test.md">See all of it, or try it yourself</a>.</sub></p>

## How it works

<picture>
  <source media="(max-width: 600px)" srcset="docs/media/flow-phone.svg">
  <img src="docs/media/flow.svg" width="100%" alt="You stage a change. Your tests run on exactly that version. The relevant part goes to a fresh AI of your choice. You get one clear answer. If there is a bug, you fix it and go again.">
</picture>

Change the staged code after a review, and the old approval no longer counts. If something could not be sent, or nobody gave an opinion, Peerless does not call it reviewed.

## Save your credits

<picture>
  <source media="(max-width: 600px)" srcset="docs/media/tokens-phone.svg">
  <img src="docs/media/tokens.svg" width="100%" alt="Estimated tokens for each reviewer. One line in a large file: 24,119 for whole files, 2,832 with Peerless. Three lines in each of three files: 12,550 and 5,152. 40 lines in one file: 9,134 and 4,662.">
</picture>

- **Running tests, reading the status and watching the live page cost 0 tokens.**
- **Reviewers get the changed lines and the code that uses them,** not whole files.
- **You see the size and the model before you spend anything.** In Terminal, Peerless asks first.
- **It tells you when another round would only repeat the last one.**

The savings are biggest for small edits in large files. **For small files Peerless can send more than the files themselves,** and then it tells you. The numbers are estimates of what is sent, answers not included. [All measurements](docs/capabilities.md#how-much-is-sent)

<details>
<summary><b>More ways it saves</b></summary>

- **An everyday model by default.** The strongest one is picked when your request reads as high-impact. You can always choose yourself.
- **Shorter second rounds.** `peerless recheck` asks about the earlier problems only.
- **One test instead of more opinions.** `peerless settle` ends a disagreement with a test on your Mac.
- **Your own numbers.** `peerless savings` shows what was sent and what whole files would have been.

</details>

## Everything it can do

<picture>
  <source media="(max-width: 600px)" srcset="docs/media/features-phone.svg">
  <img src="docs/media/features.svg" width="100%" alt="Check: test exactly what is staged, one clear status, stop a bad commit, proof for each requirement, a receipt without your code. Review: one AI or several independently, check fixes, double-check a claim, settle a disagreement with a test, ask anything. Build: another AI builds in a private copy, someone else inspects it, plans, comparing solutions and pictures. Work together: switch assistants, watch live, replay.">
</picture>

<details>
<summary><b>The features with their commands</b></summary>

**Check**

| Feature | What you get | Command |
| --- | --- | --- |
| Test what is staged | Your tests on a private copy, without network | `peerless test` |
| One clear status | What is tested, reviewed and still open | `peerless status` |
| Stop a bad commit | An exit code for scripts and [your Git hook](docs/guide.md#stop-an-unreviewed-commit) | `peerless check` |
| Requirements and proof | Which proof each requirement has | `peerless trace` |
| A receipt | Shows which version was reviewed, without your code | `peerless receipt` |

**Review**

| Feature | What you get | Command |
| --- | --- | --- |
| Independent review | One or more AIs, each answers alone first | `peerless review` |
| Follow the findings | What still happens, what was fixed, what came back | `peerless findings` |
| Check a fix | Is the earlier problem really gone? | `peerless recheck` |
| Doubt a claim | Someone else checks one finding | `peerless challenge` |
| Settle a disagreement | Two AIs disagree, one test decides. [See it in 55 seconds](docs/disagreement.md) | `peerless settle` |
| Ask anything | A question about your project, answered by another AI | `peerless ask` |

**Build**

| Feature | What you get | Command |
| --- | --- | --- |
| Let another AI build | In a private copy, inspected by someone else, applied when you say so | `peerless build` |
| Plan first | A plan that is reviewed and approved word for word | `peerless plan` |
| Compare solutions | The same tests on each alternative | `peerless compare` |
| Compare pictures | Which regions of two screenshots or film frames changed | `peerless visual` |

**Work together**

| Feature | What you get | Command |
| --- | --- | --- |
| Switch assistants | Continue in another one, with open findings and the next step | `peerless handoff` |
| Pick up later | Resume a task where it stopped | `peerless resume` |
| Watch it live | A private page on your Mac | `peerless live` |
| Play it back | See what happened, step by step | `peerless replay` |

</details>

[Read the guide](docs/guide.md), or run `peerless help --all` for every command.

<a href="https://solobench.github.io/peerless/"><img src="docs/media/page.png" width="100%" alt="The Peerless page in the browser. Scripted example with simulated reviewers."></a>
<p align="center"><sub>The live page. This is a scripted example with simulated reviewers. <a href="https://solobench.github.io/peerless/">Click around in it</a>.</sub></p>

## A real review

We gave the real Codex and Gemini a small sample project with one planted bug: an invitation that expires at 10 still opens at exactly 10. **Both found it in 39 seconds**, each without seeing the other's answer. This is what Peerless 6.0.2 printed:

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
curl -fsSL https://raw.githubusercontent.com/solobench/peerless/main/get.sh | sh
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

**In your assistant:** restart it after installing, then just ask:

> Ask Codex and Gemini to review what I staged.

**In Terminal,** inside your own Git project:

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

## Good to know

- **Something simpler may be enough.** `git diff --cached` shows what you staged. If you only want your own assistant to look at it, ask it.
- **Reviewed does not mean safe.** A test only covers what it tests, and AI reviewers miss bugs. Peerless covers staged changes in the opened folder. Later edits, hooks and other folders can still affect what lands.
- **Mac only for now.** There is no Windows or Linux version yet.
- **It is new.** Version 6.0.1 sometimes called a review finished when it was not. [What was wrong, and what changed](CHANGELOG.md#602) · [What was tested, and how](docs/capabilities.md)

[Get help](SUPPORT.md) · [Report a security issue privately](SECURITY.md) · [Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
