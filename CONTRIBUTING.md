# Contributing

Thank you for helping. Small, tested changes are the easiest to accept.

```sh
python3.13 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.lock
.venv/bin/python scripts/run_tests.py
```

The suite is offline and calls no model. It fails when a test is missing, skipped or not listed in `tests/EXPECTED.txt`. After adding a test, run `scripts/run_tests.py --update`.

Please
- add a test that fails without your change. For a rule in `decision.py` or `progress.py`, add a row to the table and a wrong version that the table catches
- keep real accounts, logs, databases and private code out of tests and issues. `tests/fake_cli` stands in for the assistants
- keep the words a user sees short and plain

## A good first task

`peerless status` takes about half a second on a small folder, nearly all of it starting the program. On 20,000 tracked files it takes about twice that. Most of the difference goes into checking every tracked path against the folder and privacy rules, changed or not (`Scope` in `src/peerless/staged.py`). Unchanged files could be checked once per folder instead of once per file. The result must stay identical: `tests/test_staged.py` and `tests/test_isolation_adversarial.py` show what counts.

`tools/bench/status.py` measures it. Run it with nothing else running, before and after, and include both results.
