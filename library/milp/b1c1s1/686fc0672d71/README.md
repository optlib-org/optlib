# Capacitated multi-level lot sizing with shared tooling

Choose production or receipt quantities $x_{i,t}$, ending inventories $s_{i,t}$, and tool setups $u_{g,t}$ to minimize holding and setup costs. The plan must meet finished-product demand $d_{i,t}$ on time and supply components when their parent items are produced. Each tooling-dependent item requires all tools in $G^{\mathrm{req}}_{i}$ to be set up and faces a per-period lot limit $L$; production and applicable setup times must fit within workstation capacity $C_r$.

- Entry: `b1c1s1/686fc0672d71`; class: Production, supply chain and natural resources
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines the problem behind b1c1s1: the submitters' report names the industrial application and its data sets but does not state the model. Instances copy the structure of the original, with its groups of variables and rows in the same proportions, and their objects follow that instance, since no source states the conditions they must meet.
- MIPLIB instance: [b1c1s1](https://miplib.zib.de/instance_details_b1c1s1.html)
- Defined by: [MIPLIB 2017 instance b1c1s1](https://miplib.zib.de/instance_details_b1c1s1.html). The original instance itself: no retrieved source states the problem, so its structure defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `demand_load` | difficulty | 0.9 | 0.6–1.0 | Maximum share of each workstation's production time available to the planted order schedule after setup time. Higher values permit heavier order books. |
| `product_pairs` | size | 8 | 1–64 | Number of pairs of finished-product variants manufactured by the plant. Each pair adds two finished goods, eight component items and two dedicated tools. |

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `product_pairs=1` | 512 | 544 |
| 0.25 | `product_pairs=2` | 992 | 1,024 |
| 0.5 | `product_pairs=4` | 1,952 | 1,984 |
| 0.75 | `product_pairs=6` | 2,912 | 2,944 |
| 1 | `product_pairs=8` | 3,872 | 3,904 |
| 1.5 | `product_pairs=12` | 5,824 | 5,888 |
| 2 | `product_pairs=16` | 7,744 | 7,808 |
| 3 | `product_pairs=24` | 11,616 | 11,712 |
| 4 | `product_pairs=32` | 15,488 | 15,616 |
| 6 | `product_pairs=48` | 23,232 | 23,424 |
| 8 | `product_pairs=64` | 30,976 | 31,232 |
| 12 | `product_pairs=96` | 46,464 | 46,848 |
| 16 | `product_pairs=128` | 61,952 | 62,464 |
| 24 | `product_pairs=192` | 92,928 | 93,696 |
| 32 | `product_pairs=256` | 123,904 | 124,928 |
| 48 | `product_pairs=384` | 185,856 | 187,392 |
| 64 | `product_pairs=512` | 247,808 | 249,856 |
| 96 | `product_pairs=768` | 371,712 | 374,784 |

## Generate instances

```bash
python library/generate.py b1c1s1 --seeds 1-10 --out instances/
python library/generate.py b1c1s1 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 1.0.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
