# Precedence-constrained knapsack for open-pit mining

For each block $b \in B$, the binary decision $x_{b}$ specifies whether to extract the whole block in one period, maximizing total net value $\sum_{b \in B} v_{b} x_{b}$. Each pair $(p,b) \in A$ requires extraction of the overlying block $p$ whenever block $b$ is selected. For each of the eight resources $r \in R$, the selected blocks’ combined workload $\sum_{b \in B} a_{r,b} x_{b}$ must stay within capacity $c_{r}$.

- Entry: `opm2-z10-s4/3710ce7a7a1f`; class: Production, supply chain and natural resources
- Level: Scenario. Instances are built from a simulated application, following its rules. The mine has ten benches, and each block below the surface requires removal of every block in the three-by-three window on the bench above it. Interpolated random survey readings rank the blocks by mineralization, drilling resistance and eight resource workloads; the ranks give extraction values and workloads, and each resource budget scales with the block count and the chosen capacity factor.
- MIPLIB instance: [opm2-z10-s4](https://miplib.zib.de/instance_details_opm2-z10-s4.html)
- Defined by: Chicoisne et al. (2012), [A New Algorithm for the Open-Pit Mine Production Scheduling Problem](https://mgoycool.github.io/papers/12chicoisne_or.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `capacity_scale` | difficulty | 1.0 | 0.35–2.5 | Multiplier on available period workload. Smaller values tighten all eight budgets. |
| `surface_columns` | size | 324 | 9–5000 | Number of vertical block columns in the mine footprint. Each contains ten benches, giving 90 to 50000 blocks. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,240 variables, and the median solve over 3 seeds takes 16.44 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `surface_columns=40` | 400 | 2,600 |
| 0.25 | `surface_columns=81` | 810 | 5,633 |
| 0.5 | `surface_columns=162` | 1,620 | 11,780 |
| 0.75 | `surface_columns=243` | 2,430 | 18,017 |
| 1 | `surface_columns=324` | 3,240 | 24,344 |
| 1.5 | `surface_columns=486` | 4,860 | 36,998 |
| 2 | `surface_columns=648` | 6,480 | 49,796 |
| 3 | `surface_columns=972` | 9,720 | 75,392 |
| 4 | `surface_columns=1296` | 12,960 | 101,132 |
| 6 | `surface_columns=1944` | 19,440 | 152,720 |
| 8 | `surface_columns=2592` | 25,920 | 204,506 |
| 12 | `surface_columns=3888` | 38,880 | 308,240 |
| 16 | `surface_columns=5184` | 51,840 | 412,172 |
| 24 | `surface_columns=7776` | 77,760 | 620,360 |
| 32 | `surface_columns=10368` | 103,680 | 828,854 |
| 48 | `surface_columns=15552` | 155,520 | 1,246,274 |
| 64 | `surface_columns=20736` | 207,360 | 1,664,108 |
| 96 | `surface_columns=31104` | 311,040 | 2,500,424 |

## Generate instances

```bash
python library/generate.py opm2-z10-s4 --seeds 1-10 --out instances/
python library/generate.py opm2-z10-s4 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity 0.9702.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
