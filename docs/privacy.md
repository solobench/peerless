# What leaves your computer

## Never, unless you ask for a review, recheck, challenge or build

`demo`, `status`, `check`, `test`, `findings`, `settle`, `trace`, `receipt`, `live`, `replay` and `setup` make no network request. Only `setup --probe` may: it asks that assistant's program whether it is signed in. Peerless has no server, no account and no usage statistics.

## When you do ask

In a terminal you see this first, and it waits for your yes:

```console
Nothing has been sent yet
Scope: staged changes in this folder. The working copy is not sent
  modified  invites/expiry.py  (1 changed lines)

  Codex   gpt-6.2-sol  about 1,357 tokens of input
  Gemini  gemini-4-neon-medium  about 1,355 tokens of input
Goes to: Codex (OpenAI) and Gemini (Google). Planned calls: 2, at most 5. Cost: uses your existing
subscription or plan for each assistant, price unknown
```

If the files change between the preview and your yes, you get a new preview.

In an assistant, asking for a review is your yes for that review. The answer names who received what. To see it before, run `peerless review` in a terminal. A build always shows what it would do and waits.

| Sent | Not sent |
| --- | --- |
| the changed lines and the lines around them that matter | your chat and your private notes |
| your question, and open findings when you ask for a recheck | other folders, also when they are in the same repository |
| file paths inside the opened folder | credential files such as `.env`, keys and `.npmrc`, even if you allow the path |
| | text that looks like a secret. It is replaced, and the result says that part of the evidence was missing |

In a blind review no reviewer is told what another one said.

The local page loads nothing from the internet and keeps nothing about your project in the browser, only the key of the page itself. The scripted example also remembers its own place there.

The models shown above are what those assistants offered on one computer. Yours may differ.

## Your own rules

- Leave files out: `exclude` in `~/.peerless/config.json`, for example `["clients/**"]`.
- A path is withheld because of its name, such as `accounts/`, and you want it reviewed: `peerless allow accounts/`.
- See every rule in effect, strictest first: `peerless limits`.

## What stays on your computer

Findings, versions and results are kept for 30 days in `~/Library/Application Support/Peerless`, readable only by your user. `peerless forget` deletes those of one folder. With history off in `peerless setup`, nothing is kept after a command ends, and a task cannot be continued later.

The assistants have their own records and their own terms. Peerless cannot change or delete those.
