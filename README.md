<picture>
  <source media="(max-width: 600px)" srcset="docs/media/cover-phone.svg">
  <img src="docs/media/cover.svg" width="100%" alt="Your AIs can finally talk. And use fewer tokens. An example conversation: you ask Claude to have Codex and Gemini check something, both find the same bug, Claude fixes it, Codex confirms. One change in a large file takes 2,832 tokens instead of 24,119.">
</picture>

<h1 align="center">Peerless</h1>

<p align="center"><b>One place where Claude Code, Codex and Gemini talk to each other.</b><br>
They ask, check and hand over work, and they read only the code that matters.</p>

<p align="center">
<a href="https://github.com/solobench/peerless/releases/latest"><img src="https://img.shields.io/github/v/release/solobench/peerless?label=release&color=2f6b52&cacheSeconds=600" alt="Latest release"></a>
<a href="docs/install.md"><img src="https://img.shields.io/badge/macOS-15%2B-2f6b52" alt="macOS 15 or later"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2f6b52" alt="MIT license"></a>
<a href="docs/privacy.md"><img src="https://img.shields.io/badge/telemetry-none-2f6b52" alt="No telemetry"></a>
</p>

**See it in one minute.** No account, nothing installed. It is a scripted example, so it uses no tokens:

```sh
curl -fsSL https://raw.githubusercontent.com/solobench/peerless/main/get.sh | sh -s demo
```

<p align="center"><a href="#install"><b>Install</b></a> · <a href="https://solobench.github.io/peerless/">Try it in the browser</a> · <a href="#fewer-tokens">Fewer tokens</a> · <a href="#what-you-can-do">Features</a> · <a href="#what-leaves-your-mac">Privacy</a></p>

## Why

You use more than one AI. They can't see each other, so **you** are the messenger: copy the code, explain it again, carry the answer back. Every round, each AI reads the same files again, and your limit runs out sooner.

With Peerless you stay in the AI you like and say:

> Ask Codex and Gemini what they think of this.

Peerless picks the code that matters, asks them, and brings back one answer.

## How it works

<picture>
  <source media="(max-width: 600px)" srcset="docs/media/flow-phone.svg">
  <img src="docs/media/flow.svg" width="100%" alt="You ask one AI. Peerless sends only the code that matters to the others. Each answers alone first. When they disagree, they check each other. You get one answer. Then fix it and ask again, or hand the work to another AI.">
</picture>

## Fewer tokens

<picture>
  <source media="(max-width: 600px)" srcset="docs/media/tokens-phone.svg">
  <img src="docs/media/tokens.svg" width="100%" alt="Estimated tokens for each reviewer. One line in a large file: 24,119 for whole files, 2,832 with Peerless. Three lines in each of three files: 12,550 and 5,152. 40 lines in one file: 9,134 and 4,662.">
</picture>

- **Only the code that matters is sent:** the changed lines and what uses them.
- **You see the size first.** In Terminal, Peerless shows the model and the tokens, then asks.
- **The next round is only about what is still open.**
- **It tells you when asking again would only repeat the last answer.**
- **No new explanation when you switch AI.** `peerless handoff` passes on the open problems and the next step.

