# Fuel break treatment planning for wildfire containment

Choose fuel break treatments $x_{i}$ within the length budget $\sum_{i\in I} c_{i}x_{i}\le B$ to maximize $\sum_{j\in J}v_{j}y_{j}$, the total landscape or wildland urban interface area protected outside ignition polygons across simulated fires. Containment credit $y_{j}$ requires that the network divide the fire footprint, every segment in the ignition polygon boundary $S_{j}$ receive treatment, and flame lengths along that boundary stay below the escape threshold.

- Entry: `fuel-break-treatment-prioritization/853df9f9d3ee`; class: Production, supply chain and natural resources
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator lays out a fuel break grid with random spacing, places settlements along its edges, and draws ignitions, elliptical fire footprints, fire intensities and wind directions. Break lengths set treatment costs, and each footprint's intersections with the network and the flame lengths on its boundary decide which breaks must hold to protect the land or wildland–urban interface outside its ignition polygon.
- Reference: Nguyen, Wei, Belval, Thompson, Gannon, Young, O’Connor, Calkin (2024). [An optimization model to prioritize fuel treatments within a landscape fuel break network](https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0313591&type=printable).
- Defined by: Nguyen et al. (2024), [An optimization model to prioritize fuel treatments within a landscape fuel break network](https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0313591&type=printable). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `budget_tenths` | difficulty | 3 | 1–10 | Available treatment budget in tenths of total network length. |
| `exclude_large` | data | False | fixed | Select the sample excluding the largest fifth of encountered fires. |
| `flame_case` | difficulty | 1 | 0–2 | Indices 0, 1 and 2 select escape flame lengths of 4 feet, 8 feet and unlimited, respectively. |
| `num_breaks` | size | 800 | 13–6400 | Exact number of candidate treatment segments. |
| `num_simulated_fires` | size | 20000 | 50–260000 | Number of wildfire events generated before spatial filtering. |
| `use_wui` | data | False | fixed | Value containment by avoided WUI hectares when true and by avoided footprint hectares otherwise. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 4,952 variables, and the median solve over 3 seeds takes 3.82 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_breaks=100`, `num_simulated_fires=2500` | 619 | 426 |
| 0.25 | `num_breaks=200`, `num_simulated_fires=5000` | 1,238 | 861 |
| 0.5 | `num_breaks=400`, `num_simulated_fires=10000` | 2,476 | 1,698 |
| 0.75 | `num_breaks=600`, `num_simulated_fires=15000` | 3,714 | 2,561 |
| 1 | `num_breaks=800`, `num_simulated_fires=20000` | 4,952 | 3,428 |
| 1.5 | `num_breaks=1200`, `num_simulated_fires=30000` | 7,428 | 5,141 |
| 2 | `num_breaks=1600`, `num_simulated_fires=40000` | 9,904 | 6,817 |
| 3 | `num_breaks=2400`, `num_simulated_fires=60000` | 14,856 | 10,227 |
| 4 | `num_breaks=3200`, `num_simulated_fires=80000` | 19,809 | 13,701 |
| 6 | `num_breaks=4800`, `num_simulated_fires=120000` | 29,713 | 20,523 |
| 8 | `num_breaks=6400`, `num_simulated_fires=160000` | 39,617 | 27,311 |
| 12 | `num_breaks=9600`, `num_simulated_fires=240000` | 59,426 | 41,062 |
| 16 | `num_breaks=12800`, `num_simulated_fires=320000` | 79,234 | 54,770 |
| 24 | `num_breaks=19200`, `num_simulated_fires=480000` | 118,851 | 82,040 |
| 32 | `num_breaks=25600`, `num_simulated_fires=640000` | 158,469 | 109,401 |
| 48 | `num_breaks=38400`, `num_simulated_fires=960000` | 237,703 | 164,293 |
| 64 | `num_breaks=51200`, `num_simulated_fires=1280000` | 316,937 | 218,778 |

## Generate instances

```bash
python library/generate.py fuel-break-treatment-prioritization --seeds 1-10 --out instances/
python library/generate.py fuel-break-treatment-prioritization --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
