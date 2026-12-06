# Market sharing with indivisible customer accounts

The binary decision $x_{j}$ assigns each account $j \in J$ and all its purchases to one of two distributors. For each product $i \in I$, the designated distributor’s volume $\sum_{j \in J} a_{j,i} x_{j}$ cannot exceed the target $t_{i}$, half the total product volume rounded down. The objective minimizes the total shortfall $\sum_{i \in I} s_{i}$ from these targets.

- Entry: `markshare-4-0/d3ae3bcb599b`; class: Statistics, finance and machine learning
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines the problem behind markshare_4_0: MIPLIB names G. Cornuéjols and M. Dawande as submitters and reports 30 binary variables, 4 continuous variables and 4 constraints, with no reference or application, and the banker's portfolio problem of Louveaux and Wolsey is a variant of market sharing with its own requirements, deviation objective and data rules. Instances copy the structure of the original, with its groups of variables and rows in the same proportions, so the split, its targets and its objective follow that instance. Each product's target is half its total sales, rounded down.
- MIPLIB instance: [markshare_4_0](https://miplib.zib.de/instance_details_markshare_4_0.html)
- Defined by: [MIPLIB 2017 instance markshare_4_0](https://miplib.zib.de/instance_details_markshare_4_0.html). The original instance itself: no retrieved source states the problem, so its structure defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n_accounts` | size | 30 | 4–240 | Number of customer baskets that can be assigned independently. |
| `n_products` | size | 4 | 1–32 | Number of product targets that the same account allocation must satisfy. |

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n_accounts=4`, `n_products=1` | 5 | 1 |
| 0.25 | `n_accounts=8`, `n_products=1` | 9 | 1 |
| 0.5 | `n_accounts=15`, `n_products=2` | 17 | 2 |
| 0.75 | `n_accounts=22`, `n_products=3` | 25 | 3 |
| 1 | `n_accounts=30`, `n_products=4` | 34 | 4 |
| 1.5 | `n_accounts=45`, `n_products=6` | 51 | 6 |
| 2 | `n_accounts=60`, `n_products=8` | 68 | 8 |
| 3 | `n_accounts=90`, `n_products=12` | 102 | 12 |
| 4 | `n_accounts=120`, `n_products=16` | 136 | 16 |
| 6 | `n_accounts=180`, `n_products=24` | 204 | 24 |
| 8 | `n_accounts=240`, `n_products=32` | 272 | 32 |
| 12 | `n_accounts=360`, `n_products=48` | 408 | 48 |
| 16 | `n_accounts=480`, `n_products=64` | 544 | 64 |
| 24 | `n_accounts=720`, `n_products=96` | 816 | 96 |
| 32 | `n_accounts=960`, `n_products=128` | 1,088 | 128 |
| 48 | `n_accounts=1440`, `n_products=192` | 1,632 | 192 |
| 64 | `n_accounts=1920`, `n_products=256` | 2,176 | 256 |
| 96 | `n_accounts=2880`, `n_products=384` | 3,264 | 384 |
| 128 | `n_accounts=3840`, `n_products=512` | 4,352 | 512 |
| 192 | `n_accounts=5760`, `n_products=768` | 6,528 | 768 |
| 256 | `n_accounts=7680`, `n_products=1024` | 8,704 | 1,024 |
| 384 | `n_accounts=11520`, `n_products=1536` | 13,056 | 1,536 |

## Generate instances

```bash
python library/generate.py markshare-4-0 --seeds 1-10 --out instances/
python library/generate.py markshare-4-0 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 1.0.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
