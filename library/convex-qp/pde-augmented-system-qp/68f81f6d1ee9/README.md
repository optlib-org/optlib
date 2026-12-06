# Minimum energy flow on a three-dimensional Laplace grid

The model chooses flows $x_{c}$ on grid connections and boundary faces so that the signed balance $\sum_{c \in C} a_{r,c} x_{c} = b_{r}$ holds at every node $r \in R$. It minimizes the quadratic energy $\frac{1}{2}\sum_{c \in C} d_{c} x_{c}^{2}$. Connection flows satisfy $x_{c} \ge \ell_{c}$, while boundary flows can take either sign and have zero weight $d_{c}=0$.

- Entry: `pde-augmented-system-qp/68f81f6d1ee9`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The three box dimensions decide which neighboring grid nodes are joined and which one-node columns each boundary face adds. Every node has a unit balance, only two-node columns carry a quadratic cost, and a column's location fixes its lower bound. Nothing is random.
- Reference: Gould (1994). [AUG3DQP](https://bitbucket.org/optrove/sif/raw/master/AUG3DQP.SIF).
- Defined by: Gould (1994), [AUG3DQP](https://bitbucket.org/optrove/sif/raw/master/AUG3DQP.SIF). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `nx` | size | 53 | 3–160 | Number of nodes along the x-axis. |
| `ny` | size | 47 | 3–160 | Number of nodes along the y-axis. |
| `nz` | size | 43 | 3–160 | Number of nodes along the z-axis. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 341,572 variables, and the median solve over 3 seeds takes 30.51 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `nx=7`, `ny=6`, `nz=5` | 936 | 210 |
| 0.25 | `nx=13`, `ny=12`, `nz=11` | 6,408 | 1,716 |
| 0.5 | `nx=26`, `ny=24`, `nz=22` | 46,287 | 13,728 |
| 0.75 | `nx=40`, `ny=35`, `nz=32` | 145,696 | 44,800 |
| 1 | `nx=53`, `ny=47`, `nz=43` | 341,572 | 107,113 |
| 1.5 | `nx=80`, `ny=70`, `nz=64` | 1,120,589 | 358,400 |
| 2 | `nx=106`, `ny=94`, `nz=86` | 2,651,921 | 856,904 |

## Generate instances

```bash
python library/generate.py pde-augmented-system-qp --seeds 1-10 --out instances/
python library/generate.py pde-augmented-system-qp --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
