# Sparse convex quadratic programming with modular indexing

Choose bounded real values $x_{j}$ to minimize $\sum_{i \in G} \frac{w_{i}}{2s_{i}^{2}} g_{i}^{2}$, where each $g_{i}$ is a bounded, scaled three-term sum. Modular indexing selects the entries of each sum and each required balance equation $\sum_{k \in K} b_{k} x_{C_{i,k}} = r_{i}$ for $i \in R$.

- Entry: `cvxqp-structured-synthetic/54a8ea8bc0a2`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Fixed modular formulas in the number of variables decide the three variable occurrences in each squared sum and each equality. Each squared sum is weighted by half its group number, and the coefficients inside the sums, the equality coefficients and right-hand sides, and the variable bounds are fixed. Nothing is random.
- Reference: Gould (1995). [CVXQP3](https://bitbucket.org/optrove/sif/raw/master/CVXQP3.SIF).
- Defined by: Gould (1995), [CVXQP3](https://bitbucket.org/optrove/sif/raw/master/CVXQP3.SIF). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n` | size | 9067 | 10–80000 | Number of variables and objective groups. It also determines the number of equalities. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 18,134 variables, and the median solve over 3 seeds takes 10.89 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=1133` | 2,266 | 1,982 |
| 0.25 | `n=2267` | 4,534 | 3,965 |
| 0.5 | `n=4534` | 9,068 | 7,933 |
| 0.75 | `n=6800` | 13,600 | 11,900 |
| 1 | `n=9067` | 18,134 | 15,865 |
| 1.5 | `n=13600` | 27,200 | 23,800 |
| 2 | `n=18134` | 36,268 | 31,733 |
| 3 | `n=27201` | 54,402 | 47,601 |
| 4 | `n=36268` | 72,536 | 63,469 |
| 6 | `n=54402` | 108,804 | 95,202 |
| 8 | `n=72536` | 145,072 | 126,938 |
| 12 | `n=108804` | 217,608 | 190,407 |
| 16 | `n=145072` | 290,144 | 253,876 |
| 24 | `n=217608` | 435,216 | 380,814 |

## Generate instances

```bash
python library/generate.py cvxqp-structured-synthetic --seeds 1-10 --out instances/
python library/generate.py cvxqp-structured-synthetic --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
