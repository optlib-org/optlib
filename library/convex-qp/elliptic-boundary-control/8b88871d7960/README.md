# Boundary control of the Laplace equation with state and control bounds

Choose the top-edge control $x_{i,m}$ to minimize the squared deviations of the state $x_{i,j}$ from the target $z_{i,j}=1$ over the central quarter $C$ of the unit square. The state satisfies a five-point Laplace equation in the interior, Robin conditions on the left and right edges, and a zero Neumann condition on the bottom edge. The bounds are $0\le x_{i,j}\le 3.15$ on $C$ and $0\le x_{i,j}\le 10$ elsewhere.

- Entry: `elliptic-boundary-control/8b88871d7960`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The grid size sets the spacing of a uniform square grid and which nodes lie in the central quarter, where the state is capped at 3.15 and tracked against a target of 1. The boundary conditions and the other bounds are fixed, and nothing is random.
- Reference: Mittelmann. [bdry2_0.mod](http://plato.asu.edu/ftp/barrier/bdry2_0.mod).
- Defined by: Mittelmann, [bdry2_0.mod](http://plato.asu.edu/ftp/barrier/bdry2_0.mod). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n` | size | 247 | 15–1999 | Interior nodes per coordinate direction. Refinement increases both the number of state nodes and the number of independent top-edge control entries. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 61,997 variables, and the median solve over 3 seeds takes 3.06 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=31` | 1,085 | 1,054 |
| 0.25 | `n=62` | 4,092 | 4,030 |
| 0.5 | `n=124` | 15,872 | 15,748 |
| 0.75 | `n=185` | 34,965 | 34,780 |
| 1 | `n=247` | 61,997 | 61,750 |
| 1.5 | `n=370` | 138,380 | 138,010 |
| 2 | `n=494` | 246,012 | 245,518 |
| 3 | `n=741` | 552,045 | 551,304 |
| 4 | `n=988` | 980,096 | 979,108 |
| 6 | `n=1482` | 2,202,252 | 2,200,770 |

## Generate instances

```bash
python library/generate.py elliptic-boundary-control --seeds 1-10 --out instances/
python library/generate.py elliptic-boundary-control --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