The savings are biggest for small edits in large files. **For small files Peerless can send more than the files themselves,** and then it tells you. The numbers are estimates of what is sent, answers not included. [All measurements](docs/capabilities.md#how-much-is-sent)

<details>
<summary><b>More ways it saves</b></summary>

- **An everyday model by default.** The strongest one is picked when your request reads as high-impact. You can always choose yourself.
- **Shorter second rounds.** `peerless recheck` asks about the earlier problems only.
- **One test instead of more opinions.** `peerless settle` ends a disagreement with a test on your Mac.
- **Your own numbers.** `peerless savings` shows what was sent and what whole files would have been.

</details>

## What you can do

<picture>
  <source media="(max-width: 600px)" srcset="docs/media/features-phone.svg">
  <img src="docs/media/features.svg" width="100%" alt="Talk: ask another AI or two at once, each answers alone first, they check each other, a test decides. Save tokens: only the code that matters, size shown first, short second rounds, see your savings. Work as a team: hand over, build and inspect, plan, compare. Stay in control: watch live, replay, run tests, undo.">
</picture>

<details>
<summary><b>The commands</b></summary>

| | What you can do | In Terminal |
| --- | --- | --- |
| **Talk** | Ask another AI about your project | `peerless ask` |
| | Have your change reviewed by one or more AIs | `peerless review` |
| | Ask if an earlier problem is really gone | `peerless recheck` |
| | Have one claim checked by someone else | `peerless challenge` |
| | Let a test decide when two AIs disagree. [See it in 55 seconds](docs/disagreement.md) | `peerless settle` |
| **Save tokens** | See the size and the model before you send | `peerless preview` |
| | Compare ways to ask before you spend anything | `peerless options` |
| | See what was sent, compared with whole files | `peerless savings` |
| | Set your own limits | `peerless allowance` |
| **Work as a team** | Continue in another AI, with the open problems and the next step | `peerless handoff` |
| | Pick up a task where it stopped | `peerless resume` |
| | Let one AI build in a private copy and another inspect it | `peerless build` |
| | Agree on a plan first | `peerless plan` |
| | Compare solutions with the same tests | `peerless compare` |
| | Compare two screenshots or film frames | `peerless visual` |
| **Stay in control** | Watch everything on a private page | `peerless live` |
| | Play it back later | `peerless replay` |
| | See every problem and what happened to it | `peerless findings` |
| | Run your tests on what Git will commit | `peerless test` |
| | Stop a commit that is not checked, with [a Git hook](docs/guide.md#stop-an-unreviewed-commit) | `peerless check` |

</details>

[Read the guide](docs/guide.md), or run `peerless help --all` for every command.

<a href="https://solobench.github.io/peerless/"><img src="docs/media/page.png" width="100%" alt="The Peerless page in the browser. Scripted example with simulated reviewers."></a>
<p align="center"><sub>The live page. This is a scripted example with simulated reviewers. <a href="https://solobench.github.io/peerless/">Click around in it</a>.</sub></p>

## Does it work with real AIs?

We asked the real Codex and Gemini to look at a small sample project with one planted bug: an invitation that expires at 10 still opens at exactly 10. **Both found it in 39 seconds**, each without seeing the other's answer. This is what Peerless 6.0.2 brought back:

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

**This also connects the assistants it finds.** For each one it adds the connection, a short instruction, session hooks, and permission for its review tools to run, and it lists the settings files it changed. **Only want the Terminal commands?** End the line with `sh -s no-hosts`, and your assistants stay as they are.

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

**In your AI:** restart it after installing, then just say it in your own words:

> Ask Codex if this function can be simpler.

> Ask Codex and Gemini to review what I staged.

> Hand this task over to Codex.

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

## Also inside: the test you forgot

Your AI fixed the bug, but the fix was never added to Git, so the old code gets saved. `peerless test` runs your tests on what Git will really save, without any AI.

<details>
<summary><b>Watch it happen</b></summary>

<picture>
  <source media="(max-width: 600px)" srcset="docs/media/real-test-phone.gif">
  <img src="docs/media/real-test.gif" width="100%" alt="Terminal: the test passes on the file on screen. Peerless runs the same test on the staged files, and it fails. After git add it passes, and Peerless says that nobody reviewed it yet.">
</picture>

<p align="center"><sub>A real run without any AI. Waiting shortened, long output trimmed. <a href="docs/real-test.md">See all of it, or try it yourself</a>.</sub></p>

</details>

## Good to know

- **Something simpler may be enough.** `git diff --cached` shows what you staged. If you only want your own assistant to look at it, ask it.
- **Reviewed does not mean safe.** A test only covers what it tests, and AI reviewers miss bugs. Peerless covers staged changes in the opened folder. Later edits, hooks and other folders can still affect what lands.
- **Mac only for now.** There is no Windows or Linux version yet.
- **It is new.** Version 6.0.1 sometimes called a review finished when it was not. [What was wrong, and what changed](CHANGELOG.md#602) · [What was tested, and how](docs/capabilities.md)

[Get help](SUPPORT.md) · [Report a security issue privately](SECURITY.md) · [Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
