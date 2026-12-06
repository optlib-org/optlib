# Weighted set packing with quadratic penalties

For each candidate $j \in J$, the binary variable $x_j$ indicates whether it is selected. The objective maximizes total selected weight $\sum_{j \in J} w_j x_j^2$ minus a penalty $P$ for each overlapping pair $(j,k) \in E$ selected together. Because $P$ exceeds every weight $w_j$, the selected subsets are pairwise disjoint at every optimum.

- Entry: `set-packing-qubo/4353011126d1`; class: Covering, partitioning and assignment
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each subset contains each ground-set element independently with the same fixed probability and has a uniform integer weight from 1 to 10. Two subsets conflict exactly when they share an element.
- Reference: Glover, Kochenberger, Du (2019). [Quantum Bridge Analytics I: A Tutorial on Formulating and Using QUBO Models](https://arxiv.org/pdf/1811.11538).
- Defined by: Glover et al. (2019), [Quantum Bridge Analytics I: A Tutorial on Formulating and Using QUBO Models](https://arxiv.org/pdf/1811.11538). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `membership_intensity` | difficulty | 7 | 1.0–8.0 | Controls competition for elements. At intensity a, each membership has probability p = a/(m+a). Increasing a raises the probability that two candidates conflict. |
| `num_elements` | size | 112 | 1–768 | Number of distinct ground-set elements available to the candidate subsets. |
| `num_subsets` | size | 112 | 2–1536 | Number of independently generated, labeled candidate subsets and hence the number of binary decisions. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 112 variables, and the median solve over 3 seeds takes 14.55 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_elements=14`, `num_subsets=14` | 14 | 0 |
| 0.25 | `num_elements=28`, `num_subsets=28` | 28 | 0 |
| 0.5 | `num_elements=56`, `num_subsets=56` | 56 | 0 |
| 0.75 | `num_elements=84`, `num_subsets=84` | 84 | 0 |
| 1 | `num_elements=112`, `num_subsets=112` | 112 | 0 |
| 1.5 | `num_elements=168`, `num_subsets=168` | 168 | 0 |
| 2 | `num_elements=224`, `num_subsets=224` | 224 | 0 |
| 3 | `num_elements=336`, `num_subsets=336` | 336 | 0 |
| 4 | `num_elements=448`, `num_subsets=448` | 448 | 0 |
| 6 | `num_elements=672`, `num_subsets=672` | 672 | 0 |
| 8 | `num_elements=896`, `num_subsets=896` | 896 | 0 |
| 12 | `num_elements=1344`, `num_subsets=1344` | 1,344 | 0 |
| 16 | `num_elements=1792`, `num_subsets=1792` | 1,792 | 0 |
| 24 | `num_elements=2688`, `num_subsets=2688` | 2,688 | 0 |
| 32 | `num_elements=3584`, `num_subsets=3584` | 3,584 | 0 |
| 48 | `num_elements=5376`, `num_subsets=5376` | 5,376 | 0 |
| 64 | `num_elements=7168`, `num_subsets=7168` | 7,168 | 0 |
| 96 | `num_elements=10752`, `num_subsets=10752` | 10,752 | 0 |
| 128 | `num_elements=14336`, `num_subsets=14336` | 14,336 | 0 |
| 192 | `num_elements=21504`, `num_subsets=21504` | 21,504 | 0 |
| 256 | `num_elements=28672`, `num_subsets=28672` | 28,672 | 0 |
| 384 | `num_elements=43008`, `num_subsets=43008` | 43,008 | 0 |

## Generate instances

```bash
python library/generate.py set-packing-qubo --seeds 1-10 --out instances/
python library/generate.py set-packing-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
