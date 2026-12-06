# Scalp light source and detector placement for cortical coverage

Place $m$ light sources ($x_{p}$) and $d$ detectors ($y_{p}$) at distinct scalp sites in $P$, respecting minimum spacing between devices of the same type and the permitted distance range for every source–detector pair. Maximize total sensitivity $\sum_{v \in R} s_{v}$ in cortical region $R$, normalized by its attainable maximum $b$, plus $w$ times the fraction $\sum_{v \in R} c_{v}/n$ of nodes reaching sensitivity threshold $\tau$.

- Entry: `roi2alpha3n4/3e9f9242e607`; class: Location and layout
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator builds a layered head with candidate scalp sites and a folded cortical surface; only the scalp radius and the phase of the folds are random. Distances decide which cortical nodes fall in the target region, which site pairs form channels and which placements conflict, and a light transport simulation gives each channel's sensitivity at the target nodes.
- MIPLIB instance: [roi2alpha3n4](https://miplib.zib.de/instance_details_roi2alpha3n4.html)
- Defined by: Brigadoi et al. (2018), [Array Designer: automated optimized array design for functional near-infrared spectroscopy](https://discovery.ucl.ac.uk/id/eprint/10057723/1/035010_1.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `additional_positions` | size | 16 | 0–128 | Candidate scalp sites beyond the 12 coarse frontal sites. The cap contains 12 to 140 selectable physical positions, including the reference scale of 81. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,170 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `additional_positions=2` | 580 | 432 |
| 0.25 | `additional_positions=4` | 642 | 462 |
| 0.5 | `additional_positions=8` | 790 | 530 |
| 0.75 | `additional_positions=12` | 970 | 598 |
| 1 | `additional_positions=16` | 1,182 | 674 |
| 1.5 | `additional_positions=24` | 1,702 | 878 |
| 2 | `additional_positions=32` | 2,350 | 1,462 |
| 3 | `additional_positions=48` | 4,030 | 2,800 |
| 4 | `additional_positions=64` | 6,222 | 4,546 |
| 6 | `additional_positions=96` | 12,142 | 9,660 |
| 8 | `additional_positions=128` | 20,110 | 16,804 |
| 12 | `additional_positions=192` | 42,202 | 34,496 |
| 16 | `additional_positions=256` | 72,474 | 60,276 |
| 24 | `additional_positions=384` | 157,594 | 130,756 |
| 32 | `additional_positions=512` | 275,482 | 228,546 |
| 48 | `additional_positions=768` | 609,562 | 506,080 |

## Generate instances

```bash
python library/generate.py roi2alpha3n4 --seeds 1-10 --out instances/
python library/generate.py roi2alpha3n4 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity 0.7345.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
