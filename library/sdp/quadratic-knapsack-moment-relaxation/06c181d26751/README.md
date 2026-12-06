# Second-order Lasserre moment relaxation of quadratic knapsack

The relaxation chooses moments $y_{\alpha}$ through degree four to maximize an upper bound on knapsack profit, with $p_{i,j}$ rewarding individual items and pairs selected together. The moments satisfy binary selection identities and define two positive semidefinite matrices, one for moment consistency and one for the capacity constraint with item weights $w_i$ and capacity $c$.

- Entry: `quadratic-knapsack-moment-relaxation/06c181d26751`; class: Packing, cutting and knapsack
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines this problem; its own problem statement does. Item weights are drawn uniformly among the integer vectors with entries from 1 to 50 and a set total that grows with the number of items; a fixed share, about half, of the item and pair positions gets a uniform profit from 1 to 100, and the rest are zero; and the capacity is the given fraction of the total weight, rounded, but at least 50.
- Reference: Lasserre (2001). [Global Optimization with Polynomials and the Problem of Moments](https://doi.org/10.1137/s1052623400366802). SIAM Journal on Optimization 11, 796–817.
- Defined by: Its own problem statement; no available source defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `capacity_fraction` | difficulty | 0.45 | 0.25–0.85 | Target capacity as a fraction of total item weight, subject to the benchmark's 50-unit capacity floor. Smaller values tighten the packing constraint until the floor binds. |
| `n` | size | 11 | 4–136 | Number of knapsack items. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 4,523 variables, and the median solve over 3 seeds takes 11.85 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=4` | 204 | 255 |
| 0.5 | `n=6` | 643 | 770 |
| 0.75 | `n=8` | 1,574 | 1,800 |
| 1 | `n=11` | 4,523 | 4,875 |
| 1.5 | `n=16` | 16,778 | 16,830 |
| 2 | `n=22` | 53,451 | 50,646 |
| 3 | `n=33` | 243,949 | 217,175 |
| 4 | `n=44` | 731,744 | 628,245 |
| 6 | `n=66` | 3,514,953 | 2,898,755 |

## Generate instances

```bash
python library/generate.py quadratic-knapsack-moment-relaxation --seeds 1-10 --out instances/
python library/generate.py quadratic-knapsack-moment-relaxation --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
