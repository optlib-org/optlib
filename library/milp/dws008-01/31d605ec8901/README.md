# Decentralized drinking water supply design for skyscrapers

Choose riser pipe installations $x_{a}$ and pump purchases $y_{a,i}$ to minimize installation, purchase and lifetime electricity costs. The installed pipes must form a tree from the municipal supply to every pressure zone $v \in V$. In each scenario $s \in S$, pipe flows $f_{s,a}$ must meet withdrawals $d_{s,v}$, and pumps must operate within their limits while maintaining pressure heads $\ell_{v} \le h_{s,v} \le B$.

- Entry: `dws008-01/31d605ec8901`; class: Energy and utilities
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. For a given number of zones, every upward pipe is a candidate and the five pump types are fixed. The building height, a set of total withdrawals and an operating duration are random; zones are evenly spaced, pipes are priced by vertical rise, each withdrawal is split equally among the zones, and lower withdrawals get more hours.
- MIPLIB instance: [dws008-01](https://miplib.zib.de/instance_details_dws008-01.html)
- Defined by: Altherr et al. (2018), [Algorithmic Design and Resilience Assessment of Energy Efficient High-Rise Water Supply Systems](https://www.scientific.net/AMM.885.211.pdf). A publication by the authors of the publication MIPLIB cites, on the same application.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_zones` | size | 5 | 1–40 | Number of independently supplied pressure zones in the building. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 19,953 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_zones=1` | 892 | 564 |
| 0.5 | `num_zones=2` | 2,670 | 1,689 |
| 0.75 | `num_zones=4` | 8,890 | 5,622 |
| 1 | `num_zones=5` | 13,332 | 8,430 |
| 1.5 | `num_zones=8` | 31,986 | 20,220 |
| 2 | `num_zones=10` | 48,862 | 30,885 |
| 3 | `num_zones=15` | 106,592 | 67,365 |
| 4 | `num_zones=20` | 186,522 | 117,870 |
| 6 | `num_zones=30` | 412,982 | 260,955 |
| 8 | `num_zones=40` | 728,242 | 460,140 |
| 12 | `num_zones=60` | 2,432,253 | 1,535,610 |

## Generate instances

```bash
python library/generate.py dws008-01 --seeds 1-10 --out instances/
python library/generate.py dws008-01 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 1, 'unsolved': 1}, crosscheck agree, structural fidelity 0.8714.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
