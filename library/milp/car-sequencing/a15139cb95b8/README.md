# Car sequencing with option capacity limits

Choose binary assignments $x_{c,t}$ so that each assembly line position $t \in T$ receives one car and each class $c \in C$ appears exactly $d_c$ times. For each option $o \in O$, every block of $q_o$ consecutive positions may contain at most $p_o$ cars from classes with $A_{c,o}=1$. The objective is constant, so any feasible sequence is optimal.

- Entry: `car-sequencing/a15139cb95b8`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The ten-car case is the CSPLib example. For other sizes, the five fixed capacity ratios give repeating station schedules with randomly chosen active slots and pauses, and counting the resulting option sets gives the class demands; when more than 30 classes appear, rare sets are merged into subsets.
- Reference: Smith. [001: Car Sequencing](https://www.csplib.org/Problems/prob001/).
- Defined by: Smith, [001: Car Sequencing](https://www.csplib.org/Problems/prob001/). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `idle_fraction` | difficulty | 0.04 | 0.0–0.15 | Fraction of positions after the first 30 reserved as additional idle opportunities at each synthetic station. Smaller values bring demand closer to station capacity. Applies only to synthetic runs longer than 30 cars. |
| `num_cars` | size | 90 | 5–800 | Number of cars in the production order. The range includes small validation instances, the published 10-car example, and production runs of 100 to 400 cars. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,070 variables, and the median solve over 3 seeds takes 35.06 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_cars=11` | 104 | 62 |
| 0.25 | `num_cars=22` | 330 | 134 |
| 0.5 | `num_cars=45` | 810 | 275 |
| 0.75 | `num_cars=68` | 1,632 | 419 |
| 1 | `num_cars=90` | 2,295 | 552 |
| 1.5 | `num_cars=135` | 3,847 | 825 |
| 2 | `num_cars=180` | 5,220 | 1,096 |
| 3 | `num_cars=270` | 8,100 | 1,637 |
| 4 | `num_cars=360` | 10,800 | 2,177 |
| 6 | `num_cars=540` | 16,200 | 3,257 |
| 8 | `num_cars=720` | 21,600 | 4,337 |
| 12 | `num_cars=1080` | 32,400 | 6,497 |
| 16 | `num_cars=1440` | 43,200 | 8,657 |
| 24 | `num_cars=2160` | 64,800 | 12,977 |
| 32 | `num_cars=2880` | 86,400 | 17,297 |
| 48 | `num_cars=4320` | 129,600 | 25,937 |
| 64 | `num_cars=5760` | 172,800 | 34,577 |
| 96 | `num_cars=8640` | 259,200 | 51,857 |
| 128 | `num_cars=11520` | 345,600 | 69,137 |

## Generate instances

```bash
python library/generate.py car-sequencing --seeds 1-10 --out instances/
python library/generate.py car-sequencing --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 1, 'unsolved': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
