# Distributed control of a convection-diffusion equation

Choose the control $u_{i,j}$ and state $y_{i,j}$ at each interior grid point $(i,j)\in I$ to minimize the grid-weighted sum of squared deviations from the target $d_{i,j}$ and squared control effort. The state satisfies a discrete convection-diffusion equation with forcing $f_{i,j}+u_{i,j}$ and equals zero on the boundary of the unit square.

- Entry: `convection-diffusion-distributed-control/b2d62afca416`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The grid size sets a uniform grid on the unit square, and the chosen angle sets the convection direction. At each interior node, analytic boundary-layer formulas give the forcing and the desired state from the diffusion coefficient and the convection direction. Nothing is random.
- Reference: Herzog (2013). [CONVDIST1](http://www.optpde.net/result.php?id=11).
- Defined by: Herzog (2013), [CONVDIST1](http://www.optpde.net/result.php?id=11). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `epsilon` | difficulty | 0.007 | 0.001–0.1 | Diffusion coefficient. At fixed grid spacing, smaller values sharpen the boundary layers and increase convection dominance. |
| `nodes_per_axis` | size | 72 | 4–256 | Number of nodes spanning each axis. Refinement adds spatial state and control decisions in both directions. |
| `theta_degrees` | data | 180 | 0.0–360.0 | Convection angle measured counterclockwise from the positive first coordinate axis, in degrees. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 9,800 variables, and the median solve over 3 seeds takes 0.13 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `nodes_per_axis=9` | 98 | 49 |
| 0.25 | `nodes_per_axis=18` | 512 | 256 |
| 0.5 | `nodes_per_axis=36` | 2,312 | 1,156 |
| 0.75 | `nodes_per_axis=54` | 5,408 | 2,704 |
| 1 | `nodes_per_axis=72` | 9,800 | 4,900 |
| 1.5 | `nodes_per_axis=108` | 22,472 | 11,236 |
| 2 | `nodes_per_axis=144` | 40,328 | 20,164 |
| 3 | `nodes_per_axis=216` | 91,592 | 45,796 |
| 4 | `nodes_per_axis=288` | 163,592 | 81,796 |
| 6 | `nodes_per_axis=432` | 369,800 | 184,900 |

## Generate instances

```bash
python library/generate.py convection-diffusion-distributed-control --seeds 1-10 --out instances/
python library/generate.py convection-diffusion-distributed-control --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
