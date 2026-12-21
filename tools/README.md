# Tools

- `acceptance/`: **live, metered** checks against real Codex, Claude Code and Antigravity accounts, using only self-generated synthetic projects. Each run spends subscription usage. Run them deliberately against an installed copy (`~/.peerless/bin/peerless`), never in CI.
- `bench/`: offline replays and ablations. No model calls.
- `learning/`: evaluation of the experiment in [docs/learning.md](../docs/learning.md). Offline.
- `site/`: builds a local product page from the packaged viewer and a real run of the offline example. It uploads nothing.
- `media/`: makes the pictures and both walkthroughs from a real run of the offline example.

Run with the package on the path, for example: `PYTHONPATH=src python tools/bench/benchmark.py`.
