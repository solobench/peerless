# A real review, complete

On 22 December 2026 the real Codex and Gemini reviewed a small made-up project, with Peerless 6.0.2. This is the first and only run made for this page. Nothing was left out or repeated until it looked good.

**What they got.** One changed line, the file around it, and a rule in the project: "An invitation must be refused at its deadline and at any later time." The planted bug is `<=` instead of `<` in line 5 of `invites/expiry.py`. They were asked: "Invitations must be refused at their deadline."

**What happened.** Both reported the bug, each without seeing the other's answer. The whole run took 39 seconds. We checked the finding: with this line, an invitation that expires at 10 is still open at 10.

```console
$ peerless demo --with codex,gemini --yes
A small made-up project with one staged bug. Real assistants, nothing of yours.

Nothing has been sent yet
Scope: staged changes in this folder. The working copy is not sent
  modified  invites/expiry.py  (1 changed line)

  Codex   gpt-6.2-sol  about 2,364 tokens
          why: you named it; its everyday model, for an ordinary request, medium effort
  Gemini  gemini-4-neon-medium  about 2,362 tokens
          why: you named it; its everyday model, for an ordinary request, medium effort
Goes to: Codex (OpenAI) and Gemini (Google). Planned calls: 2, at most 5. Cost: uses
your existing subscription or plan for each assistant, price unknown
Protection: each reviewer runs without tools, files or shell. It gets your question,
lines from the files above and from related files, some other file paths of this folder,
and open findings. Recognised secrets are replaced. What the provider keeps is up to the
provider
Size: about 2,364 tokens each, instructions included. The changed files in full would be
about 35, so nothing is saved this time. Estimates.

STOP  Changes requested
Codex and Gemini saw version A.
Staged and working files differ: invites/expiry.py. This is about what is staged.

  Confirmed (1)
  - F-03b123: The change incorrectly permits invitations at their exact deadline.
    (invites/expiry.py:5). Reported separately by OpenAI and Google

2 of 2 answered. The planted bug was found. The example and its records are deleted now.
```

[The recording with its timing](media/real-review.cast) can be played with asciinema: `asciinema play real-review.cast`.

## What this does not show

The bug is small and the rule was written down, so this is an easy case. One run does not say how often a reviewer finds a bug, or reports one that is not there. No test was run here, so this version was not ready to commit even without the finding.

Try it yourself: `peerless demo --with codex` shows what would be sent, and asks first. It uses your own plan.
