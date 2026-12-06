# Peng–Wei semidefinite relaxation of k-means clustering

The relaxation chooses pairwise clustering weights $X_{i,j}$ to minimize the sum of squared Euclidean distances $D_{i,j}$ weighted by $X_{i,j}$. The weights form a symmetric positive semidefinite matrix with nonnegative entries, row sums of one, and trace equal to the target number of clusters $k$.

- Entry: `k-means-clustering-relaxation/4e2372a44ffb`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Cluster centers sit at the requested minimum separation, and the same number of points is sampled uniformly from each unit ball. The coordinates give the squared distance of every pair of points, and the number of points fixes the size of the clustering matrix.
- Reference: Iguchi, Mixon, Peterson, Villar (2016). [Probably certifiably correct k-means clustering](https://arxiv.org/pdf/1509.07983).
- Defined by: Iguchi et al. (2016), [Probably certifiably correct k-means clustering](https://arxiv.org/pdf/1509.07983). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `additional_points_target` | size | 34 | 0–350 | Target number of observations above the requested minimum of 50. Select the closest admissible equal-population total to 50 plus this value. |
| `center_separation` | difficulty | 2.0 | 2.0–4.0 | Minimum center-to-center distance in length units. Smaller values bring neighboring unit balls closer and can make planted-cluster recovery harder. |
| `dimension` | data | 2 | 2–10 | Number of Euclidean coordinates per observation and center. |
| `num_clusters` | data | 3 | 2–6 | Number of generating balls and target trace k at the selected observation scale. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,570 variables, and the median solve over 3 seeds takes 15.82 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `additional_points_target=4` | 1,485 | 1,540 |
| 0.25 | `additional_points_target=8` | 1,653 | 1,711 |
| 0.5 | `additional_points_target=17` | 2,211 | 2,278 |
| 0.75 | `additional_points_target=26` | 2,850 | 2,926 |
| 1 | `additional_points_target=34` | 3,570 | 3,655 |
| 1.5 | `additional_points_target=51` | 5,253 | 5,356 |
| 2 | `additional_points_target=68` | 6,903 | 7,021 |
| 3 | `additional_points_target=102` | 11,781 | 11,935 |
| 4 | `additional_points_target=136` | 17,391 | 17,578 |
| 6 | `additional_points_target=204` | 32,640 | 32,896 |
| 8 | `additional_points_target=272` | 51,681 | 52,003 |
| 12 | `additional_points_target=408` | 79,800 | 80,200 |
| 16 | `additional_points_target=544` | 79,800 | 80,200 |
| 24 | `additional_points_target=816` | 79,800 | 80,200 |
| 32 | `additional_points_target=1088` | 79,800 | 80,200 |
| 48 | `additional_points_target=1632` | 79,800 | 80,200 |
| 64 | `additional_points_target=2176` | 79,800 | 80,200 |
| 96 | `additional_points_target=3264` | 79,800 | 80,200 |
| 128 | `additional_points_target=4352` | 79,800 | 80,200 |
| 192 | `additional_points_target=6528` | 79,800 | 80,200 |
| 256 | `additional_points_target=8704` | 79,800 | 80,200 |
| 384 | `additional_points_target=13056` | 79,800 | 80,200 |
| 512 | `additional_points_target=17408` | 79,800 | 80,200 |
| 768 | `additional_points_target=26112` | 79,800 | 80,200 |
| 1024 | `additional_points_target=34816` | 79,800 | 80,200 |

## Generate instances

```bash
python library/generate.py k-means-clustering-relaxation --seeds 1-10 --out instances/
python library/generate.py k-means-clustering-relaxation --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
