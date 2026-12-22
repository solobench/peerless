# When reviewers disagree

![Two reviewers disagree, two fixes are compared, one test decides, and the final staged version is checked](media/disagreement.gif)

This takes 55 seconds and comes from one run of the offline example. **Reviewers and builders are simulated.** The files, tests, comparison and decision are real. The text below is the transcript of the same run, made by `tools/media/second.py`. It was recorded before the last changes in 6.0.1, so today the order and some words differ.

## 1. Two independent answers

```console
$ peerless review --with codex,gemini --yes
  STOP  Changes requested
  SIMULATED REVIEWERS, offline example
  Codex and Gemini saw version A.
  
    - F-94b18f: An invitation is still accepted exactly at its deadline (invites/expiry.py:5)
  
  Next  Fix or reject the finding. To see the evidence: peerless findings
  Scope: staged changes in this folder, 1 file, seen 22:07:48. Excerpts were sent to Codex and
  Gemini.
```

## 2. Two assistants propose a fix

```console
$ peerless build compare B-e5acf27b B-f9b27960
  B-e5acf27b  Codex   python check_deadline.py: passed  1 files
  B-f9b27960  Gemini  python check_deadline.py: failed  1 files
  Both change: invites/expiry.py. Apply one, or combine them yourself.
  These checks tell them apart: python check_deadline.py
```

## 3. One test decides the disagreement

```console
$ peerless settle F-94b18f "python check_deadline.py" --against B-e5acf27b
  CLAIM CONFIRMED  it fails here and passes on an alternative
    this version: failed
    B-e5acf27b: passed
  Codex was right although others approved.
```

## 4. Someone else inspects the chosen fix

```console
$ peerless build check B-e5acf27b
  PASSED  python check_deadline.py  on build B-e5acf27b, 0.07 s
    macOS sandbox, no network. Your own files were not touched.
```

```console
$ peerless build inspect B-e5acf27b --with gemini --yes
  B-e5acf27b  built by Codex  produced, reviewed and checked, for exactly this version
    modified  invites/expiry.py
    Simulated: changed the deadline comparison.
    Next  peerless build apply B-e5acf27b
```

```console
$ peerless build apply B-e5acf27b --yes
  Wrote 1 files: invites/expiry.py
  Marked as inspected. Nothing was staged or committed.
  Next  git add, then peerless status. To go back: peerless build undo B-e5acf27b
```

## 5. The final staged version

```console
$ peerless status
  OLD  Latest change needs review
  SIMULATED REVIEWERS, offline example
  python check_deadline.py passed on version B, not on this version. Codex and Gemini saw
  version A.
  Changed since the last review: invites/expiry.py
  
    - Codex saw version A, not D
    - Gemini saw version A, not D
    - F-94b18f was reported earlier and nobody independent has closed it. Still happens? its
      check has not run on this version
    - python check_deadline.py: not run on this version, last result was 'passed' on version B
  
  Next  peerless review     preview the new version and ask again
  Scope: staged changes in this folder, 1 file, seen 22:08:03. Local check, nothing was sent.
```

```console
$ peerless test "python check_deadline.py" --save deadline
  PASSED  deadline  on the staged files, 0.1 s
    macOS sandbox, no network. Your own files were not touched.
```

```console
$ peerless review --with codex,gemini --yes
  OK  Reviewed and checked, for exactly this version
  SIMULATED REVIEWERS, offline example
  deadline passed on staged version D. Codex and Gemini saw version D.
  Round 2, version D: 1 closed.
  
  Next  git commit     this version was reviewed. A later edit, hook or other folder is not covered
  Scope: staged changes in this folder, 1 file, seen 22:08:10. Excerpts were sent to Codex and
  Gemini.
```

```console
$ peerless check
  OK  Reviewed and checked, for exactly this version
  SIMULATED REVIEWERS, offline example
  deadline passed on staged version D. Codex and Gemini saw version D.
  Round 2, version D: 1 closed.
  
  Next  git commit     this version was reviewed. A later edit, hook or other folder is not covered
  Scope: staged changes in this folder, 1 file, seen 22:08:10. Local check, nothing was sent.
```

In this made-up case one reviewer was right and the other had missed it. The test shows which. It says nothing about which assistant is better.

[Commands for your own project](guide.md#settle-a-disagreement)
