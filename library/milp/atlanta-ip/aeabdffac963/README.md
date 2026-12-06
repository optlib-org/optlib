# Network capacity planning with shortest paths under router failures

Choose at most one capacity option per link using $y_{e,k}$ and set directed routing weights $w_{a}$ to minimize installation cost $\sum_{e\in E}\sum_{k\in K}c_{e,k}y_{e,k}$. In normal operation and after any single router fails, the same weights must route each surviving demand $q_{o,t,v}$ along a unique shortest path within its hop limit $g_{o,t,v}$. Total traffic in each direction must fit the installed capacity $\sum_{k\in K}C_{\ell_{a},k}y_{\ell_{a},k}$.

- Entry: `atlanta-ip/aeabdffac963`; class: Network design and telecommunications
- Level: Scenario. Instances are built from a simulated application, following its rules. Eight fixed hubs and randomly placed metro sites form a ring in geographic order, with extra links chosen by hub priority and distance. Random sending and receiving activity and the distance between sites rank the demands for volume, and reference routes in the intact network and after each single-site failure set the hop limits and capacity sizes.
- MIPLIB instance: [atlanta-ip](https://miplib.zib.de/instance_details_atlanta-ip.html)
- Defined by: Bley and Koch (2002), [Integer programming approaches to access and backbone IP-network planning](https://opus4.kobv.de/opus4-zib/files/708/ZR-02-41.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `hop_allowance` | difficulty | 1 | 0–6 | Additional hops allowed beyond the constructed restoration route. Smaller values tighten routing. |
| `metro_sites` | size | 5 | 0–40 | Number of metro backbone sites in addition to eight regional hubs. Seven gives the published 15-node scale. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 14,342 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `metro_sites=1` | 4,382 | 8,864 |
| 0.5 | `metro_sites=2` | 6,020 | 12,206 |
| 0.75 | `metro_sites=4` | 10,876 | 22,309 |
| 1 | `metro_sites=5` | 14,342 | 29,658 |
| 1.5 | `metro_sites=8` | 27,308 | 56,699 |
| 2 | `metro_sites=10` | 39,652 | 82,618 |
| 3 | `metro_sites=15` | 84,702 | 177,068 |
| 4 | `metro_sites=20` | 158,012 | 332,093 |
| 6 | `metro_sites=30` | 400,632 | 842,763 |
| 8 | `metro_sites=40` | 822,872 | 1,735,118 |
| 12 | `metro_sites=60` | 2,372,052 | 5,007,263 |

## Generate instances

```bash
python library/generate.py atlanta-ip --seeds 1-10 --out instances/
python library/generate.py atlanta-ip --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'unsolved': 2}, crosscheck inconclusive, structural fidelity 0.615.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
