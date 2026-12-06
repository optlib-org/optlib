# Elastic membrane over a sinusoidal obstacle

Choose membrane heights $v_{i,j}$ on a grid covering the unit square to minimize elastic energy minus the work of a uniform load $f$. Elastic energy is a weighted sum of squared height differences $d^{\mathrm{x}}_{i,j}$ and $d^{\mathrm{y}}_{i,j}$ between neighboring nodes. The perimeter is fixed at zero, and each interior height satisfies $\ell_{i,j} \le v_{i,j} \le u_{i,j}$, with a sinusoidal obstacle below and a uniform ceiling above.

- Entry: `membrane-obstacle-problem/e3616c78fdbc`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The row and column counts set a uniform grid on the unit square, its neighboring nodes and the energy weight of each neighboring pair. A fixed sine formula gives the obstacle height at each interior node, the boundary is held at zero, and nothing is random.
- Reference: Toint (1989). [OBSTCLAE](https://bitbucket.org/optrove/sif/raw/master/OBSTCLAE.SIF).
- Defined by: Toint (1989), [OBSTCLAE](https://bitbucket.org/optrove/sif/raw/master/OBSTCLAE.SIF). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `px` | size | 75 | 4–600 | Number of grid nodes along the horizontal axis, including both endpoints. |
| `py` | size | 75 | 4–600 | Number of grid nodes along the vertical axis, including both endpoints. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 16,429 variables, and the median solve over 3 seeds takes 0.78 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `px=9`, `py=9` | 193 | 112 |
| 0.25 | `px=19`, `py=19` | 973 | 612 |
| 0.5 | `px=38`, `py=38` | 4,108 | 2,664 |
| 0.75 | `px=56`, `py=56` | 9,076 | 5,940 |
| 1 | `px=75`, `py=75` | 16,429 | 10,804 |
| 1.5 | `px=112`, `py=112` | 36,964 | 24,420 |
| 2 | `px=150`, `py=150` | 66,604 | 44,104 |
| 3 | `px=225`, `py=225` | 150,529 | 99,904 |
| 4 | `px=300`, `py=300` | 268,204 | 178,204 |
| 6 | `px=450`, `py=450` | 604,804 | 402,304 |
| 8 | `px=600`, `py=600` | 1,076,404 | 716,404 |
| 12 | `px=900`, `py=900` | 2,424,604 | 1,614,604 |

## Generate instances

```bash
python library/generate.py membrane-obstacle-problem --seeds 1-10 --out instances/
python library/generate.py membrane-obstacle-problem --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
