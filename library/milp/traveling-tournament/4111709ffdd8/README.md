# Traveling tournament problem

Choose the slot $s$ in which each team $i$ hosts each opponent $j$ once, setting $x_{i,j,s}=1$ for that game. Each team plays once per slot, with no immediate rematches and at most three consecutive home games or three consecutive away games. Minimize total travel distance across all teams, counting direct trips between consecutive away games and requiring each team to start and finish at home.

- Entry: `traveling-tournament/4111709ffdd8`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The team count fixes the matchups and the number of slots. For six, eight or ten teams, half the instances use cities placed at random in pairs, with straight-line distances rounded up to whole kilometers, a quarter use shortest distances around a ring, and a quarter use one unit between distinct venues; all other team counts use the ring.
- Reference: Westphal, Noparlik (2014). [A 5.875-approximation for the Traveling Tournament Problem](https://link.springer.com/content/pdf/10.1007/s10479-012-1061-1.pdf).
- Defined by: Westphal and Noparlik (2014), [A 5.875-approximation for the Traveling Tournament Problem](https://link.springer.com/content/pdf/10.1007/s10479-012-1061-1.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `expansion_pairs` | size | 1 | 0–8 | Number of two-team expansions of a four-team league. Values 1 through 3 cover the requested six- to ten-team synthetic leagues. The full range covers the four- to twenty-team circular benchmark sizes. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,316 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `expansion_pairs=0` | 424 | 290 |
| 0.75 | `expansion_pairs=1` | 2,316 | 1,041 |
| 1.5 | `expansion_pairs=2` | 7,568 | 2,516 |
| 3 | `expansion_pairs=3` | 18,820 | 4,955 |
| 4 | `expansion_pairs=4` | 39,480 | 8,598 |
| 6 | `expansion_pairs=6` | 126,496 | 20,456 |
| 8 | `expansion_pairs=8` | 311,240 | 40,010 |
| 12 | `expansion_pairs=12` | 1,205,848 | 109,886 |

## Generate instances

```bash
python library/generate.py traveling-tournament --seeds 1-10 --out instances/
python library/generate.py traveling-tournament --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
