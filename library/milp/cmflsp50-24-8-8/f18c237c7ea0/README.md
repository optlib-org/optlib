# Capacitated multi-family lot sizing

For each item $i$ and interval $(s,e)$, choose the fraction $x_{i,s,e}$ or $w_{i,s,e}$ of each order in the interval to produce in period $s$. Production requires an item setup $y_{i,s}$ and a shared family setup $z_{\phi_i,s}$. The goal is to minimize holding and setup costs while meeting demand $d_{i,r}$ on time and keeping total production and setup time within each period’s capacity $C$.

- Entry: `cmflsp50-24-8-8/f18c237c7ea0`; class: Production, supply chain and natural resources
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines the problem behind cmflsp50-24-8-8: the lot-sizing papers define one family of items with a joint setup, but none states the setups needed when items of several families are made in one period. Instances copy the structure of the original, with its groups of variables and rows in the same proportions, and their objects follow that instance, since no source states the conditions they must meet.
- MIPLIB instance: [cmflsp50-24-8-8](https://miplib.zib.de/instance_details_cmflsp50-24-8-8.html)
- Defined by: [MIPLIB 2017 instance cmflsp50-24-8-8](https://miplib.zib.de/instance_details_cmflsp50-24-8-8.html). The original instance itself: no retrieved source states the problem, so its structure defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `items` | size | 50 | 4–400 | Number of distinct products sharing the line. Family count grows with the product assortment. |
| `utilization` | difficulty | 0.95 | 0.7–0.95 | Fraction of the fixed 1722.2 line-minutes available as the peak workload budget for the planted calendar. Raw workloads below the budget retain their original scale. |

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `items=6` | 1,968 | 443 |
| 0.25 | `items=12` | 3,936 | 863 |
| 0.5 | `items=25` | 8,196 | 1,771 |
| 0.75 | `items=38` | 12,456 | 2,681 |
| 1 | `items=50` | 16,392 | 3,520 |
| 1.5 | `items=75` | 24,588 | 5,267 |
| 2 | `items=100` | 32,784 | 7,016 |
| 3 | `items=150` | 49,176 | 10,512 |
| 4 | `items=200` | 65,568 | 14,008 |
| 6 | `items=300` | 98,352 | 21,000 |
| 8 | `items=400` | 131,136 | 27,992 |
| 12 | `items=600` | 196,704 | 41,976 |
| 16 | `items=800` | 262,272 | 55,960 |
| 24 | `items=1200` | 393,408 | 83,928 |

## Generate instances

```bash
python library/generate.py cmflsp50-24-8-8 --seeds 1-10 --out instances/
python library/generate.py cmflsp50-24-8-8 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9929.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
