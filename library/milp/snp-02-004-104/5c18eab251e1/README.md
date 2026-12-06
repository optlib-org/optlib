# Multi-period supply network planning with production and shipping lots

A planner chooses weekly purchases $b_{l,p,t}$, production starts $x_{o,t}$, shipments $y_{a,p,t}$, inventories $s_{l,p,t}$ and customer deliveries $v_{d,p,t}$ to minimize operating costs and penalties for unfilled demand $u_{d,p,t}$. Material balances track when finished goods and shipments become available. Shared weekly capacities $C_{r,t}$ limit activity, and lot rules constrain selected production runs and shipments.

- Entry: `snp-02-004-104/5c18eab251e1`; class: Production, supply chain and natural resources
- Level: Scenario. Instances are built from a simulated application, following its rules. Suppliers, plants, depots and towns lie at random within four districts; each destination is linked to a local source, and further sources are drawn with a preference for nearer sites. Product stages decide what each site can make or ship, and random town contracts, baseline quantities and seasonal timing give demand penalties, weekly requests and the workloads that size capacity.
- MIPLIB instance: [snp-02-004-104](https://miplib.zib.de/instance_details_snp-02-004-104.html)
- Defined by: Gamrath et al. (2016), [Tackling Industrial-Scale Supply Chain Problems by Mixed-Integer Programming](https://optimization-online.org/wp-content/uploads/2016/11/5741.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `alternative_sources` | difficulty | 1 | 0–2 | Additional upstream districts contracted per receiving site. More contracts expand sourcing choices. |
| `capacity_factor` | difficulty | 0.95 | 0.65–1.4 | Available operating capacity relative to average local workload. Smaller values tighten shared pools. |
| `product_lines` | size | 12 | 1–96 | Number of manufactured product lines, each adding an intermediate, two finished products, plant recipes and customer assortment entries. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 144,140 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `product_lines=2` | 28,500 | 14,528 |
| 0.25 | `product_lines=3` | 40,064 | 19,104 |
| 0.5 | `product_lines=6` | 74,756 | 32,832 |
| 0.75 | `product_lines=9` | 109,448 | 46,560 |
| 1 | `product_lines=12` | 144,140 | 60,288 |
| 1.5 | `product_lines=18` | 213,524 | 87,744 |
| 2 | `product_lines=24` | 282,908 | 115,200 |
| 3 | `product_lines=36` | 421,676 | 170,112 |
| 4 | `product_lines=48` | 560,444 | 225,024 |
| 6 | `product_lines=72` | 837,980 | 334,848 |
| 8 | `product_lines=96` | 1,115,516 | 444,672 |
| 12 | `product_lines=144` | 1,670,588 | 664,320 |

## Generate instances

```bash
python library/generate.py snp-02-004-104 --seeds 1-10 --out instances/
python library/generate.py snp-02-004-104 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'unsolved': 2}, crosscheck inconclusive, structural fidelity 0.8948.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
