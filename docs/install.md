# Install, connect, update, remove

## One line

```sh
curl -fsSL https://raw.githubusercontent.com/solobench/peerless/main/get.sh | sh
```

| End the line with | What happens |
| --- | --- |
| `sh` | installs Peerless and connects the assistants it finds |
| `sh -s no-hosts` | installs Peerless and leaves your assistants' settings alone |
| `sh -s demo` | plays the offline demo from a temporary folder, installs nothing, leaves nothing behind |

[The script](../get.sh) picks the file for your processor, downloads it from the release page, and compares it with the published SHA-256 sum. It also compares it with the sum written in the script itself. If one differs, nothing is unpacked or run. This protects against a damaged download and a changed release page, not against someone who controls the whole repository.

## Which download

| Computer | File | Tested |
| --- | --- | --- |
| Mac, Apple silicon | `peerless-6.1.1-macos-arm64.tar.gz` | installed and tested offline. 6.0.0 was used with real reviews |
| Mac, Intel | `peerless-6.1.1-macos-x86_64.tar.gz` | installed and tested offline under Intel emulation. 6.0.0 was also used offline on an Intel Mac. Real reviews were not tried there |
| Python 3.11 or later | `peerless_mcp-6.1.1-py3-none-any.whl` | for people who manage their own Python |

The first two include Python. You also need Git, which comes with Apple's command line tools (`xcode-select --install`). The one line above picks the right one. If you download a file yourself, use `curl`. macOS marks files that come through a browser and blocks programs without an Apple signature, and Peerless has none. The start scripts recognise such a copy and tell you, before anything runs.

With your own Python and [uv](https://docs.astral.sh/uv/):

```sh
uv tool install ./peerless_mcp-6.1.1-py3-none-any.whl
```

Use the file from the release page. Peerless is not on the Python package index. The package called `peerless` there is a different project.

## What the installer changes

It copies the program to `~/.peerless`, adds the short command `~/.local/bin/peerless` if nothing is there, and connects each assistant it finds: the connection, a short instruction block or skill, session start and stop hooks, and permission for its review tools to run without asking each time. For a conversation your assistant may still ask you first. It lists every settings file it changed outside `~/.peerless`. Entries of other tools stay as they are.

| Assistant | After installing | First thing to say |
| --- | --- | --- |
| Claude Code | restart it, then `/mcp` shows `peerless` | "Ask Codex and Gemini if this is right." |
| Codex | restart it. Approve the Peerless tools when asked | "Ask Claude and Gemini if this is right." |
| Antigravity | restart it | "Ask Claude and Codex if this is right." |

Antigravity is Google's app for Gemini. Its command line program is called `agy`, the others are `codex` and `claude`. These programs must be signed in themselves, with a subscription: `claude`, then `/login`; `codex login`; `agy`. A signed-in desktop app is not enough, and API keys are not used, so that a review never costs extra without you knowing. `peerless setup` shows what is installed and the next step for each one that is not. `peerless setup --probe codex` asks that program whether it is signed in, which may contact its provider. It makes no model call.

To see a real answer before any of your own code is involved, send the small example:

```sh
peerless demo --with codex
```

It shows what would be sent, waits for your yes, and deletes the example afterwards. It uses your plan like any other review.

## Next to what you already use

You do not have to remove anything to try Peerless.

| What you do today | With Peerless |
| --- | --- |
| Ask your assistant to review the diff | "Review only what I staged." It also remembers which version that was about |
| Paste the diff into a second assistant | `peerless review --with codex`, with a preview first |
| Wonder whether the comments still apply after a fix | `peerless findings`, then `peerless recheck` |
| Copy a summary into another chat | `peerless handoff --to codex`, then "Continue the Peerless task" there |

To try only the command and change no assistant, end the install line with `sh -s no-hosts`.

## Update and go back

```sh
peerless update
```

This shows the version you have and the line that installs the newest one, which is the install line above. It contacts nobody and changes nothing itself. The version before stays on disk, and your settings and records stay.

To go back to the version before:

```sh
peerless rollback
```

Version 5.3.0 does not have the stricter folder rules of 6.0.0. Rollback says so.

## Remove

```sh
peerless uninstall
```

If your terminal cannot find `peerless`, use `~/.peerless/bin/peerless` in its place, here and everywhere.

This disconnects the assistants and removes what Peerless added to their settings. The program and your records stay until you say otherwise:

```sh
peerless uninstall --delete-data
```

It lists what it would delete and stops. Add `--yes` to do it. Your projects are never touched.
