# Hydropower scheduling with storage-dependent head

Choose hourly turbine releases $x_{t}$ to maximize total electricity revenue $\sum_{t \in H} w_{t} x_{t} y_{t}$, where end-of-hour hydraulic head $y_{t}$ depends on reservoir storage $s_{t}$ through $y_{t}=a+k s_{t}$. Starting from initial storage $B$, inflows $I_{t}$ replenish the reservoir and releases $x_{t}$ draw it down, subject to the operating limits $\underline{x}_{t}\le x_{t}\le\bar{x}_{t}$ and $\underline{y}_{t}\le y_{t}\le\bar{y}_{t}$.

- Entry: `head-dependent-hydropower-scheduling/acfe1fe1b685`; class: Energy and utilities
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Random tributary flows fluctuate around a seasonal mean and add up to each hour's reservoir inflow. Reference flows set the release limits and the reservoir area, the opening storage is random within the reservoir limits, and hourly prices vary at random around a daily and weekly pattern. These values set costs and bounds, and the chosen horizon fixes the hours that the storage balance links.
- Reference: Ploussard, Usis, Iwakin, Pavičević (2026). [When MILP Beats QP: Piecewise-Linear Reformulations of Sequentially Coupled Bilinear Programs](https://arxiv.org/pdf/2608.27312).
- Defined by: Ploussard et al. (2026), [When MILP Beats QP: Piecewise-Linear Reformulations of Sequentially Coupled Bilinear Programs](https://arxiv.org/pdf/2608.27312). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_periods` | size | 504 | 4–768 | Number of hourly release decisions. The range includes all four published benchmark horizons. |
| `num_tributaries` | size | 3 | 1–24 | Number of tributaries in the synthetic catchment. Each contributes its own flow history. Their combined reference discharge determines the reservoir area and plant capacity. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 1,512 variables, and the median solve over 3 seeds takes 2.64 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_periods=63`, `num_tributaries=1` | 189 | 126 |
| 0.25 | `num_periods=126`, `num_tributaries=1` | 378 | 252 |
| 0.5 | `num_periods=252`, `num_tributaries=2` | 756 | 504 |
| 0.75 | `num_periods=378`, `num_tributaries=2` | 1,134 | 756 |
| 1 | `num_periods=504`, `num_tributaries=3` | 1,512 | 1,008 |
| 1.5 | `num_periods=756`, `num_tributaries=4` | 2,268 | 1,512 |
| 2 | `num_periods=1008`, `num_tributaries=6` | 3,024 | 2,016 |
| 3 | `num_periods=1512`, `num_tributaries=9` | 4,536 | 3,024 |
| 4 | `num_periods=2016`, `num_tributaries=12` | 6,048 | 4,032 |
| 6 | `num_periods=3024`, `num_tributaries=18` | 9,072 | 6,048 |
| 8 | `num_periods=4032`, `num_tributaries=24` | 12,096 | 8,064 |
| 12 | `num_periods=6048`, `num_tributaries=36` | 18,144 | 12,096 |
| 16 | `num_periods=8064`, `num_tributaries=48` | 24,192 | 16,128 |
| 24 | `num_periods=12096`, `num_tributaries=72` | 36,288 | 24,192 |
| 32 | `num_periods=16128`, `num_tributaries=96` | 48,384 | 32,256 |
| 48 | `num_periods=24192`, `num_tributaries=144` | 72,576 | 48,384 |
| 64 | `num_periods=32256`, `num_tributaries=192` | 96,768 | 64,512 |
| 96 | `num_periods=48384`, `num_tributaries=288` | 145,152 | 96,768 |
| 128 | `num_periods=64512`, `num_tributaries=384` | 193,536 | 129,024 |
| 192 | `num_periods=96768`, `num_tributaries=576` | 290,304 | 193,536 |
| 256 | `num_periods=129024`, `num_tributaries=768` | 387,072 | 258,048 |

## Generate instances

```bash
python library/generate.py head-dependent-hydropower-scheduling --seeds 1-10 --out instances/
python library/generate.py head-dependent-hydropower-scheduling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
