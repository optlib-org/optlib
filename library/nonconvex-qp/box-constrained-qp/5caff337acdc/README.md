# Box-constrained nonconvex quadratic maximization

Choose continuous coordinates $x_{i}$ to maximize a quadratic objective with linear terms $c_{i}x_{i}$, squared terms $\tfrac{1}{2}Q_{i,i}x_{i}^{2}$, and pairwise interactions $Q_{i,j}x_{i}x_{j}$ for $i<j$. The only constraints are the bounds $0\le x_{i}\le 1$ for each $i\in I$.

- Entry: `box-constrained-qp/5caff337acdc`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each coordinate has a uniform integer linear coefficient from −50 to 50, and each pair has a nonzero quadratic coefficient independently with the chosen probability. A nonzero quadratic coefficient has a uniform magnitude from 1 to 50 and a random sign, and if all diagonal signs agree, one random diagonal sign is reversed.
- Reference: Bonami, Günlük, Linderoth (2018). [Globally solving nonconvex quadratic programming problems with box constraints via integer programming methods](https://link.springer.com/content/pdf/10.1007/s12532-018-0133-x.pdf).
- Defined by: Bonami et al. (2018), [Globally solving nonconvex quadratic programming problems with box constraints via integer programming methods](https://link.springer.com/content/pdf/10.1007/s12532-018-0133-x.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `density` | difficulty | 1.0 | 0.2–1.0 | Probability that an unordered pair of distinct coordinates has a nonzero interaction. Increasing it raises the expected number of coupled pairs to density × n(n−1)/2. |
| `n` | size | 44 | 2–480 | Number of decision coordinates. Two is the smallest dimension admitting an indefinite symmetric matrix. The range covers every reported benchmark dimension. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 44 variables, and the median solve over 3 seeds takes 48.88 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=6` | 6 | 0 |
| 0.25 | `n=11` | 11 | 0 |
| 0.5 | `n=22` | 22 | 0 |
| 0.75 | `n=33` | 33 | 0 |
| 1 | `n=44` | 44 | 0 |
| 1.5 | `n=66` | 66 | 0 |
| 2 | `n=88` | 88 | 0 |
| 3 | `n=132` | 132 | 0 |
| 4 | `n=176` | 176 | 0 |
| 6 | `n=264` | 264 | 0 |
| 8 | `n=352` | 352 | 0 |
| 12 | `n=528` | 528 | 0 |
| 16 | `n=704` | 704 | 0 |
| 24 | `n=1056` | 1,056 | 0 |
| 32 | `n=1408` | 1,408 | 0 |
| 48 | `n=2112` | 2,112 | 0 |
| 64 | `n=2816` | 2,816 | 0 |
| 96 | `n=4224` | 4,224 | 0 |
| 128 | `n=5632` | 5,632 | 0 |

## Generate instances

```bash
python library/generate.py box-constrained-qp --seeds 1-10 --out instances/
python library/generate.py box-constrained-qp --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
