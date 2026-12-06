# Maximum satisfiability with three literals per clause

For each $j \in J$, the bits $x_{2j}$ and $x_{2j+1}$ select its positive and negative literals. Minimizing over the auxiliary bit $x_{2n+k}$ for each clause $k \in K$ gives a reward of one whenever a selected literal satisfies the clause. The quadratic objective penalizes selecting both signs by $m+1$, so its unconstrained binary minimum equals the negative of the maximum number of satisfied clauses.

- Entry: `max-3-sat-qubo/cc6b6748d1de`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. For n variables there are ⌈4.2n⌉ clauses, each over three distinct variables drawn uniformly, with each literal negated independently with probability one half. The QUBO coefficients follow from the clause count and which literals occur together or separately in the formula.
- Reference: Nüßlein, Zielinski, Gabor, Linnhoff-Popien, Feld (2023). [Solving (Max) 3-SAT via Quadratic Unconstrained Binary Optimization](https://arxiv.org/pdf/2302.03536).
- Defined by: Nüßlein et al. (2023), [Solving (Max) 3-SAT via Quadratic Unconstrained Binary Optimization](https://arxiv.org/pdf/2302.03536). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_variables` | size | 34 | 3–400 | Number of Boolean variables from which clauses are drawn. Three is the smallest size admitting a clause on three distinct variables. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 211 variables, and the median solve over 3 seeds takes 20.25 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_variables=4` | 25 | 0 |
| 0.25 | `num_variables=8` | 50 | 0 |
| 0.5 | `num_variables=17` | 106 | 0 |
| 0.75 | `num_variables=26` | 162 | 0 |
| 1 | `num_variables=34` | 211 | 0 |
| 1.5 | `num_variables=51` | 317 | 0 |
| 2 | `num_variables=68` | 422 | 0 |
| 3 | `num_variables=102` | 633 | 0 |
| 4 | `num_variables=136` | 844 | 0 |
| 6 | `num_variables=204` | 1,265 | 0 |
| 8 | `num_variables=272` | 1,687 | 0 |
| 12 | `num_variables=408` | 2,530 | 0 |
| 16 | `num_variables=544` | 3,373 | 0 |
| 24 | `num_variables=816` | 5,060 | 0 |
| 32 | `num_variables=1088` | 6,746 | 0 |
| 48 | `num_variables=1632` | 10,119 | 0 |
| 64 | `num_variables=2176` | 13,492 | 0 |
| 96 | `num_variables=3264` | 20,237 | 0 |
| 128 | `num_variables=4352` | 26,983 | 0 |
| 192 | `num_variables=6528` | 40,474 | 0 |
| 256 | `num_variables=8704` | 53,965 | 0 |
| 384 | `num_variables=13056` | 80,948 | 0 |
| 512 | `num_variables=17408` | 107,930 | 0 |
| 768 | `num_variables=26112` | 161,895 | 0 |
| 1024 | `num_variables=34816` | 215,860 | 0 |

## Generate instances

```bash
python library/generate.py max-3-sat-qubo --seeds 1-10 --out instances/
python library/generate.py max-3-sat-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
