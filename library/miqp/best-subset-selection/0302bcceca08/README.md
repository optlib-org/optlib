# Best subset selection in linear regression

The model selects at most $k$ features and fits their coefficients $\beta_{j}$ to minimize half the sum of squared residuals between the observed responses $y_{i}$ and their fitted values. Each binary selection indicator $z_{j}$ forces its coefficient to zero when the feature is excluded and permits a magnitude up to $M$ when it is selected.

- Entry: `best-subset-selection/0302bcceca08`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each observation is a Gaussian draw whose feature correlations decay with the distance between column positions, and each column is then standardized. The response is the sum of five or ten evenly spaced columns plus Gaussian noise scaled to the requested signal-to-noise ratio, and a common coefficient bound is computed from the standardized matrix and the responses.
- Reference: Bertsimas, King, Mazumder (2015). [Best Subset Selection via a Modern Optimization Lens](https://arxiv.org/pdf/1507.03133).
- Defined by: Bertsimas et al. (2015), [Best Subset Selection via a Modern Optimization Lens](https://arxiv.org/pdf/1507.03133). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `extra_observations` | size | 24 | 8–3200 | Number of observations in excess of p. Set n = p + extra_observations. |
| `k` | difficulty | 4 | 0–10 | Selection budget. Increasing it permits larger fitted supports. |
| `p` | size | 10 | 10–800 | Number of candidate features. |
| `rho` | data | 0.8 | 0.0–0.95 | Correlation of adjacent raw features. |
| `snr` | data | 1.0 | 1.0–10.0 | Target ratio of signal variance to error variance. |
| `ten_active` | data | True | fixed | Use ten true signal features when true and five when false. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 30 variables, and the median solve over 3 seeds takes 117.93 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `extra_observations=8`, `p=10` | 30 | 31 |
| 0.5 | `extra_observations=12`, `p=10` | 30 | 31 |
| 0.75 | `extra_observations=18`, `p=10` | 30 | 31 |
| 1 | `extra_observations=24`, `p=10` | 30 | 31 |
| 1.5 | `extra_observations=36`, `p=15` | 45 | 46 |
| 2 | `extra_observations=48`, `p=20` | 60 | 61 |
| 3 | `extra_observations=72`, `p=30` | 90 | 91 |
| 4 | `extra_observations=96`, `p=40` | 120 | 121 |
| 6 | `extra_observations=144`, `p=60` | 180 | 181 |
| 8 | `extra_observations=192`, `p=80` | 240 | 241 |
| 12 | `extra_observations=288`, `p=120` | 360 | 361 |
| 16 | `extra_observations=384`, `p=160` | 480 | 481 |
| 24 | `extra_observations=576`, `p=240` | 720 | 721 |
| 32 | `extra_observations=768`, `p=320` | 960 | 961 |
| 48 | `extra_observations=1152`, `p=480` | 1,440 | 1,441 |
| 64 | `extra_observations=1536`, `p=640` | 1,920 | 1,921 |
| 96 | `extra_observations=2304`, `p=960` | 2,880 | 2,881 |
| 128 | `extra_observations=3072`, `p=1280` | 3,840 | 3,841 |
| 192 | `extra_observations=4608`, `p=1920` | 5,760 | 5,761 |
| 256 | `extra_observations=6144`, `p=2560` | 7,680 | 7,681 |
| 384 | `extra_observations=9216`, `p=3840` | 11,520 | 11,521 |

## Generate instances

```bash
python library/generate.py best-subset-selection --seeds 1-10 --out instances/
python library/generate.py best-subset-selection --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
