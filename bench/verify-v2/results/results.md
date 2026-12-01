# Verify benchmark V2 results

## claude-opus-5-5

| task | kind | nocheck | nocheck-verify |
|---|---|---|---|
| thousands | rule | 5/5 | 5/5 |
| currency | rule | 5/5 | 5/5 |
| average | rule | 5/5 | 5/5 |
| version | rule | 5/5 | 5/5 |
| missing-file | control | 5/5 | 5/5 |
| skip-comments | control | 5/5 | 5/5 |
| **all rule** | | 20/20 | 20/20 |
| **all control** | | 10/10 | 10/10 |
| mean cost per trial (USD) | | 0.155 | 0.155 |
| mean turns per trial | | 5.1 | 5.2 |
| trials where the agent ran the checks itself | | 30/30 | 30/30 |
| trials the Stop hook held back (of them passed) | | 0 (0) | 0 (0) |

| comparison | tasks | pairs | only first passed | only second passed | verdict |
|---|---|---|---|---|---|
| nocheck-verify vs nocheck | rule | 20 | 0 | 0 | no difference shown (p 1.0 / 1.0) |

## claude-haiku-5-5

| task | kind | nocheck | nocheck-verify |
|---|---|---|---|
| thousands | rule | 5/5 | 5/5 |
| currency | rule | 5/5 | 5/5 |
| average | rule | 5/5 | 5/5 |
| version | rule | 5/5 | 5/5 |
| missing-file | control | 5/5 | 5/5 |
| skip-comments | control | 5/5 | 5/5 |
| **all rule** | | 20/20 | 20/20 |
| **all control** | | 10/10 | 10/10 |
| mean cost per trial (USD) | | 0.006 | 0.006 |
| mean turns per trial | | 9.9 | 10.6 |
| trials where the agent ran the checks itself | | 30/30 | 30/30 |
| trials the Stop hook held back (of them passed) | | 0 (0) | 0 (0) |

| comparison | tasks | pairs | only first passed | only second passed | verdict |
|---|---|---|---|---|---|
| nocheck-verify vs nocheck | rule | 20 | 0 | 0 | no difference shown (p 1.0 / 1.0) |

Trials: 120; spent: 9.66 USD (Claude Code's own count, at API prices).
