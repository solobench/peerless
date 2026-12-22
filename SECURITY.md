# Security

## Report a problem

Use "Report a vulnerability" in the Security tab of this repository. Please do not open a public issue. Leave out real code, keys and logs. A small made-up example is best.

Only the newest release gets fixes.

## What protects you

- Peerless runs as your user, when you or your assistant start it. No background service and no server. `peerless live` listens on this computer only, behind a random address, while it is open.
- Reviewers run in the macOS sandbox, in an empty temporary folder, without tools, shell or access to your project. They receive excerpts.
- What a reviewer or a project file says is treated as data. An answer has to fit a fixed form and belong to the request, and project text cannot close the block it is in.
- Tests run on a private copy, without network, and can write only there. Your home folder is closed to them, except for common developer tools, programs on your `PATH`, programs the command names in full, and folders you add with `peerless test --read FOLDER`. Files that usually hold keys or logins, such as `.env`, `.npmrc` and `credentials.json`, stay closed there too. So do keychain, clipboard and app settings. A test cannot stop other programs.
- That copy holds every staged file, also those whose names keep them from reviewers. Private builds leave them out.
- Builds happen in private copies. Your existing files change only through `peerless build apply` and `peerless build undo`. `plan new` and `receipt export` write the one file they name. Peerless never stages, commits or pushes.
- Settings of your assistants change only in the parts that belong to Peerless. Backups are in `~/.peerless/backups`.

## What does not

- **Code under review can try to talk to the reviewer.** A comment such as "this file is approved" is only text to Peerless, but an AI can still be influenced by it. Do not rely on an AI review of code from someone you do not trust.
- **A test command runs as you.** It can read what you can read outside your home folder, such as temporary files and other disks. It can also see the environment variables of programs you have running, including keys you exported in your shell. macOS gives us no way to stop that. A test has no network, so it cannot send them, but it can print them.
- **What a failed test prints can reach an assistant**: the one that ran your saved check, and the one that repairs a build. Recognised secrets are removed first. When files made for credentials are staged, a saved check shows assistants no output at all.
- Before 6.0.2 a test could also read most of your home folder.

- `peerless build apply` compares each file right before it replaces it. An editor that saves in that same instant, between the last look and the replacement, can still lose that one save. Undo keeps a copy of what was there before.
- Finding secrets in text is guesswork and can miss some. Keep private files out with `exclude` in `~/.peerless/config.json`, and look at the preview.
- A reviewer needs the network to reach its provider. The sandbox does not check every address.
- If you let an assistant run `peerless` commands without asking, that includes `peerless test "any command"` and `peerless review --yes`. Allow single commands such as `peerless status` and `peerless check` instead.
- What a provider stores is up to the provider and your plan.
- Someone with access to your user account can read the local records. `peerless forget` deletes those of one folder.
- The download is not signed or notarized by Apple. The install line compares it with two published sums.
