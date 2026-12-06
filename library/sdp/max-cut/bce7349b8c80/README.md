# Goemans-Williamson semidefinite relaxation of maximum cut

The model chooses a positive semidefinite matrix whose entries $X_{i,j}$ represent inner products between vertex vectors, with $X_{i,i}=1$ for every $i\in V$ so each vector has unit length. Maximizing $\frac{1}{2}\sum_{(i,j)\in E}w_{i,j}(1-X_{i,j})$ rewards separation across heavier edges and gives an upper bound on the maximum cut weight.

- Entry: `max-cut/bce7349b8c80`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The vertex count fixes the number of edges, which are that many distinct vertex pairs sampled uniformly without replacement, each of weight one. At 5,000 vertices this gives 6,250 edges, half the 12,498 edges stated for G55.
- Reference: Goemans, Williamson (1995). [Improved Approximation Algorithms for Maximum Cut and Satisfiability Problems Using Semidefinite Programming](https://math.mit.edu/~goemans/PAPERS/maxcut-jacm.pdf).
- Defined by: Goemans and Williamson (1995), [Improved Approximation Algorithms for Maximum Cut and Satisfiability Problems Using Semidefinite Programming](https://math.mit.edu/~goemans/PAPERS/maxcut-jacm.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_vertices` | size | 460 | 100–16000 | Number of vertices in the simulated graph. It sets the Gram matrix order and the number of diagonal equalities. Set it to 5000 for the G55 reference dimensions. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 106,030 variables, and the median solve over 3 seeds takes 3.07 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_vertices=100` | 5,050 | 100 |
| 0.25 | `num_vertices=115` | 6,670 | 115 |
| 0.5 | `num_vertices=230` | 26,565 | 230 |
| 0.75 | `num_vertices=345` | 59,685 | 345 |
| 1 | `num_vertices=460` | 106,030 | 460 |
| 1.5 | `num_vertices=690` | 238,395 | 690 |
| 2 | `num_vertices=920` | 423,660 | 920 |
| 3 | `num_vertices=1380` | 952,890 | 1,380 |
| 4 | `num_vertices=1840` | 1,693,720 | 1,840 |
| 6 | `num_vertices=2760` | 3,810,180 | 2,760 |

## Generate instances

```bash
python library/generate.py max-cut --seeds 1-10 --out instances/
python library/generate.py max-cut --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
