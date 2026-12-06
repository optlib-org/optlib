# Unconstrained binary quadratic maximization

Each binary decision $x_{i}$ indicates whether item $i \in I$ is selected, and every subset is feasible. The objective maximizes the total value of the selection, counting $d_{i}$ for each selected item and $2c_{i,j}$ for each pair $(i,j) \in E$ whose two items are selected.

- Entry: `qubo-billionnet-elloumi/3eb0a3108c9f`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each variable has a uniform random integer weight from −100 to 100. Each pair interacts with probability equal to the chosen density, with a weight drawn uniformly from the nonzero integers from −50 to 50 and placed in both halves of the matrix.
- Reference: Wiegele (2007). [Biq Mac Library - A collection of Max-Cut and quadratic 0-1 programming instances of medium size](https://biqmac.aau.at/biqmaclib.pdf).
- Defined by: Wiegele (2007), [Biq Mac Library - A collection of Max-Cut and quadratic 0-1 programming instances of medium size](https://biqmac.aau.at/biqmaclib.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `density` | difficulty | 1.0 | 0.1–1.0 | Probability that an unordered pair has a nonzero interaction. The expected number of pair terms is density × n(n−1)/2. |
| `n` | size | 48 | 32–960 | Number of binary decisions and order of the coefficient matrix. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 48 variables, and the median solve over 3 seeds takes 61.14 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=32` | 32 | 0 |
| 0.75 | `n=36` | 36 | 0 |
| 1 | `n=48` | 48 | 0 |
| 1.5 | `n=72` | 72 | 0 |
| 2 | `n=96` | 96 | 0 |
| 3 | `n=144` | 144 | 0 |
| 4 | `n=192` | 192 | 0 |
| 6 | `n=288` | 288 | 0 |
| 8 | `n=384` | 384 | 0 |
| 12 | `n=576` | 576 | 0 |
| 16 | `n=768` | 768 | 0 |
| 24 | `n=1152` | 1,152 | 0 |
| 32 | `n=1536` | 1,536 | 0 |
| 48 | `n=2304` | 2,304 | 0 |
| 64 | `n=3072` | 3,072 | 0 |
| 96 | `n=4608` | 4,608 | 0 |

## Generate instances

```bash
python library/generate.py qubo-billionnet-elloumi --seeds 1-10 --out instances/
python library/generate.py qubo-billionnet-elloumi --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
