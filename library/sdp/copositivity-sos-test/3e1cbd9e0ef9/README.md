# Level-one sum-of-squares test for matrix copositivity

The test seeks a positive semidefinite Gram matrix with entries $Q_{p,q}$ to certify copositivity of the input matrix with entries $m_{i,j}$. The objective is zero, so feasibility alone matters. For each degree-six monomial $s \in S$, the Gram matrix must match the prescribed coefficient through $\sum_{(p,q) \in A_s} w_{p,q} Q_{p,q} = \sum_{(k,i,j) \in T_s} m_{i,j}$.

- Entry: `copositivity-sos-test/3e1cbd9e0ef9`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The input is the Hilbert matrix of the chosen order: with rows and columns numbered from one, each entry is the reciprocal of the row number plus the column number minus one. The checkerboard option negates the entries whose row and column numbers have an odd sum. Nothing is random.
- Reference: Papachristodoulou, Anderson, Valmorbida, Prajna, Seiler, Parrilo, Peet, Jagt (2021). [SOSTOOLS Sum of Squares Optimization Toolbox for MATLAB User’s guide Version 4.00](https://arxiv.org/pdf/1310.4716).
- Defined by: Papachristodoulou et al. (2021), [SOSTOOLS Sum of Squares Optimization Toolbox for MATLAB User’s guide Version 4.00](https://arxiv.org/pdf/1310.4716). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `additional_indeterminates` | size | 2 | 0–16 | Number of coordinates appended to the order-8 Hilbert family member. Each coordinate adds an indeterminate and a row and column of M. Values 0, 2 and 4 give benchmark orders 8, 10 and 12. |
| `checkerboard` | data | False | fixed | Selects the checkerboard Hilbert family when true and the ordinary Hilbert family when false. Within either family, the order fixes every entry for every seed. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 24,310 variables, and the median solve over 3 seeds takes 13.49 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `additional_indeterminates=0` | 7,260 | 1,716 |
| 0.5 | `additional_indeterminates=1` | 13,695 | 3,003 |
| 0.75 | `additional_indeterminates=2` | 24,310 | 5,005 |
| 1.5 | `additional_indeterminates=3` | 41,041 | 8,008 |
| 2 | `additional_indeterminates=4` | 66,430 | 12,376 |
| 3 | `additional_indeterminates=6` | 157,080 | 27,132 |
| 4 | `additional_indeterminates=8` | 333,336 | 54,264 |
| 6 | `additional_indeterminates=12` | 1,186,570 | 177,100 |
| 8 | `additional_indeterminates=16` | 3,381,300 | 475,020 |

## Generate instances

```bash
python library/generate.py copositivity-sos-test --seeds 1-10 --out instances/
python library/generate.py copositivity-sos-test --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
