# Sparse binary quadratic maximization with nonempty selection

Choose $x_{i} \in \{0,1\}$ for each item $i \in I$, with $\sum_{i \in I} x_{i} \ge 1$ requiring at least one selection. Maximize the sum of individual contributions $q_{i,i}$ from selected items and interaction contributions $2q_{i,j}$ from pairs $(i,j) \in P$ whose items are both selected. Most pairs contribute zero.

- Entry: `qubo-beasley-cover/0f1c064db52f`; class: Mathematical problem classes
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines this problem; its own problem statement does. Random diagonal and upper-triangle positions, in numbers fitted to QPLIB_0752, each get twice a uniform integer from −100 to 100, so every nonzero coefficient is an even integer in [−200, 200].
- Reference: Furini, Traversi, Belotti, Frangioni, Gleixner, Gould, Liberti, Lodi, Misener, Mittelmann, Sahinidis, Vigerske, Wiegele (2018). [QPLIB: a library of quadratic programming instances](https://doi.org/10.1007/s12532-018-0147-4). Mathematical Programming Computation 11, 237–265.
- Defined by: Its own problem statement; no available source defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_variables` | size | 128 | 20–2000 | Number of selectable indices. Increasing it grows the selection vector and the number of possible pair interactions. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 128 variables, and the median solve over 3 seeds takes 13.02 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_variables=20` | 20 | 1 |
| 0.25 | `num_variables=32` | 32 | 1 |
| 0.5 | `num_variables=64` | 64 | 1 |
| 0.75 | `num_variables=96` | 96 | 1 |
| 1 | `num_variables=128` | 128 | 1 |
| 1.5 | `num_variables=192` | 192 | 1 |
| 2 | `num_variables=256` | 256 | 1 |
| 3 | `num_variables=384` | 384 | 1 |
| 4 | `num_variables=512` | 512 | 1 |
| 6 | `num_variables=768` | 768 | 1 |
| 8 | `num_variables=1024` | 1,024 | 1 |
| 12 | `num_variables=1536` | 1,536 | 1 |
| 16 | `num_variables=2048` | 2,048 | 1 |
| 24 | `num_variables=3072` | 3,072 | 1 |
| 32 | `num_variables=4096` | 4,096 | 1 |
| 48 | `num_variables=6144` | 6,144 | 1 |
| 64 | `num_variables=8192` | 8,192 | 1 |

## Generate instances

```bash
python library/generate.py qubo-beasley-cover --seeds 1-10 --out instances/
python library/generate.py qubo-beasley-cover --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
