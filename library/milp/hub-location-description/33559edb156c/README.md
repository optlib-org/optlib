# Uncapacitated single-allocation hub median

Choose exactly $p$ nodes from $N$ as hubs. Each node $i \in N$ uses one open hub $k$ for both collection and delivery, as indicated by $x_{i,k}$, and hubs have no capacity limit. Minimize the total cost of routing demand $w_{i,j}$, including collection, delivery, and discounted direct transfer between the assigned hubs when they differ.

- Entry: `hub-location-description/33559edb156c`; class: Location and layout
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Every node is a candidate hub with two random integer coordinates. The unit cost between two nodes is their straight-line distance, and every ordered pair, a node with itself included, has an independent random integer flow from 0 to 99.
- Reference: Benaini, Berrajaa, Boukachour, Oudani (2017). [Solving the Uncapacitated Single Allocation p-Hub Median Problem on GPU](https://arxiv.org/pdf/1704.06258).
- Defined by: Benaini et al. (2017), [Solving the Uncapacitated Single Allocation p-Hub Median Problem on GPU](https://arxiv.org/pdf/1704.06258). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `hub_share` | difficulty | 0.2 | 0.0–1.0 | Sets the exact hub budget to 1 + floor((n−1) hub_share). The endpoints give one hub and all hubs. |
| `num_nodes` | size | 12 | 2–100 | Number of demand nodes and candidate sites. The maximum reaches the first Urand size in Table 3. |
| `transfer_factor` | data | 0.5 | 0.0–1.0 | Fraction of the base transport rate charged on the inter-hub leg. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,728 variables, and the median solve over 3 seeds takes 12.71 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_nodes=2` | 8 | 13 |
| 0.25 | `num_nodes=3` | 27 | 28 |
| 0.5 | `num_nodes=6` | 216 | 109 |
| 0.75 | `num_nodes=9` | 729 | 244 |
| 1 | `num_nodes=12` | 1,728 | 433 |
| 1.5 | `num_nodes=18` | 5,832 | 973 |
| 2 | `num_nodes=24` | 13,824 | 1,729 |
| 3 | `num_nodes=36` | 46,656 | 3,889 |
| 4 | `num_nodes=48` | 110,592 | 6,913 |
| 6 | `num_nodes=72` | 373,248 | 15,553 |
| 8 | `num_nodes=96` | 884,736 | 27,649 |
| 12 | `num_nodes=144` | 2,985,984 | 62,209 |

## Generate instances

```bash
python library/generate.py hub-location-description --seeds 1-10 --out instances/
python library/generate.py hub-location-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
