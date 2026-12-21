# Offline learning experiment

Peerless can learn one narrow thing from its own verified mistakes: **in which order to fill a size-limited review packet**. It is an experiment. It only saves a proposal. Normal reviews never use it, and no model is trained or called.

## How one cycle works

1. **Record.** `observe` replays a review question offline and checks which lines each reviewer would have received. The needed lines come from a failing literal check in the folder, or from you.
2. **Derive.** `cycle` looks at verified failures where the line was allowed but did not fit. Blocked or missing files never count. It builds candidate rules from four fixed orders.
3. **Compare.** Every candidate is compared with the normal order on all recorded lessons and three shipped cases. A rule that loses anything the normal order delivered is narrowed or rejected. Ties keep the normal order.
4. **Propose.** At most one rule is saved, for that folder only, until the retention limit.

A rule can only reorder optional evidence. It cannot add, drop or rewrite evidence, change limits, reviewers or privacy filters, or touch required lines. `memory.packet` checks this itself. When everything fits anyway, the normal packet is sent and the rule has no effect.

## Commands

Try it first on the shipped example. This uses its own private state, has no network, and never opens an installed Peerless:

```bash
bash tools/learning/try.sh status
bash tools/learning/try.sh observe
bash tools/learning/try.sh cycle
bash tools/learning/try.sh compare
bash tools/learning/try.sh rollback
bash tools/learning/try.sh reset
```

The full command, for a version that has been installed:

```bash
peerless learn FOLDER status
peerless learn FOLDER observe --task "Ask both to review whether accept rejects the boundary age"
peerless learn FOLDER observe --task "..." --evidence pricing.py:2 --evidence test_pricing.py:2 --source owner_correction
peerless learn FOLDER cycle
peerless learn FOLDER inspect
peerless learn FOLDER compare --task "..."
peerless learn FOLDER retract --id EVENT_ID
peerless learn FOLDER rollback
```

- `retract` removes one lesson and everything derived from it. `rollback` drops the proposal. Both survive a restart and an older database copy.
- A failing check only counts when it fails in the folder during `observe`. It cannot be claimed with `--source`.
- `peerless learn` cannot check who typed `--source owner_correction`. Reviewer opinions, agreement, silence and unrelated passing tests are stored but never used.
- 5.3.0 can open a database that has lessons in it and ignores them. Its `forget` does not delete them, so forget the project before going back.
- To remove the feature, delete `src/peerless/learning.py` and the `learn` command. Nothing else depends on it, except the clean-up when a project is forgotten.

## Evaluation

```bash
python tools/learning/run.py          # the frozen experiment, three separate offline processes
python tools/learning/challenge.py    # cases built to make the learned rules fail
python tools/learning/fresh.py        # transfer cases written after the learner
python tools/learning/mutants.py      # break the code on purpose, tests must notice
```

The cases, the delivery recorder and the grader were frozen with checksums before the learner existed. The score is the share of required lines that reached **every** requested reviewer. It measures delivery, not whether a reviewer understood anything. The same assistant wrote the learner and the cases, so treat them as an open regression suite, not a blind test.

| Frozen cases (12 requirements) | Delivered to both reviewers |
|---|---|
| Normal order | 5 |
| No feedback, irrelevant feedback, memory off, after retraction | 5, identical packets |
| One verified lesson | 9 (4 won, 0 lost, including 2 unseen project types) |
| One verified lesson plus a settings case, in either order | 9 |

Of the three that stay undelivered, one is blocked by the privacy filter, one does not exist, and one is larger than a packet. No order can fix those.

**First run.** The first run was INCONCLUSIVE. The runner recreated the project folder between lessons, so Peerless correctly treated it as a new project. Looking into it also showed that lessons depended on the folder's present content. Both were fixed. The frozen files were not changed.

**Fresh cases, run once.** One won, one tied, and one stayed undelivered because a page, not code, held the answer.

## What it cannot do

- **Every allowed order has a victim.** In the challenge cases, putting the questioned code first cost one reviewer the settings file that decided the question, in three of three. After that lesson it switched to smallest first, which then lost one long decisive page. After that lesson no rule was left and it went back to the normal order.
- **It learns from harm only after being told.** Nothing detects a missing settings file by itself.
- **The weakness is uncommon.** A file with a comment line or a word such as "must" or "required" is always sent. By that rule only 4 of 23 Peerless source files and 108 of 1,029 Python library files could be displaced at all.
- **Naming the file avoids the problem today.** Files named in the question, or passed with `paths`, are always delivered or reported.
- It does not learn which findings are right, how to write prompts, or which model is better.

For these reasons the normal order stays in use.
