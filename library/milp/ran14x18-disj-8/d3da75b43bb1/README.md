# Fixed charge transportation

For each route $(i,j) \in R$, choose whether to open it ($y_{i,j}$) and how much to ship ($x_{i,j}$) to minimize total shipping and opening costs $\sum_{(i,j) \in R}(c_{i,j}x_{i,j}+f_{i,j}y_{i,j})$. Each source $i \in I$ must ship its full supply $a_{i}$, each destination $j \in J$ must receive its exact demand $b_{j}$, and only open routes can carry shipments.

- Entry: `ran14x18-disj-8/d3da75b43bb1`; class: Network design and telecommunications
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. One total quantity is split at random among the sources and, separately, among the sinks. Every source has a direct route to every sink, with capacity equal to the smaller of the supply and the demand, a random unit cost from 3 to 8 and a random fixed charge from the chosen range.
- MIPLIB instance: [ran14x18-disj-8](https://miplib.zib.de/instance_details_ran14x18-disj-8.html)
- Defined by: Chen et al. (2025), [Complexity and Approximation Algorithms for Fixed Charge Transportation Problems](https://arxiv.org/pdf/2504.18037). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `charge_type` | data | 5 | 0–7 | Instance-wide fixed-charge type, with 0 through 7 denoting A through H in order. Type A was used in Barr et al.'s smaller computational cases. |
| `n_sinks` | size | 9 | 1–240 | Number of distinct demand destinations. |
| `n_sources` | size | 9 | 1–80 | Number of distinct supply origins. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 162 variables, and the median solve over 3 seeds takes 21.09 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n_sinks=1`, `n_sources=1` | 2 | 3 |
| 0.25 | `n_sinks=2`, `n_sources=2` | 8 | 8 |
| 0.5 | `n_sinks=4`, `n_sources=4` | 32 | 24 |
| 0.75 | `n_sinks=7`, `n_sources=7` | 98 | 63 |
| 1 | `n_sinks=9`, `n_sources=9` | 162 | 99 |
| 1.5 | `n_sinks=14`, `n_sources=14` | 392 | 224 |
| 2 | `n_sinks=18`, `n_sources=18` | 648 | 360 |
| 3 | `n_sinks=27`, `n_sources=27` | 1,458 | 783 |
| 4 | `n_sinks=36`, `n_sources=36` | 2,592 | 1,368 |
| 6 | `n_sinks=54`, `n_sources=54` | 5,832 | 3,024 |
| 8 | `n_sinks=72`, `n_sources=72` | 10,368 | 5,328 |
| 12 | `n_sinks=108`, `n_sources=108` | 23,328 | 11,880 |
| 16 | `n_sinks=144`, `n_sources=144` | 41,472 | 21,024 |
| 24 | `n_sinks=216`, `n_sources=216` | 93,312 | 47,088 |
| 32 | `n_sinks=288`, `n_sources=288` | 165,888 | 83,520 |
| 48 | `n_sinks=432`, `n_sources=432` | 373,248 | 187,488 |

## Generate instances

```bash
python library/generate.py ran14x18-disj-8 --seeds 1-10 --out instances/
python library/generate.py ran14x18-disj-8 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity 0.5573.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
