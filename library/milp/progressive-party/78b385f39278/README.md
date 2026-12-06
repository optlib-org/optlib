# Progressive party scheduling

Choose host boats ($h_{b}$) and assign each guest crew to one host per period ($x_{g,j,t}$) while minimizing the number of hosts $\sum_{b \in B} h_{b}$. Each host crew stays aboard, leaving $C_{j}-w_{j}$ places for visitors. Each guest crew visits each host at most once, and each pair of guest crews shares a host at most once ($\sum_{t \in T} m_{g,k,t} \le 1$).

- Entry: `progressive-party/78b385f39278`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. A 42-boat instance is the published fleet in order. For any other fleet size, capacity and crew-size pairs are drawn with replacement from two groups of published boats with positive capacity, each pair kept together, and the fleet is shuffled. The number of periods is set separately.
- Reference: Walsh. [013: Progressive Party Problem](https://www.csplib.org/Problems/prob013/).
- Defined by: Walsh, [013: Progressive Party Problem](https://www.csplib.org/Problems/prob013/). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_boats` | size | 13 | 6–128 | Fleet size. The value 42 selects the published fleet in its original order. The range includes synthetic fleets of 30 to 60 boats. |
| `num_periods` | difficulty | 4 | 1–8 | Number of half-hour rounds. Each additional round requires every guest to visit another distinct host while preserving all prior meeting limits. Use 6 for the published duration. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,189 variables, and the median solve over 3 seeds takes 13.17 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_boats=6` | 254 | 397 |
| 0.75 | `num_boats=10` | 712 | 1,082 |
| 1 | `num_boats=13` | 1,185 | 1,790 |
| 1.5 | `num_boats=20` | 2,848 | 4,245 |
| 2 | `num_boats=26` | 4,854 | 7,192 |
| 3 | `num_boats=39` | 11,011 | 16,211 |
| 4 | `num_boats=52` | 19,324 | 28,428 |
| 6 | `num_boats=78` | 42,956 | 63,152 |
| 8 | `num_boats=104` | 76,482 | 112,268 |
| 12 | `num_boats=156` | 173,612 | 254,182 |
| 16 | `num_boats=208` | 311,484 | 455,135 |

## Generate instances

```bash
python library/generate.py progressive-party --seeds 1-10 --out instances/
python library/generate.py progressive-party --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
