# Lasso regression

Choose nonnegative parts $u_{j}$ and $v_{j}$ for each predictor $j \in J$ so that the fitted coefficients $u_{j}-v_{j}$ minimize the sum of squared differences between observed responses $y_{i}$ and predictions $\sum_{j \in J} X_{i,j}(u_{j}-v_{j})$ across observations $i \in I$. The shared budget $\sum_{j \in J}(u_{j}+v_{j}) \le t$ limits the sum of the absolute fitted coefficients.

- Entry: `lasso-regression/f398bb316803`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The generator draws correlated Gaussian predictors, standardizes each column and forms a centered response from a random sparse set of signed coefficients plus Gaussian noise. The lasso bound is a given fraction of the sum of the absolute least-squares coefficients.
- Reference: Efron, Hastie, Johnstone, Tibshirani (2004). [Least Angle Regression](https://arxiv.org/pdf/math/0406456).
- Defined by: Efron et al. (2004), [Least Angle Regression](https://arxiv.org/pdf/math/0406456). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `bound_fraction` | difficulty | 0.7 | 0.0–1.0 | Fraction of the reference least-squares coefficient L1 norm available to the fit. Smaller values tighten the budget. |
| `n_observations` | size | 776 | 8–3536 | Number of independent observations. |
| `n_predictors` | size | 768 | 2–768 | Number of ordered, correlated measurements per observation. |
| `rho` | data | 0.95 | 0.0–0.95 | Population correlation between adjacent raw predictors. Predictors k positions apart have correlation rho raised to k. |
| `sigma` | data | 2.0 | 0.0–3.0 | Standard deviation of additive response noise before centering, in response units. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 1,536 variables, and the median solve over 3 seeds takes 4.95 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n_observations=97`, `n_predictors=96` | 192 | 1 |
| 0.25 | `n_observations=194`, `n_predictors=192` | 384 | 1 |
| 0.5 | `n_observations=388`, `n_predictors=384` | 768 | 1 |
| 0.75 | `n_observations=582`, `n_predictors=576` | 1,152 | 1 |
| 1 | `n_observations=776`, `n_predictors=768` | 1,536 | 1 |
| 1.5 | `n_observations=1164`, `n_predictors=1152` | 2,304 | 1 |
| 2 | `n_observations=1552`, `n_predictors=1536` | 3,072 | 1 |
| 3 | `n_observations=2328`, `n_predictors=2304` | 4,608 | 1 |

## Generate instances

```bash
python library/generate.py lasso-regression --seeds 1-10 --out instances/
python library/generate.py lasso-regression --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
