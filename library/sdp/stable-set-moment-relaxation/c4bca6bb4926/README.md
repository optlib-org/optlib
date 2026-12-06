# Order-two Lasserre relaxation of the Motzkin–Straus stable set program

The model chooses moments through degree four to minimize $\sum_{i\in V}X_{r_{2e_i}}+2\sum_{(i,j)\in E}X_{r_{e_i+e_j}}$, a lower bound on the reciprocal of the maximum stable set size. The moment matrix with entries $X_{b,c}$ and localizing matrices with entries $H_{i,b,c}$ must be positive semidefinite. Entries representing the same monomial must agree, the constant moment satisfies $X_{r_0}=1$, and the simplex equations link moments across degrees.

- Entry: `stable-set-moment-relaxation/c4bca6bb4926`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. For the requested edge count, the graph has the smallest number of labeled vertices for which the edge density is at most 57/136, and that many edges are sampled uniformly without replacement from all distinct vertex pairs. The edges decide which cross terms appear in the objective, and the relaxation order is fixed at two.
- Reference: Laurent, Vargas (2022). [Finite Convergence of Sum-of-Squares Hierarchies for the Stability Number of a Graph](https://ir.cwi.nl/pub/31622/31622.pdf).
- Defined by: Laurent and Vargas (2022), [Finite Convergence of Sum-of-Squares Hierarchies for the Stability Number of a Graph](https://ir.cwi.nl/pub/31622/31622.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `edge_count` | size | 24 | 3–456 | Number of edges in the simulated graph. The vertex population grows with this count at approximately the benchmark draw's observed density. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 5,278 variables, and the median solve over 3 seeds takes 12.37 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `edge_count=3` | 336 | 253 |
| 0.25 | `edge_count=6` | 574 | 421 |
| 0.5 | `edge_count=12` | 2,035 | 1,431 |
| 0.75 | `edge_count=18` | 2,871 | 2,003 |
| 1 | `edge_count=24` | 5,278 | 3,641 |
| 1.5 | `edge_count=36` | 8,940 | 6,121 |
| 2 | `edge_count=48` | 14,229 | 9,691 |
| 3 | `edge_count=72` | 31,416 | 21,253 |
| 4 | `edge_count=96` | 44,298 | 29,901 |
| 6 | `edge_count=144` | 93,583 | 62,931 |
| 8 | `edge_count=192` | 156,024 | 104,721 |
| 12 | `edge_count=288` | 334,230 | 223,861 |
| 16 | `edge_count=384` | 581,670 | 389,161 |
| 24 | `edge_count=576` | 1,182,060 | 790,021 |

## Generate instances

```bash
python library/generate.py stable-set-moment-relaxation --seeds 1-10 --out instances/
python library/generate.py stable-set-moment-relaxation --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
