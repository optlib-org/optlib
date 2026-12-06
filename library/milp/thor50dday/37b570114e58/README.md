# Minimum Steiner tree in a graph

Choose arcs $(i,j) \in A$ with $x_{i,j}=1$ to form a tree rooted at $r$ that reaches every terminal in $T$ and may use optional cities in $V \setminus T$. Minimize the total length $\sum_{(i,j) \in A} c_{i,j} x_{i,j}$, where each arc length $c_{i,j}$ is rounded to the nearest kilometre.

- Entry: `thor50dday/37b570114e58`; class: Network design and telecommunications
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Every pair of cities is connected, and the first cities are terminals, in the original instance's proportion with a minimum of two. Locations are sampled around eight geographic centers, with Paris favored for terminals, and the rescaled coordinates give the edge costs as rounded distances.
- MIPLIB instance: [thor50dday](https://miplib.zib.de/instance_details_thor50dday.html)
- Defined by: Gamrath et al. (2016), [SCIP-Jack – A solver for STP and variants with parallelization extensions](https://opus4.kobv.de/opus4-zib/files/6017/scipjack_ZIBreport.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_vertices` | size | 26 | 8–592 | Number of cities in the geographical scenario. The number of terminals scales with it. At 231 cities the recipe gives exactly 50 terminals and 26,565 edges. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,250 variables, and the median solve over 3 seeds takes 18.79 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_vertices=8` | 98 | 63 |
| 0.5 | `num_vertices=13` | 288 | 168 |
| 0.75 | `num_vertices=20` | 722 | 399 |
| 1 | `num_vertices=26` | 1,250 | 675 |
| 1.5 | `num_vertices=39` | 2,888 | 1,520 |
| 2 | `num_vertices=52` | 5,202 | 2,703 |
| 3 | `num_vertices=78` | 11,858 | 6,083 |
| 4 | `num_vertices=104` | 21,218 | 10,815 |
| 6 | `num_vertices=156` | 48,050 | 24,335 |
| 8 | `num_vertices=208` | 85,698 | 43,263 |
| 12 | `num_vertices=312` | 193,442 | 97,343 |
| 16 | `num_vertices=416` | 344,450 | 173,055 |
| 24 | `num_vertices=624` | 776,258 | 389,375 |

## Generate instances

```bash
python library/generate.py thor50dday --seeds 1-10 --out instances/
python library/generate.py thor50dday --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.864.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
