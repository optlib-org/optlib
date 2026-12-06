# Single-source capacitated facility location

Choose which facilities $j \in J$ to open ($y_{j}$) and assign each customer $i \in I$ to exactly one open facility ($x_{i,j}$). Minimize the sum of fixed opening costs $f_{j}$ and whole-order transportation costs $c_{i,j}$, subject to the limit on total demand at each facility, $\sum_{i \in I} d_{i} x_{i,j} \le s_{j} y_{j}$.

- Entry: `facility-location-description/cb219abb4215`; class: Location and layout
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Customers and candidate facilities lie at random around up to four town centers, and each customer has a random demand. Every customer can use every facility at a cost of demand times distance, rounded to the nearest integer. Capacities and opening costs start from the facility loads of a cyclic assignment and the average demand per facility; capacities add a reserve, and opening costs add a premium for sites near their town center.
- Reference: Guastaroba, Speranza (2014). [A heuristic for BILP problems: The Single Source Capacitated Facility Location Problem](https://www.math.wm.edu/~rrkinc/homework/NLT/CFLPejor2014.pdf).
- Defined by: Guastaroba and Speranza (2014), [A heuristic for BILP problems: The Single Source Capacitated Facility Location Problem](https://www.math.wm.edu/~rrkinc/homework/NLT/CFLPejor2014.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n_customers` | size | 46 | 1–400 | Number of customer delivery locations. |
| `n_facilities` | size | 16 | 1–128 | Number of candidate warehouses. |
| `reserve_percent` | difficulty | 12 | 0–100 | Percentage of additional capacity above each site's baseline. Increasing it weakly relaxes capacity at fixed seed and sizes. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 752 variables, and the median solve over 3 seeds takes 11.4 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n_customers=6`, `n_facilities=2` | 14 | 20 |
| 0.25 | `n_customers=12`, `n_facilities=4` | 52 | 64 |
| 0.5 | `n_customers=23`, `n_facilities=8` | 192 | 215 |
| 0.75 | `n_customers=34`, `n_facilities=12` | 420 | 454 |
| 1 | `n_customers=46`, `n_facilities=16` | 752 | 798 |
| 1.5 | `n_customers=69`, `n_facilities=24` | 1,680 | 1,749 |
| 2 | `n_customers=92`, `n_facilities=32` | 2,976 | 3,068 |
| 3 | `n_customers=138`, `n_facilities=48` | 6,672 | 6,810 |
| 4 | `n_customers=184`, `n_facilities=64` | 11,840 | 12,024 |
| 6 | `n_customers=276`, `n_facilities=96` | 26,592 | 26,868 |
| 8 | `n_customers=368`, `n_facilities=128` | 47,232 | 47,600 |
| 12 | `n_customers=552`, `n_facilities=192` | 106,176 | 106,728 |
| 16 | `n_customers=736`, `n_facilities=256` | 188,672 | 189,408 |
| 24 | `n_customers=1104`, `n_facilities=384` | 424,320 | 425,424 |

## Generate instances

```bash
python library/generate.py facility-location-description --seeds 1-10 --out instances/
python library/generate.py facility-location-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
