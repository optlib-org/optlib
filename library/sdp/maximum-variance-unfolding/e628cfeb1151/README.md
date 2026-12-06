# Maximum variance unfolding

The model chooses a positive semidefinite Gram matrix with entries $K_{i,j}$ for a centered embedding of a point cloud and maximizes its total squared spread $\sum_{i \in I} K_{i,i}$. Within each group formed by a point and its nearest neighbors, every pair $(i,j) \in E$ must retain its original squared distance $d_{i,j}$.

- Entry: `maximum-variance-unfolding/e628cfeb1151`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Points have uniform angles and heights on a Swiss roll plus five low-variance Gaussian noise coordinates, and the cloud is centered. If the neighborhood graph is disconnected, the points move to a grid on the roll, keeping their noise coordinates, and are centered again; every pair within each point's nearest-neighbor clique is joined, and the squared distances come from the final coordinates.
- Reference: Weinberger, Saul (2006). [Unsupervised Learning of Image Manifolds by Semidefinite Programming](https://web.archive.org/web/20060104172432id_/http://www.seas.upenn.edu:80/~kilianw/sde/). International Journal of Computer Vision 70, 77–90.
- Defined by: Weinberger and Saul, [Unsupervised Learning of Image Manifolds by Semidefinite Programming](https://web.archive.org/web/20060104172432id_/http://www.seas.upenn.edu:80/~kilianw/sde/). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_neighbors` | difficulty | 8 | 4–8 | Number of nearest other points per center. Increasing k on a fixed cloud retains the existing cliques' edges and can add distance equalities. |
| `num_points` | size | 232 | 128–3200 | Number of points sampled on the roll. The reference benchmark has 800. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 27,028 variables, and the median solve over 3 seeds takes 10.78 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_points=128` | 8,256 | 1,362 |
| 0.75 | `num_points=174` | 15,225 | 1,815 |
| 1 | `num_points=232` | 27,028 | 2,336 |
| 1.5 | `num_points=348` | 60,726 | 3,512 |
| 2 | `num_points=464` | 107,880 | 4,672 |
| 3 | `num_points=696` | 242,556 | 7,101 |
| 4 | `num_points=928` | 431,056 | 9,697 |
| 6 | `num_points=1392` | 969,528 | 14,642 |
| 8 | `num_points=1856` | 1,723,296 | 19,634 |
| 12 | `num_points=2784` | 3,876,720 | 29,440 |

## Generate instances

```bash
python library/generate.py maximum-variance-unfolding --seeds 1-10 --out instances/
python library/generate.py maximum-variance-unfolding --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
