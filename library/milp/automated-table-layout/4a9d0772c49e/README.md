# Minimum-height table layout with word wrapping

Choose one text wrapping for each cell $(r,c)$ using $x_{r,c,k}$ to minimize the total table height $\sum_{r \in R}\sum_{h \in H_{r}} h b_{r,h}$. The tallest selected wrapping in each row determines its height, and the widest selected wrapping in each column determines its width $y_c$. The columns must fit side by side within the page width $P$, so $\sum_{c \in C} y_c \le P$.

- Entry: `automated-table-layout/4a9d0772c49e`; class: Location and layout
- Level: Scenario. Instances are built from a simulated application, following its rules. Each cell holds a random sequence of words from a vocabulary chosen by column. Wrapping the words at different widths gives the candidate rectangles, and the page width lies a given fraction of the way from the narrowest feasible table to the width that keeps every cell on one line, rounded down.
- Reference: Bilauca, Healy (2010). [A new model for automated table layout](https://doi.org/10.1145/1860559.1860594). Proceedings of the 10th ACM symposium on Document engineering, 169–176.
- Defined by: [tablelayout.gms : Configuring text layout in table cells to minimize table height](https://www.gams.com/latest/gamslib_ml/libhtml/gamslib_tablelayout.html). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `configurations_per_cell` | difficulty | 8 | 3–8 | Number of distinct legal rectangles offered in each cell, including its narrowest and single-line choices. |
| `page_fraction` | difficulty | 0.2 | 0.0–1.0 | Fraction of the available width range granted above the narrowest feasible table. Smaller values tighten the page budget. |
| `table_size` | size | 6 | 2–40 | Number of rows and columns of the square table. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 485 variables, and the median solve over 3 seeds takes 15.51 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `table_size=2` | 62 | 49 |
| 0.5 | `table_size=3` | 136 | 104 |
| 0.75 | `table_size=4` | 228 | 169 |
| 1 | `table_size=6` | 483 | 346 |
| 1.5 | `table_size=9` | 1,033 | 719 |
| 2 | `table_size=12` | 1,776 | 1,213 |
| 3 | `table_size=18` | 3,827 | 2,550 |
| 4 | `table_size=24` | 6,604 | 4,325 |
| 6 | `table_size=36` | 14,219 | 9,072 |
| 8 | `table_size=48` | 24,576 | 15,409 |
| 12 | `table_size=72` | 53,406 | 32,743 |
| 16 | `table_size=96` | 92,607 | 55,840 |
| 24 | `table_size=144` | 202,265 | 119,466 |
| 32 | `table_size=192` | 353,273 | 206,010 |

## Generate instances

```bash
python library/generate.py automated-table-layout --seeds 1-10 --out instances/
python library/generate.py automated-table-layout --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
