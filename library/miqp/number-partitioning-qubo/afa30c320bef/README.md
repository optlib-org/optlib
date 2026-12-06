# Number partitioning

For each $i \in I$, the binary decision $x_i$ assigns the entire positive integer $a_i$ to one of two groups. The goal is to minimize $d^2$, where $d$ is the difference between the group sums.

- Entry: `number-partitioning-qubo/afa30c320bef`; class: Covering, partitioning and assignment
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each of the n numbers is an independent uniform integer from 1 to 2^b, so values can repeat. The numbers and their sum give every coefficient of the squared difference between the two group sums.
- Reference: Mertens (2003). [The Easiest Hard Problem: Number Partitioning](https://arxiv.org/pdf/cond-mat/0310317).
- Defined by: Mertens (2003), [The Easiest Hard Problem: Number Partitioning](https://arxiv.org/pdf/cond-mat/0310317). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `b` | difficulty | 16 | 1–16 | Exponent of the inclusive sampling endpoint. At fixed n, raising b increases κ and generally makes perfect partitions scarcer. |
| `n` | size | 21 | 2–600 | Number of entries to partition. Each additional entry adds one decision and couples it to every earlier entry. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 64 variables, and the median solve over 3 seeds takes 21.8 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=3` | 10 | 7 |
| 0.25 | `n=5` | 16 | 11 |
| 0.5 | `n=10` | 31 | 21 |
| 0.75 | `n=16` | 49 | 33 |
| 1 | `n=21` | 64 | 43 |
| 1.5 | `n=32` | 97 | 65 |
| 2 | `n=42` | 127 | 85 |
| 3 | `n=63` | 190 | 127 |
| 4 | `n=84` | 253 | 169 |
| 6 | `n=126` | 379 | 253 |
| 8 | `n=168` | 505 | 337 |
| 12 | `n=252` | 757 | 505 |
| 16 | `n=336` | 1,009 | 673 |
| 24 | `n=504` | 1,513 | 1,009 |
| 32 | `n=672` | 2,017 | 1,345 |
| 48 | `n=1008` | 3,025 | 2,017 |
| 64 | `n=1344` | 4,033 | 2,689 |
| 96 | `n=2016` | 6,049 | 4,033 |
| 128 | `n=2688` | 8,065 | 5,377 |
| 192 | `n=4032` | 12,097 | 8,065 |
| 256 | `n=5376` | 16,129 | 10,753 |
| 384 | `n=8064` | 24,193 | 16,129 |
| 512 | `n=10752` | 32,257 | 21,505 |
| 768 | `n=16128` | 48,385 | 32,257 |
| 1024 | `n=21504` | 64,513 | 43,009 |

## Generate instances

```bash
python library/generate.py number-partitioning-qubo --seeds 1-10 --out instances/
python library/generate.py number-partitioning-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
