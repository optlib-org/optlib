# Maximum two-literal satisfiability

Choose a truth value $x_{i} \in \{0,1\}$ for each $i \in I$, using the same value wherever $i$ appears. Each two-literal clause contributes a quadratic penalty of one if both literals are false and zero otherwise. Minimizing the total penalty maximizes the number of satisfied clause occurrences, counting repeated clauses separately.

- Entry: `max-2-sat-qubo/a064de9a670b`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The number of clauses is the number of variables times the clause density, rounded down. Each clause has a pair of distinct variables drawn uniformly at random and a fair coin flip for each negation, independently of the other clauses, so clauses can repeat.
- Reference: Glover, Kochenberger, Du (2019). [Quantum Bridge Analytics I: A Tutorial on Formulating and Using QUBO Models](https://arxiv.org/pdf/1811.11538).
- Defined by: Glover et al. (2019), [Quantum Bridge Analytics I: A Tutorial on Formulating and Using QUBO Models](https://arxiv.org/pdf/1811.11538). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `clause_density` | difficulty | 8 | 0.5–8.0 | Requested clauses per variable, c. The range spans both sides of the random 2-SAT threshold at c = 1. |
| `num_variables` | size | 96 | 2–2048 | Number of Boolean variables available for clause sampling and truth assignment. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 96 variables, and the median solve over 3 seeds takes 14.1 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_variables=12` | 12 | 0 |
| 0.25 | `num_variables=24` | 24 | 0 |
| 0.5 | `num_variables=48` | 48 | 0 |
| 0.75 | `num_variables=72` | 72 | 0 |
| 1 | `num_variables=96` | 96 | 0 |
| 1.5 | `num_variables=144` | 144 | 0 |
| 2 | `num_variables=192` | 192 | 0 |
| 3 | `num_variables=288` | 288 | 0 |
| 4 | `num_variables=384` | 384 | 0 |
| 6 | `num_variables=576` | 576 | 0 |
| 8 | `num_variables=768` | 768 | 0 |
| 12 | `num_variables=1152` | 1,152 | 0 |
| 16 | `num_variables=1536` | 1,536 | 0 |
| 24 | `num_variables=2304` | 2,304 | 0 |
| 32 | `num_variables=3072` | 3,072 | 0 |
| 48 | `num_variables=4608` | 4,608 | 0 |
| 64 | `num_variables=6144` | 6,144 | 0 |
| 96 | `num_variables=9216` | 9,216 | 0 |
| 128 | `num_variables=12288` | 12,288 | 0 |
| 192 | `num_variables=18432` | 18,432 | 0 |
| 256 | `num_variables=24576` | 24,576 | 0 |
| 384 | `num_variables=36864` | 36,864 | 0 |
| 512 | `num_variables=49152` | 49,152 | 0 |
| 768 | `num_variables=73728` | 73,728 | 0 |
| 1024 | `num_variables=98304` | 98,304 | 0 |

## Generate instances

```bash
python library/generate.py max-2-sat-qubo --seeds 1-10 --out instances/
python library/generate.py max-2-sat-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
