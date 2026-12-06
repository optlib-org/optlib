# Huber robust regression

Choose linear regression coefficients $x_{j}$ to minimize the total Huber loss, which grows quadratically with the magnitude of each prediction error up to the threshold $M$ and linearly beyond it. For each observation $i \in I$, the prediction error $\sum_{j \in J} a_{i,j}x_{j}-b_{i}$ must equal $u_{i}+r_{i}-s_{i}$, with both excesses $r_{i}$ and $s_{i}$ nonnegative.

- Entry: `huber-robust-regression/96e0fde42118`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. There are 100 observations per feature. Exactly 15% of all feature entries, chosen uniformly at random, hold standard normal values. Each response is a weighted sum of its features with one shared vector of normal coefficients, plus noise that is normal with probability 95% and uniform on [0, 10] otherwise.
- Reference: Stellato, Banjac, Goulart, Bemporad, Boyd (2020). [OSQP: An Operator Splitting Solver for Quadratic Programs](https://arxiv.org/pdf/1711.08013).
- Defined by: Stellato et al. (2020), [OSQP: An Operator Splitting Solver for Quadratic Programs](https://arxiv.org/pdf/1711.08013). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_features` | size | 48 | 1–3000 | Number of fitted features. Each feature adds one coefficient and scales the observation count through m = 100n. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 14,448 variables, and the median solve over 3 seeds takes 0.08 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_features=6` | 1,806 | 600 |
| 0.25 | `num_features=12` | 3,612 | 1,200 |
| 0.5 | `num_features=24` | 7,224 | 2,400 |
| 0.75 | `num_features=36` | 10,836 | 3,600 |
| 1 | `num_features=48` | 14,448 | 4,800 |
| 1.5 | `num_features=72` | 21,672 | 7,200 |
| 2 | `num_features=96` | 28,896 | 9,600 |
| 3 | `num_features=144` | 43,344 | 14,400 |
| 4 | `num_features=192` | 57,792 | 19,200 |
| 6 | `num_features=288` | 86,688 | 28,800 |
| 8 | `num_features=384` | 115,584 | 38,400 |
| 12 | `num_features=576` | 173,376 | 57,600 |
| 16 | `num_features=768` | 231,168 | 76,800 |
| 24 | `num_features=1152` | 346,752 | 115,200 |
| 32 | `num_features=1536` | 462,336 | 153,600 |

## Generate instances

```bash
python library/generate.py huber-robust-regression --seeds 1-10 --out instances/
python library/generate.py huber-robust-regression --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
