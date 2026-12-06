# Duplex radio link frequency assignment

For each circuit $g \in G$, the binary variable $x_{g,a}$ selects exactly one allowed frequency pair $a \in A_g$, one frequency for each direction with a fixed separation between them. The objective minimizes the sum of penalties $w_r$ for interference rules $r \in R^{\mathrm{pair}} \cup R^{\mathrm{same}}$ whose frequency separation requirements are violated at the specified directed links.

- Entry: `radio-link-frequency-assignment/ed56afd6551d`; class: Network design and telecommunications
- Level: Scenario. Instances are built from a simulated application, following its rules. Four duplex circuits connect each successive pair of sites, and only circuits that share a site can interfere. A connected subset of circuits is kept; interference rules are sampled between directed links, with thresholds computed from planted frequency differences and then tightened at random, and each rule's penalty is set by the lower of two random service classes.
- Reference: Cabon, Givry, Lobjois, Schiex, Warners (1999). [Radio Link Frequency Assignment](https://link.springer.com/content/pdf/10.1023/A:1009812409930.pdf).
- Defined by: Cabon et al. (1999), [Radio Link Frequency Assignment](https://link.springer.com/content/pdf/10.1023/A:1009812409930.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_assignment_groups` | size | 6 | 4–128 | Number of physical duplex connections retained. Each adds two directed links, 40 binary choices and one assignment equality. |
| `tightening_probability` | difficulty | 0.9 | 0.0–1.0 | Probability of increasing a retained interference threshold after constructing the initially compatible frequency plan. Larger values tighten more soft rules. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 240 variables, and the median solve over 3 seeds takes 95.86 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_assignment_groups=4` | 160 | 4 |
| 1 | `num_assignment_groups=6` | 240 | 6 |
| 1.5 | `num_assignment_groups=9` | 360 | 9 |
| 2 | `num_assignment_groups=12` | 480 | 12 |
| 3 | `num_assignment_groups=18` | 720 | 18 |
| 4 | `num_assignment_groups=24` | 960 | 24 |
| 6 | `num_assignment_groups=36` | 1,440 | 36 |
| 8 | `num_assignment_groups=48` | 1,920 | 48 |
| 12 | `num_assignment_groups=72` | 2,880 | 72 |
| 16 | `num_assignment_groups=96` | 3,840 | 96 |
| 24 | `num_assignment_groups=144` | 5,760 | 144 |
| 32 | `num_assignment_groups=192` | 7,680 | 192 |
| 48 | `num_assignment_groups=288` | 11,520 | 288 |
| 64 | `num_assignment_groups=384` | 15,360 | 384 |
| 96 | `num_assignment_groups=576` | 23,040 | 576 |
| 128 | `num_assignment_groups=768` | 30,720 | 768 |
| 192 | `num_assignment_groups=1152` | 46,080 | 1,152 |
| 256 | `num_assignment_groups=1536` | 61,440 | 1,536 |

## Generate instances

```bash
python library/generate.py radio-link-frequency-assignment --seeds 1-10 --out instances/
python library/generate.py radio-link-frequency-assignment --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
