# Distributed control of the Poisson equation with bounded forcing

Choose nodal forcing $f_{i,j}$ and state $u_{i,j}$ on the unit square to minimize the integrated squared deviation from the target $v_{i,j}$ plus the integrated squared forcing weighted by $\beta$. The fields satisfy the finite-element Poisson equation in the interior, where $L_{i,j} \le f_{i,j} \le U_{i,j}$. On the boundary, $u_{i,j}=v_{i,j}$ and $f_{i,j}=0$.

- Entry: `fem-distributed-control/a38b07b8f48a`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The cell budget sets the size of a uniform square mesh, whose neighboring nodes form the elements. Fixed formulas give the Gaussian target and the control bounds at each node, the regularization coefficient is always 0.005, and nothing is random.
- Reference: Gould (2009). [RDW2D52F](https://bitbucket.org/optrove/sif/raw/master/RDW2D52F.SIF).
- Defined by: Gould (2009), [RDW2D52F](https://bitbucket.org/optrove/sif/raw/master/RDW2D52F.SIF). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `cell_budget` | size | 16384 | 4–262144 | Maximum number of square cells. Use the finest uniform power-of-two mesh that fits. Budgets 16384 and 65536 reproduce the two requested benchmark sizes exactly. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 33,282 variables, and the median solve over 3 seeds takes 26.75 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `cell_budget=2048` | 2,178 | 961 |
| 0.25 | `cell_budget=4096` | 8,450 | 3,969 |
| 0.5 | `cell_budget=8192` | 8,450 | 3,969 |
| 0.75 | `cell_budget=12288` | 8,450 | 3,969 |
| 1 | `cell_budget=16384` | 33,282 | 16,129 |
| 1.5 | `cell_budget=24576` | 33,282 | 16,129 |
| 2 | `cell_budget=32768` | 33,282 | 16,129 |
| 3 | `cell_budget=49152` | 33,282 | 16,129 |
| 4 | `cell_budget=65536` | 132,098 | 65,025 |
| 6 | `cell_budget=98304` | 132,098 | 65,025 |
| 8 | `cell_budget=131072` | 132,098 | 65,025 |
| 12 | `cell_budget=196608` | 132,098 | 65,025 |
| 16 | `cell_budget=262144` | 526,338 | 261,121 |
| 24 | `cell_budget=393216` | 526,338 | 261,121 |

## Generate instances

```bash
python library/generate.py fem-distributed-control --seeds 1-10 --out instances/
python library/generate.py fem-distributed-control --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
