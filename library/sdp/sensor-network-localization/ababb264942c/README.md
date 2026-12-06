# Semidefinite relaxation of planar sensor network localization

The model estimates planar sensor positions using a positive semidefinite matrix with entries $Z_{p,q}$ and a two-dimensional identity block, given known anchor coordinates $a_{c,k}$. Relaxed squared distances must meet or exceed the measured values $b_t$ for sensor pairs in $S$ and $h_t$ for sensor–anchor pairs in $A$. The objective minimizes the total excess $\sum_{t\in S}u_t+\sum_{t\in A}v_t$.

- Entry: `sensor-network-localization/ababb264942c`; class: Engineering and physical sciences
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines this problem; its own problem statement does. Anchors and sensors are uniform in a unit square centered at the origin, pairs within radio range are kept at random up to each sensor's degree limit, and each measured squared distance is the true one times the square of one plus the noise factor times a standard normal draw.
- Reference: Biswas, Ye (2004). [Semidefinite programming for ad hoc wireless sensor network localization](https://doi.org/10.1145/984622.984630). Proceedings of the 3rd international symposium on Information processing in sensor networks, 46–54.
- Defined by: Its own problem statement; no available source defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `max_anchor_edges_per_sensor` | difficulty | 2 | 1–2 | Maximum number of known-anchor measurements per sensor, also counted against its total capacity. |
| `max_sensor_degree` | difficulty | 16 | 5–16 | Total measurement capacity per sensor across both edge types. |
| `noise_factor` | data | 0.2 | 0.0–0.2 | Standard deviation of the dimensionless multiplicative distance error. |
| `num_anchors` | size | 48 | 3–160 | Number of known reference points in the same deployment. |
| `num_sensors` | size | 315 | 32–7840 | Number of unknown planar sensor positions. |
| `radio_range` | difficulty | 0.2 | 0.05–0.2 | True-distance threshold for measurement eligibility, in length units. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 53,098 variables, and the median solve over 3 seeds takes 14.43 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_anchors=6`, `num_sensors=39` | 954 | 96 |
| 0.25 | `num_anchors=12`, `num_sensors=79` | 3,696 | 378 |
| 0.5 | `num_anchors=24`, `num_sensors=158` | 14,103 | 1,226 |
| 0.75 | `num_anchors=36`, `num_sensors=236` | 30,413 | 1,975 |
| 1 | `num_anchors=48`, `num_sensors=315` | 53,098 | 2,698 |
| 1.5 | `num_anchors=72`, `num_sensors=472` | 116,678 | 4,106 |
| 2 | `num_anchors=96`, `num_sensors=630` | 205,543 | 5,518 |
| 3 | `num_anchors=144`, `num_sensors=945` | 457,151 | 8,276 |
| 4 | `num_anchors=192`, `num_sensors=1260` | 808,003 | 11,053 |

## Generate instances

```bash
python library/generate.py sensor-network-localization --seeds 1-10 --out instances/
python library/generate.py sensor-network-localization --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
