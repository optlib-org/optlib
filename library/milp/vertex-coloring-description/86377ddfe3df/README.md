# Minimum vertex coloring

The assignment $x_{v,c}$ gives each vertex $v \in V$ of an undirected graph exactly one color $c \in C$, with adjacent vertices receiving different colors. The objective is to minimize the number of colors used, $\sum_{c \in C} y_{c}$.

- Entry: `vertex-coloring-description/86377ddfe3df`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each vertex has two coordinates drawn independently and uniformly from a grid of midpoints in the unit square, and two distinct vertices are adjacent exactly when their Euclidean distance is at most the chosen radius.
- Reference: Johnson, Aragon, McGeoch, Schevon (1991). [Optimization by Simulated Annealing: An Experimental Evaluation; Part II, Graph Coloring and Number Partitioning](https://faculty.washington.edu/aragon/pubs/annealing-pt2.pdf).
- Defined by: Johnson et al. (1991), [Optimization by Simulated Annealing: An Experimental Evaluation; Part II, Graph Coloring and Number Partitioning](https://faculty.washington.edu/aragon/pubs/annealing-pt2.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_vertices` | size | 60 | 1–500 | Number of vertices placed in the unit square. The upper bound includes the 500-vertex geometric benchmark. |
| `radius` | difficulty | 0.5 | 0.1–0.5 | Distance threshold d. For fixed coordinates, increasing d retains every existing conflict and can introduce additional conflicts. The endpoints are the two direct geometric radii studied in Section 2.4.5. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,660 variables, and the median solve over 3 seeds takes 13.78 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_vertices=8` | 72 | 60 |
| 0.25 | `num_vertices=15` | 240 | 150 |
| 0.5 | `num_vertices=30` | 930 | 645 |
| 0.75 | `num_vertices=45` | 2,070 | 1,687 |
| 1 | `num_vertices=60` | 3,660 | 3,150 |
| 1.5 | `num_vertices=90` | 8,190 | 7,695 |
| 2 | `num_vertices=120` | 14,520 | 14,280 |
| 3 | `num_vertices=180` | 32,580 | 36,090 |
| 4 | `num_vertices=240` | 57,840 | 68,520 |
| 6 | `num_vertices=360` | 129,960 | 176,760 |
| 8 | `num_vertices=480` | 230,880 | 352,320 |
| 12 | `num_vertices=720` | 519,120 | 859,680 |

## Generate instances

```bash
python library/generate.py vertex-coloring-description --seeds 1-10 --out instances/
python library/generate.py vertex-coloring-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'hard': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
