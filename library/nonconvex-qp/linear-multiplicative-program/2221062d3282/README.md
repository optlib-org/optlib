# Two-factor linear multiplicative programming

Choose nonnegative continuous coordinates $x_{i}$ to minimize the product $y_{1} y_{2}$ of two positive affine factors, each defined by $y_{j} = d_{j} + \sum_{i \in I} c_{j,i} x_{i}$ for $j \in J$. The linear inequalities $\sum_{i \in I} a_{s,i} x_{i} \le b_{s}$ for $s \in S$ restrict the feasible choices, and one row has positive coefficients that bound every coordinate $x_{i}$ from above.

- Entry: `linear-multiplicative-program/2221062d3282`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The inequality coefficients are random, with one row strictly positive, and each row bound is its coefficient sum plus a positive random slack. Both affine factors have positive random coefficients and offsets, and the first two coefficient draws are paired across the factors to keep their vectors linearly independent.
- Reference: Zhang (2024). [Outer-space branch-and-bound algorithm for generalized linear multiplicative programs](https://arxiv.org/pdf/2312.15384).
- Defined by: Zhang (2024), [Outer-space branch-and-bound algorithm for generalized linear multiplicative programs](https://arxiv.org/pdf/2312.15384). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `m` | size | 640 | 2–640 | Number of P3 inequality rows. |
| `n` | size | 800 | 2–6400 | Dimension of the original polytope. Table 6 extends to 3000 coordinates. Two coordinates suffice for an indefinite rank-two objective. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 802 variables, and the median solve over 3 seeds takes 57.7 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `m=80`, `n=100` | 102 | 82 |
| 0.25 | `m=160`, `n=200` | 202 | 162 |
| 0.5 | `m=320`, `n=400` | 402 | 322 |
| 0.75 | `m=480`, `n=600` | 602 | 482 |
| 1 | `m=640`, `n=800` | 802 | 642 |
| 1.5 | `m=960`, `n=1200` | 1,202 | 962 |
| 2 | `m=1280`, `n=1600` | 1,602 | 1,282 |
| 3 | `m=1920`, `n=2400` | 2,402 | 1,922 |
| 4 | `m=2560`, `n=3200` | 3,202 | 2,562 |
| 6 | `m=3840`, `n=4800` | 4,802 | 3,842 |
| 8 | `m=5120`, `n=6400` | 6,402 | 5,122 |

## Generate instances

```bash
python library/generate.py linear-multiplicative-program --seeds 1-10 --out instances/
python library/generate.py linear-multiplicative-program --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
