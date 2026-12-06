# Balanced academic curriculum scheduling with squared load deviations

Binary assignments $x_{i,j}$ place each course $i \in I$ in exactly one period $j \in J$, with $a$ taught before $b$ for every prerequisite pair $(a,b) \in P$. Each period must contain between $\underline{k}$ and $\bar{k}$ courses, and its credit load must satisfy $\underline{\ell} \le \ell_j \le \bar{\ell}$. The objective minimizes $\sum_{j \in J}(m\ell_j-W)^2$, penalizing squared deviations from the average load of $W/m$ credits per period.

- Entry: `balanced-academic-curriculum-squared/695a36d818a8`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. There are five courses per period on average, each with a random credit value from 1 to 5 and a random preliminary period, and prerequisites are sampled independently from earlier to later courses in consecutive preliminary periods. Course groups are split to fill any empty periods, and the course-count and credit-load bounds are widened where needed to admit the resulting schedule.
- Reference: Monette, Schaus, Zampelli, Deville, Dupont (2007). [A CP Approach to the Balanced Academic Curriculum Problem](https://research.dial.uclouvain.be/bitstreams/8afa2058-d310-427e-8a17-2a176e6b28d3/download).
- Defined by: Monette et al. (2007), [A CP Approach to the Balanced Academic Curriculum Problem](https://research.dial.uclouvain.be/bitstreams/8afa2058-d310-427e-8a17-2a176e6b28d3/download). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_periods` | size | 26 | 2–96 | Number of academic periods. Each additional period increases the curriculum by five distinct courses. |
| `prerequisite_probability` | difficulty | 0.14 | 0.0–0.5 | Probability of a prerequisite for each eligible ordered pair. Higher values impose more precedence restrictions. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,406 variables, and the median solve over 3 seeds takes 12.33 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_periods=3` | 48 | 27 |
| 0.25 | `num_periods=6` | 186 | 168 |
| 0.5 | `num_periods=13` | 858 | 721 |
| 0.75 | `num_periods=20` | 2,020 | 1,380 |
| 1 | `num_periods=26` | 3,406 | 2,470 |
| 1.5 | `num_periods=39` | 7,644 | 5,382 |
| 2 | `num_periods=52` | 13,572 | 9,074 |
| 3 | `num_periods=78` | 30,498 | 21,723 |
| 4 | `num_periods=104` | 54,184 | 38,064 |
| 6 | `num_periods=156` | 121,836 | 79,872 |
| 8 | `num_periods=208` | 216,528 | 149,968 |
| 12 | `num_periods=312` | 487,032 | 342,576 |

## Generate instances

```bash
python library/generate.py balanced-academic-curriculum-squared --seeds 1-10 --out instances/
python library/generate.py balanced-academic-curriculum-squared --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
