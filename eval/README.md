# Evaluation

How reviewloop is measured. Run the seeded set with `python eval/run.py` (see its docstring).

## Seeded pull requests

21 seeded pull requests across C#, Go, Java, PHP / Laravel, Python / Django, TypeScript / NestJS and React, each
with one known bug. A deterministic scorer matches a finding by file, a 3-line window and category, with no LLM judge.
Run 2026-11-28 on `main` with Claude Code, both models at once on one machine; [cases](seeded/).

| Model | Precision | Recall | TP / FP / FN | Wall time |
| --- | --- | --- | --- | --- |
| Claude Opus 5.5 | 0.68 | 0.90 | 19 / 9 / 2 | 25.3 min |
| Claude Sonnet 5.5 | 0.62 | 0.86 | 18 / 11 / 3 | 10.7 min |

Floors for a release: recall 0.6, precision 0.5. A false positive here is any finding beyond the seeded bug, so some
are real but unplanned issues.

## AACR-Bench

[AACR-Bench](https://github.com/alibaba/aacr-bench) v1: 196 real GitHub pull requests from 50 repositories with 1,506
human-verified review comments. Scored with the benchmark's own evaluator (`evaluation/` at 5d8478e, default
file-level semantic matching), with Claude Opus 5.5 as the judge. Reviewed through Claude Code at effort medium,
several PRs in parallel, on `main` (25d9575), 2026-11-29 and 2026-11-30. Every PR was reviewed; none is missing.

| Reviewer | Model | Precision | Recall | F1 | Findings | Avg time / PR |
| --- | --- | --- | --- | --- | --- | --- |
| reviewloop | Claude Sonnet 5.5 | 45.7 | 13.4 | 20.7 | 396 | 200 s |
| reviewloop | Claude Opus 4.6 | 44.2 | 11.8 | 18.6 | 353 | 641 s |

For reference, the [Open Code Review leaderboard](https://github.com/alibaba/open-code-review) on the same v1 set:
its best entry, OCR with Claude-4.6-Opus, scores F1 25.1 (precision 33.9, recall 20.0); Claude Code alone with
Claude-4.6-Opus scores 11.57 (precision 7.23, recall 28.9); the highest precision on the board is 37.8. The
leaderboard does not name its judge, so the numbers are close but not strictly comparable. reviewloop posts few
findings: its precision is above every leaderboard entry, its recall below the best ones.

GitHub no longer serves the commits of a few PRs; those were rebuilt from the benchmark's Hugging Face snapshots as
the same base...head diff.
