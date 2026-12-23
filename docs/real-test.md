# A real test run, complete

This is the run in the animation at the top of the [README](../README.md): real commands and real output, on 22 December 2026 with Peerless 6.0.2. No AI took part. The animation shortens the waiting and leaves out parts of the long test output. Here is all of it.

**The situation.** `invite.py` was staged with a mistake (`<=`). Then it was fixed in the editor (`<`), but not staged again. The test asks that an invitation is closed at its deadline.

```console
$ python3 -m unittest
.
----------------------------------------------------------------------
Ran 1 test in 0.000s

OK
$ git status --short
MM invite.py
$ peerless test "python3 -m unittest"
FAILED  python3 -m unittest  on the staged files, 4.4 s
  ======================================================================
  FAIL: test_closed_at_deadline (test_invite.Invite)
  ----------------------------------------------------------------------
  Traceback (most recent call last):
    File "./test_invite.py", line 7, in test_closed_at_deadline
      self.assertFalse(is_open(now=10, expires=10))
  AssertionError: True is not false

  ----------------------------------------------------------------------
  Ran 1 test in 0.001s

  FAILED (failures=1)
  A test cannot read your home folder, except for common tools. If this one
  needs a tool that lives there, name its folder once: peerless test --read
  FOLDER
  macOS sandbox, no network. Your own files were not touched.
$ git add invite.py
$ peerless test "python3 -m unittest"
PASSED  python3 -m unittest  on the staged files, 3.61 s
  macOS sandbox, no network. Your own files were not touched.
$ peerless check --tests-only
OK  Your tests pass on exactly this version. Nobody reviewed it
python3 -m unittest passed on staged version B.

  - no independent review was asked for

Next  git commit, or for a second opinion: peerless review
Scope: staged changes in this folder, 1 file, seen 21:55:20. Local check,
nothing was sent.
```

`MM` is Git's way of saying that the staged file and the file on your screen are different.

## Try it yourself

With Peerless installed, in an empty folder:

```sh
git init
printf 'def is_open(now, expires):\n    return now <= expires\n' > invite.py
printf 'import unittest\nfrom invite import is_open\n\n\nclass Invite(unittest.TestCase):\n    def test_closed_at_deadline(self):\n        self.assertFalse(is_open(now=10, expires=10))\n' > test_invite.py
git add .
printf 'def is_open(now, expires):\n    return now < expires\n' > invite.py
python3 -m unittest
peerless test "python3 -m unittest"
git add invite.py
peerless test "python3 -m unittest"
peerless check --tests-only
```

The first `peerless test` fails and the second passes. Git shows `AM` instead of `MM` here, because this folder has no earlier commit.

## What this does not show

The test already existed and covered the mistake. Without a test for it, Peerless has nothing to run, and a review is the only chance to notice it.
