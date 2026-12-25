# Reference

`peerless help` lists every command. `peerless COMMAND --help` shows its options. This page covers what is not obvious.

## Ask about files, pictures and film frames

```sh
peerless evidence "$PWD" find --query requirements
peerless evidence "$PWD" read --path src/view.tsx --start 20 --end 50
peerless ask "$PWD" --path src/view.tsx --path out/frame.png --task "Does the heading overlap the picture?" --wait
```

In an assistant, name the files: "Ask both to check `src/view.tsx` and `out/preview.mp4#frame=36`." If a named file cannot be opened, nothing is sent and you are told which one. Pictures and film frames need `ffmpeg`, for example from Homebrew.

`peerless preview` with the same options shows what would be sent.

## Which model is used

| Work | Codex | Claude Code | Gemini |
| --- | --- | --- | --- |
| Finding and reading | small | Haiku | Hydrogen |
| Normal review | medium | Sonnet | Neon |
| Request that reads as high-impact | large | Opus | Neon |

No model version is written into Peerless. It asks each installed program what it offers and uses the newest of each kind: the strongest kind for hard work, a middle one for everyday work and a light one for reading. `peerless models` shows what would be used now. The list is read again every six hours, when a program was updated, or with `peerless models --refresh`. If the Claude app on this Mac has a newer Claude Code than the one in Terminal, Peerless uses the newer one. For one review you can pick one of these with `--model codex=ID` and `--effort codex=high`. To keep one version, or to use another kind, name it in `~/.peerless/models.json`, for example `{"antigravity": {"complex": "neon"}}`. The strongest effort is extra high. Peerless never switches to a paid interface on its own.

## Settings

`~/.peerless/config.json`. `peerless config` shows the values in effect.

| Key | Default | Meaning |
| --- | --- | --- |
| `parallel` | 2 | reviewers at the same time |
| `call_seconds`, `job_seconds` | 180, 720 | longest wait for one answer and for one review |
| `calls` | 10 | most calls in one review |
| `context_tokens`, `reply_tokens` | 16000, 1500 | size of one request and one answer |
| `retention_days` | 30 | how long records are kept |
| `exclude` | empty | paths that are never sent |
| `disabled` | empty | assistants you do not want to use |

These are upper limits. You can lower them here. Only the waiting time can be raised: `peerless setup --wait 600`, up to 900 seconds for one answer. A question may have 1,600 characters. Reviewers have no web access. `~/.peerless/budget.json` holds your own limit of calls per day and assistant, and `peerless allowance` shows what is left of it. It does not know the limit of your plan.

## Notes and separate tasks

```sh
peerless tasks
peerless project status "$PWD"
peerless project forget-task "$PWD"
```

Notes belong to the folder they were made in. A folder with its own `.git` inside yours is a separate project. `--memory none`, which is the default, leaves out project memory. Open findings are still sent, unless the review is blind (`--blind`, or "blind review" in an assistant).

## Tools for assistants

| Tool | Use |
| --- | --- |
| `talk` | ask one or both others in plain words, let them discuss, or let one read long files |
| `change_status` | where the staged change stands |
| `task` | checks, findings, notes, claims, handing over |
| `delegate` | plans and builds |
| `review_project`, `review_status`, `review_result`, `review_followup`, `review_history`, `review_cancel` | reviews |
| `project_lifecycle`, `project_evidence`, `work_turn`, `bridge_doctor` | notes, files, shared work, readiness |

The assistants are told to send something only when you ask for it. A build needs your yes each time.
