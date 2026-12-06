# Break minimization in round-robin sports schedules

For each game $g \in G$ in a fixed single round-robin timetable, choose which team hosts by setting $x_{g}=1$ for the lower-numbered team or $x_{g}=0$ for the higher-numbered team. Minimize the total number of breaks across all teams, counting one break each time a team plays at home in consecutive weeks or away in consecutive weeks.

- Entry: `sports-break-minimization/0212702e9871`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. A round-robin schedule is built by fixing one team and rotating the others, with an initial home and away assignment that has exactly two fewer breaks than there are teams, and its weeks are then shuffled at random. Each game is a graph vertex, and each team's games in consecutive weeks form an edge whose sign depends on whether that team is the lower-numbered opponent in both games, in neither, or in just one.
- Reference: Elf, Jünger, Rinaldi (2003). [Minimizing Breaks by Maximizing Cuts](https://kups.ub.uni-koeln.de/54854/1/zaik2001-409.pdf).
- Defined by: Elf et al. (2003), [Minimizing Breaks by Maximizing Cuts](https://kups.ub.uni-koeln.de/54854/1/zaik2001-409.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `team_pairs` | size | 11 | 2–136 | Half the number of league teams. Every integer setting yields an even league size, from 4 to 272 teams, with 34 at the benchmark setting. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 231 variables, and the median solve over 3 seeds takes 59.57 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `team_pairs=2` | 6 | 0 |
| 0.25 | `team_pairs=3` | 15 | 0 |
| 0.5 | `team_pairs=6` | 66 | 0 |
| 0.75 | `team_pairs=8` | 120 | 0 |
| 1 | `team_pairs=11` | 231 | 0 |
| 1.5 | `team_pairs=16` | 496 | 0 |
| 2 | `team_pairs=22` | 946 | 0 |
| 3 | `team_pairs=33` | 2,145 | 0 |
| 4 | `team_pairs=44` | 3,828 | 0 |
| 6 | `team_pairs=66` | 8,646 | 0 |
| 8 | `team_pairs=88` | 15,400 | 0 |
| 12 | `team_pairs=132` | 34,716 | 0 |
| 16 | `team_pairs=176` | 61,776 | 0 |
| 24 | `team_pairs=264` | 139,128 | 0 |
| 32 | `team_pairs=352` | 247,456 | 0 |
| 48 | `team_pairs=528` | 557,040 | 0 |

## Generate instances

```bash
python library/generate.py sports-break-minimization --seeds 1-10 --out instances/
python library/generate.py sports-break-minimization --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
