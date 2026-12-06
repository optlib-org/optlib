# Elastic-plastic torsion of a square bar

Choose interior grid heights $v_{i,j}$ to minimize the bar’s torsion energy, which penalizes height differences between neighboring nodes, fixes the boundary height at zero, and includes a uniform load term $c\sum_{(i,j)\in I}v_{i,j}$. On one half of the interior grid, the distance to the nearest edge imposes the bounds $-d_{i,j}\le v_{i,j}\le d_{i,j}$. Heights $v_{i,j}$ on the other half are unrestricted.

- Entry: `elastic-plastic-torsion/d3717de64752`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The grid size fixes the evenly spaced nodes on the unit square, their neighbors and the load coefficient, −5 times the squared grid spacing. Boundary heights are zero; half the interior nodes have heights bounded in magnitude by their distance to the nearest edge, and the other half are free. Nothing is random.
- Reference: Toint (1989). [NOBNDTOR](https://bitbucket.org/optrove/sif/raw/master/NOBNDTOR.SIF).
- Defined by: Toint (1989), [NOBNDTOR](https://bitbucket.org/optrove/sif/raw/master/NOBNDTOR.SIF). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `Q` | size | 100 | 2–800 | Half the number of nodes per side. Every integer gives an even grid size P = 2Q and (2Q−2)² interior decisions. Q = 2 gives four decisions. Q = 100 reproduces the requested benchmark. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 39,204 variables, and the median solve over 3 seeds takes 3.51 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `Q=12` | 484 | 0 |
| 0.25 | `Q=25` | 2,304 | 0 |
| 0.5 | `Q=50` | 9,604 | 0 |
| 0.75 | `Q=75` | 21,904 | 0 |
| 1 | `Q=100` | 39,204 | 0 |
| 1.5 | `Q=150` | 88,804 | 0 |
| 2 | `Q=200` | 158,404 | 0 |
| 3 | `Q=300` | 357,604 | 0 |
| 4 | `Q=400` | 636,804 | 0 |
| 6 | `Q=600` | 1,435,204 | 0 |
| 8 | `Q=800` | 2,553,604 | 0 |

## Generate instances

```bash
python library/generate.py elastic-plastic-torsion --seeds 1-10 --out instances/
python library/generate.py elastic-plastic-torsion --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
