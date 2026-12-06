# Optimal knot placement for boundary value collocation

For collocation of a differential equation with boundary conditions, choose each knot position $x_i$ in its prescribed interval $[a_i,a_{i+1}]$ so that each gap $s_i=x_{i+1}-x_i$ satisfies $\ell_i\le s_i\le u_i$. The objective minimizes $\frac{1}{2}\sum_{i=1}^{K-2}(s_{i+1}-s_i)^2$, favoring gradual changes in spacing.

- Entry: `optimal-knot-placement/b533f2b1dc1c`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The knot count fixes the interval endpoints: they start at 2, and each endpoint's distance from 1 grows by a factor of 1.01 for fewer than 1,000 knots and 1.0001 otherwise. Each gap lies between 40% and 60% of the combined width of its two neighboring knot intervals. Nothing is random.
- Reference: Gould (1991). [GOULDQP2](https://bitbucket.org/optrove/sif/raw/master/GOULDQP2.SIF).
- Defined by: Gould (1991), [GOULDQP2](https://bitbucket.org/optrove/sif/raw/master/GOULDQP2.SIF). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_knots` | size | 80000 | 3–80000 | Number of knots in the mesh. Three knots give one squared spacing change. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 159,999 variables, and the median solve over 3 seeds takes 4.22 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_knots=10000` | 19,999 | 9,999 |
| 0.25 | `num_knots=20000` | 39,999 | 19,999 |
| 0.5 | `num_knots=40000` | 79,999 | 39,999 |
| 0.75 | `num_knots=60000` | 119,999 | 59,999 |
| 1 | `num_knots=80000` | 159,999 | 79,999 |
| 1.5 | `num_knots=120000` | 239,999 | 119,999 |
| 2 | `num_knots=160000` | 319,999 | 159,999 |

## Generate instances

```bash
python library/generate.py optimal-knot-placement --seeds 1-10 --out instances/
python library/generate.py optimal-knot-placement --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
