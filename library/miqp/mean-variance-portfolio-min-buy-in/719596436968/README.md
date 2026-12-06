# Minimum-variance portfolio selection with buy-in and cardinality limits

Choose which assets to hold using binary indicators $z_{i}$ and how much wealth to invest in each through portfolio weights $x_{i}$ to minimize annual portfolio variance. The weights must sum to one, expected annual return must reach at least $\rho$, and at most $K$ assets may be selected. Each selected asset must satisfy $\ell_{i} \le x_{i} \le u_{i}$.

- Entry: `mean-variance-portfolio-min-buy-in/719596436968`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Sector labels are shuffled and asset characteristics drawn at random, and from them follow expected returns, covariances and holding bounds, the coefficients of a fixed portfolio model. The return target is the average expected return of a randomly chosen group of assets.
- Reference: Frangioni, Furini, Gentile (2016). [Approximated perspective relaxations: a project and lift approach](https://link.springer.com/content/pdf/10.1007/s10589-015-9787-8.pdf).
- Defined by: Frangioni et al. (2016), [Approximated perspective relaxations: a project and lift approach](https://link.springer.com/content/pdf/10.1007/s10589-015-9787-8.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `max_assets` | difficulty | 8 | 6–16 | Maximum portfolio cardinality. Smaller values tighten the selection limit. |
| `n_assets` | size | 48 | 16–3200 | Number of distinct issuers available for investment. |
| `risk_class` | data | 3 | 1–3 | Increasing levels of issuer-specific variance relative to common risk, producing progressively stronger covariance diagonals. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 192 variables, and the median solve over 3 seeds takes 10.21 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n_assets=16` | 64 | 67 |
| 0.5 | `n_assets=24` | 96 | 99 |
| 0.75 | `n_assets=36` | 144 | 147 |
| 1 | `n_assets=48` | 192 | 195 |
| 1.5 | `n_assets=72` | 288 | 291 |
| 2 | `n_assets=96` | 384 | 387 |
| 3 | `n_assets=144` | 576 | 579 |
| 4 | `n_assets=192` | 768 | 771 |
| 6 | `n_assets=288` | 1,152 | 1,155 |
| 8 | `n_assets=384` | 1,536 | 1,539 |
| 12 | `n_assets=576` | 2,304 | 2,307 |
| 16 | `n_assets=768` | 3,072 | 3,075 |
| 24 | `n_assets=1152` | 4,608 | 4,611 |
| 32 | `n_assets=1536` | 6,144 | 6,147 |
| 48 | `n_assets=2304` | 9,216 | 9,219 |
| 64 | `n_assets=3072` | 12,288 | 12,291 |
| 96 | `n_assets=4608` | 18,432 | 18,435 |

## Generate instances

```bash
python library/generate.py mean-variance-portfolio-min-buy-in --seeds 1-10 --out instances/
python library/generate.py mean-variance-portfolio-min-buy-in --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
