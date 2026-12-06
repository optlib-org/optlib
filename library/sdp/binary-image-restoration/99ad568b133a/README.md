# Semidefinite relaxation of binary image restoration

The model chooses relaxed pixel labels $X_{0,i}$ and relaxed label products $X_{i,j}$ to restore a binary image. It minimizes the relaxed squared error against noisy grey values $g_i$ plus a disagreement penalty $\lambda(1-X_{i,j})$ for each horizontal or vertical neighbour pair $(i,j)\in E$. The entries must form a positive semidefinite matrix with $X_{k,k}=1$ for every $k\in V$.

- Entry: `binary-image-restoration/99ad568b133a`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The image is an arrow and bar, a rough outline of Iceland or a checkerboard; random pixels get new grey values in the arrow-and-bar image and are flipped in the other two. The resulting intensities set the data coefficients, the image dimensions alone decide which pixels share a side, and every pixel connects to the extra node.
- Reference: Keuchel (2004). [Image Partitioning based on Semidefinite Programming](https://madoc.bib.uni-mannheim.de/759/1/keuchel_diss.pdf).
- Defined by: Keuchel (2004), [Image Partitioning based on Semidefinite Programming](https://madoc.bib.uni-mannheim.de/759/1/keuchel_diss.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `image_kind` | other | arrow_bar | fixed | Task parameter fixed at its supplied value (no validated range was declared) |
| `noise_multiplier` | difficulty | 1.0 | 0.5–1.4 | Multiplies the baseline fraction of corrupted pixels. Higher settings remove more clean observations while preserving the SDP feasible set. |
| `pixel_budget` | size | 1024 | 64–10000 | Target pixel count. The grid follows the selected image's reference aspect ratio. Budgets 9114, 8112 and 3969 recover the stated arrow/bar, Iceland and checkerboard dimensions respectively. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 524,800 variables, and the median solve over 3 seeds takes 3.73 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `pixel_budget=128` | 7,503 | 122 |
| 0.25 | `pixel_budget=256` | 33,153 | 257 |
| 0.5 | `pixel_budget=512` | 128,778 | 507 |
| 0.75 | `pixel_budget=768` | 286,903 | 757 |
| 1 | `pixel_budget=1024` | 524,800 | 1,024 |
| 1.5 | `pixel_budget=1536` | 1,157,481 | 1,521 |
| 2 | `pixel_budget=2048` | 2,051,325 | 2,025 |

## Generate instances

```bash
python library/generate.py binary-image-restoration --seeds 1-10 --out instances/
python library/generate.py binary-image-restoration --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
