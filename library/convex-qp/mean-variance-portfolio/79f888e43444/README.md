# Mean-variance portfolio optimization with a factor risk model

Choose nonnegative asset weights $x_{i}$ that invest the full budget, so $\sum_{i \in I} x_{i} = 1$. Minimize portfolio variance minus expected portfolio return $\sum_{i \in I} \mu_{i} x_{i}$ divided by risk aversion $\gamma$. Portfolio variance combines asset-specific risk $\sum_{i \in I} d_{i} x_{i}^{2}$ with common factor risk $\sum_{j \in J} y_{j}^{2}$, where each factor exposure $y_{j} = \sum_{i \in I} F_{i,j} x_{i}$ is a weighted average of asset loadings.

- Entry: `mean-variance-portfolio/79f888e43444`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. There are 100 assets per factor. Each asset's expected return is standard normal and its asset-specific variance is uniform between zero and the square root of the number of factors. Exactly half of the asset–factor pairs, chosen at random, get standard normal loadings, and the loadings and asset-specific variances give the covariance of returns.
- Reference: Stellato, Banjac, Goulart, Bemporad, Boyd (2020). [OSQP: An Operator Splitting Solver for Quadratic Programs](https://arxiv.org/pdf/1711.08013).
- Defined by: Stellato et al. (2020), [OSQP: An Operator Splitting Solver for Quadratic Programs](https://arxiv.org/pdf/1711.08013). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_factors` | size | 224 | 1–256 | Number k of common risk factors. Each increment adds one factor and 100 investable assets. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 22,624 variables, and the median solve over 3 seeds takes 4.13 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_factors=28` | 2,828 | 29 |
| 0.25 | `num_factors=56` | 5,656 | 57 |
| 0.5 | `num_factors=112` | 11,312 | 113 |
| 0.75 | `num_factors=168` | 16,968 | 169 |
| 1 | `num_factors=224` | 22,624 | 225 |
| 1.5 | `num_factors=336` | 33,936 | 337 |
| 2 | `num_factors=448` | 45,248 | 449 |

## Generate instances

```bash
python library/generate.py mean-variance-portfolio --seeds 1-10 --out instances/
python library/generate.py mean-variance-portfolio --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
