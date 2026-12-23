# Sample review, step by step

This is the output of `peerless demo --staged`. You can run it yourself, offline and without an account. **The two reviewers are simulated.** Git, the staged files, the test and the decision are real.

Made by `tools/media/make.py`. Times and IDs differ from run to run.

## 1. The file on screen is right. What is staged is not.

The example makes a small project in a temporary folder. The file on screen is already fixed. The staged version still has the bug. An invitation must be refused at its deadline, and the staged line accepts it.

```console
$ git status --short
  MM invites/expiry.py
$ git diff --cached -U0 invites/expiry.py
  -    return now < expiry
  +    return now <= expiry
$ peerless test "…" --save deadline --scope working
  PASSED  deadline  on the working files, 0.08 s
    macOS sandbox, no network. Your own files were not touched.
$ peerless test deadline
  FAILED  deadline  on the staged files, 0.07 s
    before  now= 9 expiry=10  open=True
    equal   now=10 expiry=10  open=True
    after   now=11 expiry=10  open=False
    wrong result: equal
    macOS sandbox, no network. Your own files were not touched.
```

## 2. Two reviewers get the staged version, not the file on screen.

The reviewers receive the staged version. One reports the bug, with file and line.

```console
$ peerless review --yes --with codex,gemini
  STOP  Changes requested
  SIMULATED REVIEWERS, offline example
  deadline failed on staged version B. Codex and Gemini saw version B.
  Staged and working files differ: invites/expiry.py. This is about what is staged.

    Not confirmed yet (1)
    - F-94b18f: An invitation is still accepted exactly at its deadline
      (invites/expiry.py:5). One reviewer only
    - deadline fails on version B

  Next  Fix the failing check, stage the fix, then: peerless test
  Scope: staged changes in this folder, 1 file, seen 16:44:17. Excerpts were sent to
  Codex and Gemini.
```

## 3. You stage a fix. The old answers stay with the old version.

You stage a fix, and the test passes on it. That does not make it reviewed. Both answers were about the version before.

```console
$ peerless test deadline
  PASSED  deadline  on the staged files, 0.07 s
    macOS sandbox, no network. Your own files were not touched.
$ peerless status
  OLD  Latest change needs review
  SIMULATED REVIEWERS, offline example
  deadline passed on staged version C. Codex and Gemini saw version B.
  Changed since the last review: invites/expiry.py

    Not confirmed yet (1)
    - F-94b18f was reported earlier and nobody independent has closed it. Still
      happens? no check is linked to it. One reviewer only
    - Codex saw version B, not C
    - Gemini saw version B, not C

  Next  peerless review     preview the new version and ask again
  Scope: staged changes in this folder, 1 file, seen 16:44:18. Local check, nothing
  was sent.
```

## 4. You ask again. One reviewer does not answer in time.

You ask again. One reviewer runs out of time. Peerless keeps the answer that arrived and says which one is missing.

```console
$ peerless review --yes --with codex,gemini
  OPEN  Review is not finished
  SIMULATED REVIEWERS, offline example
  deadline passed on staged version C. Codex saw version C. Gemini saw version B.
  Round 2, version C: 1 closed. Not fully comparable with the round before: Gemini did
  not answer.

    - Gemini saw version B, not C. The new request ended with: timeout, uncertain
      completion

  Next  peerless review     preview the new version and ask again
  Scope: staged changes in this folder, 1 file, seen 16:44:22. Excerpts were sent to
  Codex and Gemini.
```

## 5. The missing answer arrives on the second try.

The missing answer arrives. Now both reviewers have seen exactly the staged version and the test passed on it.

```console
$ peerless check
  OK  Reviewed and checked, for exactly this version
  SIMULATED REVIEWERS, offline example
  deadline passed on staged version C. Codex and Gemini saw version C.
  Round 3, version C: nothing new.

  Next  git commit     this version was reviewed. A later edit, hook or other folder is not
        covered
  Scope: staged changes in this folder, 1 file, seen 16:44:26. Local check, nothing
  was sent.
```

## What this does not show

It does not show how good a real reviewer is. A real one can miss a bug or report one that is not there. For a real review of your own change, start with `peerless review`. It shows what would be sent before anything is sent.

[Install Peerless](../README.md#install) · [What was tested](capabilities.md)
