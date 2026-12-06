# Boundary control of the two-dimensional heat equation

Choose the top-edge heat input $u_{k,i}$ to minimize the weighted squared deviation of the final temperature $y_{m,i,j}$ from the target $q_{i,j}$ plus a control energy penalty. The temperature $y_{k,i,j}$ starts at zero and evolves on the unit square under the discretized heat equation with Robin boundary conditions. The bounds are $0 \le u_{k,i} \le 2$ and $0 \le y_{k,i,j} \le 0.8$.

- Entry: `parabolic-boundary-control-2d/77eff30bdc4f`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The spatial and time step counts give a uniform grid on the unit square and evenly spaced times from zero to one. Each grid point starts at zero, with a target temperature of one quarter plus half the product of its coordinates. The state and control bounds and the control penalty are fixed, and nothing is random.
- Reference: Mittelmann (2000). [two-dimensional parabolic boundary control problem](https://plato.asu.edu/ftp/ampl_files/parabol_ampl/twod.mod).
- Defined by: Mittelmann (2000), [two-dimensional parabolic boundary control problem](https://plato.asu.edu/ftp/ampl_files/parabol_ampl/twod.mod). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `m` | size | 28 | 0–128 | Time intervals. Positive values specify the count directly. The generated data always contain the resolved positive count. |
| `n` | size | 28 | 2–128 | Spatial intervals per axis. Two intervals suffice for the second-order edge stencil. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 25,145 variables, and the median solve over 3 seeds takes 10.08 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `m=4`, `n=4` | 137 | 109 |
| 0.25 | `m=7`, `n=7` | 554 | 484 |
| 0.5 | `m=14`, `n=14` | 3,557 | 3,319 |
| 0.75 | `m=21`, `n=21` | 11,068 | 10,564 |
| 1 | `m=28`, `n=28` | 25,145 | 24,277 |
| 1.5 | `m=42`, `n=42` | 81,229 | 79,339 |
| 2 | `m=56`, `n=56` | 188,273 | 184,969 |
| 3 | `m=84`, `n=84` | 621,097 | 613,789 |
| 4 | `m=112`, `n=112` | 1,455,329 | 1,442,449 |
| 6 | `m=168`, `n=168` | 4,854,865 | 4,826,137 |

## Generate instances

```bash
python library/generate.py parabolic-boundary-control-2d --seeds 1-10 --out instances/
python library/generate.py parabolic-boundary-control-2d --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'unsolved': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
