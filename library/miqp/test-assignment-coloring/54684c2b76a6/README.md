# Exam seating and variant assignment

Binary decisions $x_{d,v}$ assign each desk $d \in I$ exactly one option $v \in O$, either an exam variant $v \in V$ or the empty option $v=0$, with exactly $N$ desks occupied. The objective minimizes the total penalty over occupied desk pairs $(i,j) \in E$, weighting the similarity $S_{a,b}$ of the assigned variants by the desks’ proximity $w_{i,j}$.

- Entry: `test-assignment-coloring/54684c2b76a6`; class: Covering, partitioning and assignment
- Level: Scenario. Instances are built from a simulated application, following its rules. Desks sit in two classroom sections with randomly staggered rows, and the distance between two desks decides whether the pair counts and how much it weighs. Each exam variant has three questions in a fixed pattern, and the number of questions two variants share gives their similarity.
- Reference: Duives, Lodi, Malaguti (2013). [Test-assignment: a quadratic coloring problem](https://research.utwente.nl/en/publications/2eb62275-3cbd-4d64-b2dd-c50cd17e41cd).
- Defined by: Duives et al. (2013), [Test-assignment: a quadratic coloring problem](https://research.utwente.nl/en/publications/2eb62275-3cbd-4d64-b2dd-c50cd17e41cd). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `attendance_fraction` | difficulty | 0.84 | 0.0–1.0 | Fraction of desks required for students, rounded to the nearest whole desk with ties upward. Full attendance leaves only variant assignments to choose. |
| `num_desks` | size | 36 | 4–632 | Number of desks in the classroom. |
| `num_variants` | size | 3 | 1–24 | Number of real exam variants available to the instructor. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 144 variables, and the median solve over 3 seeds takes 88.19 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_desks=4`, `num_variants=1` | 8 | 5 |
| 0.25 | `num_desks=9`, `num_variants=1` | 18 | 10 |
| 0.5 | `num_desks=18`, `num_variants=2` | 54 | 19 |
| 0.75 | `num_desks=27`, `num_variants=2` | 81 | 28 |
| 1 | `num_desks=36`, `num_variants=3` | 144 | 37 |
| 1.5 | `num_desks=54`, `num_variants=4` | 270 | 55 |
| 2 | `num_desks=72`, `num_variants=6` | 504 | 73 |
| 3 | `num_desks=108`, `num_variants=9` | 1,080 | 109 |
| 4 | `num_desks=144`, `num_variants=12` | 1,872 | 145 |
| 6 | `num_desks=216`, `num_variants=18` | 4,104 | 217 |
| 8 | `num_desks=288`, `num_variants=24` | 7,200 | 289 |
| 12 | `num_desks=432`, `num_variants=36` | 15,984 | 433 |
| 16 | `num_desks=576`, `num_variants=48` | 28,224 | 577 |
| 24 | `num_desks=864`, `num_variants=72` | 63,072 | 865 |

## Generate instances

```bash
python library/generate.py test-assignment-coloring --seeds 1-10 --out instances/
python library/generate.py test-assignment-coloring --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
