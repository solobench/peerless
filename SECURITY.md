# Security

## Report a problem

Use "Report a vulnerability" in the Security tab of this repository. Please do not open a public issue. Leave out real code, keys and logs. A small made-up example is best.

Only the newest release gets fixes.

## What protects you

- Peerless runs as your user, when you or your assistant start it. No background service and no server. `peerless live` listens on this computer only, behind a random address, while it is open.
- Reviewers run in the macOS sandbox, in an empty temporary folder, without tools, shell or access to your project. They receive excerpts.
- What a reviewer or a project file says is treated as data. An answer has to fit a fixed form and belong to the request.
- Tests and builds run on private copies, without network. Peerless changes your project only through `peerless build apply`, and never stages, commits or pushes.
- Settings of your assistants change only in the parts that belong to Peerless. Backups are in `~/.peerless/backups`.

## What does not

- `peerless build apply` compares each file right before it replaces it. An editor that saves in that same instant, between the last look and the replacement, can still lose that one save. Undo keeps a copy of what was there before.
- Finding secrets in text is guesswork and can miss some. Keep private files out with `exclude` in `~/.peerless/config.json`, and look at the preview.
- A reviewer needs the network to reach its provider. The sandbox does not check every address.
- If you let an assistant run `peerless` commands without asking, that includes `peerless test "any command"` and `peerless review --yes`. Allow single commands such as `peerless status` and `peerless check` instead.
- What a provider stores is up to the provider and your plan.
- Someone with access to your user account can read the local records. `peerless forget` deletes those of one folder.
- The download is not signed or notarized by Apple. Compare its checksum with the one in the release.
