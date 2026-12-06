# Soft-margin support vector machine training in dual form

Training chooses a dual coefficient $\alpha_{i}$ for each example $i \in I$ to minimize a convex quadratic term based on label-weighted kernel similarities $q_{i,j}$ minus the total weight $\sum_{i \in I}\alpha_{i}$. Each coefficient satisfies $0 \le \alpha_{i} \le C$, and the class labels $y_{i}$ enforce equal total weight across the two classes through $\sum_{i \in I} y_{i}\alpha_{i} = 0$.

- Entry: `svm-dual/ce34492bdd24`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The two classes are nearly equal in size, with their labels in shuffled order, and each training vector comes from one of two overlapping Gaussian distributions whose means differ only in the first coordinate. Each feature is scaled to [−1, 1] across all examples, and the scaled vectors, the labels and the chosen kernel give the quadratic coefficients.
- Reference: Chang, Lin (2022). [LIBSVM: A Library for Support Vector Machines](https://www.csie.ntu.edu.tw/~cjlin/papers/libsvm.pdf).
- Defined by: Chang and Lin (2022), [LIBSVM: A Library for Support Vector Machines](https://www.csie.ntu.edu.tw/~cjlin/papers/libsvm.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `c_grid_index` | difficulty | 10 | 0–10 | Selects C = 2^(−5 + 2 c_grid_index). Increasing the index loosens every coefficient upper bound. |
| `gamma_grid_index` | data | 5 | 0–9 | Selects γ = 2^(−15 + 2 gamma_grid_index). Larger values make RBF similarity decay faster with distance. |
| `num_examples` | size | 1152 | 2–2160 | Number of training examples. Each additional example adds a dual coefficient and kernel interactions with the existing examples. |
| `num_features` | size | 10 | 1–104 | Number of measured coordinates in each training vector. |
| `use_rbf` | data | True | fixed | True selects the Gaussian RBF kernel. False selects the linear kernel. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,152 variables, and the median solve over 3 seeds takes 10.39 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_examples=144`, `num_features=1` | 144 | 1 |
| 0.25 | `num_examples=288`, `num_features=2` | 288 | 1 |
| 0.5 | `num_examples=576`, `num_features=5` | 576 | 1 |
| 0.75 | `num_examples=864`, `num_features=8` | 864 | 1 |
| 1 | `num_examples=1152`, `num_features=10` | 1,152 | 1 |
| 1.5 | `num_examples=1728`, `num_features=15` | 1,728 | 1 |
| 2 | `num_examples=2304`, `num_features=20` | 2,304 | 1 |
| 3 | `num_examples=3456`, `num_features=30` | 3,456 | 1 |
| 4 | `num_examples=4608`, `num_features=40` | 4,608 | 1 |

## Generate instances

```bash
python library/generate.py svm-dual --seeds 1-10 --out instances/
python library/generate.py svm-dual --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
