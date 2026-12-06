# Maximum stable student-project allocation with project preferences

Setting $x_{i,j}=1$ assigns student $i$ to an acceptable project $j \in A_{i}$. The goal is to match as many students as possible, giving each at most one project within project capacities $c_{j}$ and lecturer capacities $d_{k}$. Stability rules out blocking pairs under the students’ and lecturers’ project rankings and cycles in which every student prefers the next student’s project to their own.

- Entry: `student-project-allocation-stable/75af31d122ab`; class: Covering, partitioning and assignment
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Projects are spread at random among lecturers, and each student's list is drawn directly, with later choices favoring projects of the lecturer who offers the first choice. Project places are spread at random, each lecturer's capacity lies between the largest and the total capacity of their projects, and lecturers rank their projects at random or by how many students list them.
- Reference: Manlove, Milne, Olaosebikan (2018). [An Integer Programming Approach to the Student-Project Allocation Problem with Preferences over Projects](https://arxiv.org/pdf/1804.09993).
- Defined by: Manlove et al. (2018), [An Integer Programming Approach to the Student-Project Allocation Problem with Preferences over Projects](https://arxiv.org/pdf/1804.09993). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `lecturer_order` | data | 1 | 0–2 | Lecturer ranking variant on the same underlying cohort. 0 selects random order, 1 ascending applicant count and 2 descending applicant count. |
| `list_setting` | difficulty | 8 | 1–10 | 1 selects variable lengths from 2 through 5. Each setting from 2 through 10 sets that exact length for every student, changing assignment choices and potential envy arcs. |
| `student_tens` | size | 3 | 2–250 | Number of groups of ten students. This gives exact integer benchmark ratios from 20 through 2500 students. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,176 variables, and the median solve over 3 seeds takes 12.89 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `student_tens=2` | 584 | 9,430 |
| 1 | `student_tens=3` | 1,176 | 14,725 |
| 1.5 | `student_tens=4` | 1,953 | 20,644 |
| 2 | `student_tens=6` | 3,790 | 31,534 |
| 3 | `student_tens=9` | 6,821 | 48,515 |
| 4 | `student_tens=12` | 10,137 | 66,070 |
| 6 | `student_tens=18` | 16,579 | 100,206 |
| 8 | `student_tens=24` | 23,471 | 135,564 |
| 12 | `student_tens=36` | 37,049 | 206,265 |
| 16 | `student_tens=48` | 49,612 | 274,899 |
| 24 | `student_tens=72` | 77,570 | 416,399 |
| 32 | `student_tens=96` | 103,875 | 553,739 |
| 48 | `student_tens=144` | 159,035 | 835,827 |
| 64 | `student_tens=192` | 212,593 | 1,113,269 |
| 96 | `student_tens=288` | 321,440 | 1,676,278 |

## Generate instances

```bash
python library/generate.py student-project-allocation-stable --seeds 1-10 --out instances/
python library/generate.py student-project-allocation-stable --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
