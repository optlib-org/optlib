# Retail prepack optimization

Choose how many shirts $y_{b,i}$ of each size and color $i \in I$ go into each shared box design $b \in B$, and how many whole boxes $x_{b,s}$ of each design to send to each store $s \in S$. Each design must exactly fill a selected capacity $C_k$. Minimize total shortage and excess penalties $\sum_{i\in I}\sum_{s\in S}(\alpha u_{i,s}+\beta o_{i,s})$ relative to demand $r_{i,s}$, subject to the excess limit $o_{i,s}\le d_{i,s}$.

- Entry: `allcolor10/6ca6c6406cc2`; class: Production, supply chain and natural resources
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Stores are sampled from a generated pool in which demand for each of the 24 shirt varieties comes from ranking scores, built from random store volumes, color and size preferences and product-level variation, against the demand frequencies of the original instance. Box capacities are 4, 6, 8 and 10 shirts, and four randomly chosen varieties may exceed demand by one shirt per store.
- MIPLIB instance: [allcolor10](https://miplib.zib.de/instance_details_allcolor10.html)
- Defined by: Fischetti et al. (2014), [Mixed-Integer Linear Programming Heuristics for the PrePack Optimization Problem](http://www.dei.unipd.it/~salvagni/pdf/prepack.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_stores` | size | 2 | 1–80 | Number of retail stores served together by the shared configurations. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,288 variables, and the median solve over 3 seeds takes 14.89 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_stores=1` | 1,840 | 3,427 |
| 0.75 | `num_stores=2` | 3,288 | 6,825 |
| 1.5 | `num_stores=3` | 4,736 | 10,223 |
| 2 | `num_stores=4` | 6,184 | 13,621 |
| 3 | `num_stores=6` | 9,080 | 20,419 |
| 4 | `num_stores=8` | 11,976 | 27,217 |
| 6 | `num_stores=12` | 17,768 | 40,810 |
| 8 | `num_stores=16` | 23,560 | 54,404 |
| 12 | `num_stores=24` | 35,144 | 81,590 |
| 16 | `num_stores=32` | 46,728 | 108,780 |
| 24 | `num_stores=48` | 69,896 | 163,155 |
| 32 | `num_stores=64` | 93,064 | 217,534 |
| 48 | `num_stores=96` | 139,400 | 326,285 |
| 64 | `num_stores=128` | 185,736 | 435,033 |
| 96 | `num_stores=192` | 278,408 | 652,531 |
| 128 | `num_stores=256` | 371,080 | 870,043 |

## Generate instances

```bash
python library/generate.py allcolor10 --seeds 1-10 --out instances/
python library/generate.py allcolor10 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9814.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
