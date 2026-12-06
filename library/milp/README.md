# Mixed-integer linear programming (MILP)

The MILP collection of [OPTLIB](../README.md). Each problem has a linear objective under linear constraints, with some
of the variables restricted to integer values. For each seed, a generator of this collection writes `data.json` (the
instance data) and `model.mps` (the model in MPS format).

Each entry is a generator written and validated by the OPTLIB workflow, with its declared parameters, defaults that
give a small instance that is not quick to solve, and a scale that grows every size parameter together; its README
describes the problem, the parameters and the sizes along the scale, and its `citation.json` the paper that states the
model of a problem written from a description. [`sources.json`](sources.json) gives the source lists the website shows
for those problems and source links of other entries whose pages do not exist.

```bash
python library/generate.py --list
python library/generate.py reblock115 --describe
python library/generate.py reblock115 --scale 4 --seeds 1-20 --out instances/
```

An entry's level says how its instances are made ([levels](../README.md#levels)):

- Scenario: Instances are built from a simulated application, following its rules.
- Synthetic: Instances are drawn from a random model or a mathematical construction.
- Imitation: Instances copy the structure and statistics of an existing instance, or the problem has no available source.

| Entry | Problem | Class | Level | Parameters | Variables at the defaults | Agrees with an independent model | Fidelity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [30n20b8](30n20b8/6aa2cffda132/README.md) | Multi-mode resource leveling with trade shift calendars | Scheduling and timetabling | withdrawn | 2 | 1,468 | – | 0.9291 |
| [50v-10](50v-10/a448f3032cc9/README.md) | Single-sink network loading | Network design and telecommunications | Scenario | 4 | 327 | – | 0.8384 |
| [academictimetablesmall](academictimetablesmall/747c4a4ab494/README.md) | Academic course timetabling with student subgroup enrollment | Scheduling and timetabling | withdrawn | 2 | 11,894 | – | 0.8891 |
| [acc-tight5](acc-tight5/84a7b8f16101/README.md) | Atlantic Coast Conference basketball scheduling | Scheduling and timetabling | withdrawn | 1 | 1,104 | – | 0.8554 |
| [aflow40b](aflow40b/7f165136ca77/README.md) | Minimum-cost capacitated spanning arborescence | Network design and telecommunications | Imitation | 1 | 2,738 | – | 0.9998 |
| [air05](air05/12f65bb3ea7d/README.md) | Minimum-cost airline crew pairing | Transportation and routing | Scenario | 2 | – | – | 0.958 |
| [allcolor10](allcolor10/6ca6c6406cc2/README.md) | Retail prepack optimization | Production, supply chain and natural resources | Synthetic | 1 | – | – | 0.9814 |
| [ambulance-maximum-expected-covering](ambulance-maximum-expected-covering/c303fb207f54/README.md) | Ambulance location for maximum expected coverage | Location and layout | Scenario | 5 | 3,632 | – | – |
| [atlanta-ip](atlanta-ip/aeabdffac963/README.md) | Network capacity planning with shortest paths under router failures | Network design and telecommunications | Scenario | 2 | 14,342 | – | 0.615 |
| [automated-table-layout](automated-table-layout/4a9d0772c49e/README.md) | Minimum-height table layout with word wrapping | Location and layout | withdrawn | 3 | 483 | – | – |
| [b1c1s1](b1c1s1/686fc0672d71/README.md) | Capacitated multi-level lot sizing with shared tooling | Production, supply chain and natural resources | Imitation | 2 | 3,872 | – | 1.0 |
| [beasleyc3](beasleyc3/a2f6959f983b/README.md) | Single-source fixed-charge network flow | Network design and telecommunications | withdrawn | 1 | 1,680 | – | 0.9993 |
| [bnatt400](bnatt400/428b77cea55e/README.md) | Singleton attractor of a Boolean network | Logic and puzzles | Synthetic | 1 | 440 | – | 0.7913 |
| [bond-portfolio-dedication](bond-portfolio-dedication/27a2d410cb8d/README.md) | Bond portfolio dedication with whole lots and transaction costs | Statistics, finance and machine learning | Scenario | 1 | 287 | – | – |
| [bppc8-02](bppc8-02/cc26936e8460/README.md) | Strip packing with horizontal contiguity and minimum peak load | Packing, cutting and knapsack | Synthetic | 2 | 2,433 | – | 0.9299 |
| [capacitated-vehicle-routing](capacitated-vehicle-routing/8ef1746928b1/README.md) | Capacitated vehicle routing | Transportation and routing | Synthetic | 2 | 2,600 | – | – |
| [car-sequencing](car-sequencing/a15139cb95b8/README.md) | Car sequencing with option capacity limits | Scheduling and timetabling | Synthetic | 2 | 2,295 | – | – |
| [cbs-cta](cbs-cta/abfcd0074de8/README.md) | Controlled tabular adjustment for statistical disclosure control | Statistics, finance and machine learning | Scenario | 6 | 468 | – | 0.9686 |
| [chromaticindex512-7](chromaticindex512-7/d82995a0e638/README.md) | Minimum edge coloring of chains of Petersen-like graphs | Graph problems | Synthetic | 1 | 5,760 | – | 0.9498 |
| [clinical-rotation-scheduling](clinical-rotation-scheduling/34b909126e02/README.md) | Clinical rotation assignment and scheduling for medical students | Scheduling and timetabling | Scenario | 3 | 1,677 | – | – |
| [cmflsp50-24-8-8](cmflsp50-24-8-8/f18c237c7ea0/README.md) | Capacitated multi-family lot sizing | Production, supply chain and natural resources | Imitation | 2 | 16,392 | – | 0.9929 |
| [comp07-2idx](comp07-2idx/3d8f21f9a649/README.md) | Curriculum-based course timetabling | Scheduling and timetabling | Synthetic | 2 | – | – | 0.846 |
| [conference-interview-assignment-scheduling](conference-interview-assignment-scheduling/ac3e50f5e5ca/README.md) | Student interview assignment and scheduling | Scheduling and timetabling | withdrawn | 1 | 1,317 | – | – |
| [county-clustering-districting](county-clustering-districting/0e295d9cac19/README.md) | Maximum county clustering for political districting | Graph problems | Scenario | 4 | 812 | – | – |
| [csched007](csched007/ad4abea3c3ea/README.md) | Cumulative scheduling with minimum total weighted waiting time | Scheduling and timetabling | withdrawn | 1 | 851 | – | 0.9511 |
| [cutting-stock-description](cutting-stock-description/f2a027b9e05b/README.md) | One-dimensional cutting stock | Packing, cutting and knapsack | Synthetic | 7 | 3,845 | yes | – |
| [dc-optimal-transmission-switching](dc-optimal-transmission-switching/55724f431a9a/README.md) | Optimal transmission switching under direct current power flow | Energy and utilities | Scenario | 2 | 259 | – | – |
| [dg012142](dg012142/0e373f81e3ac/README.md) | Capacitated multilevel lot sizing with overtime | Production, supply chain and natural resources | Scenario | 2 | 2,016 | – | 0.76 |
| [dws008-01](dws008-01/31d605ec8901/README.md) | Decentralized drinking water supply design for skyscrapers | Energy and utilities | Synthetic | 1 | 13,332 | – | 0.8714 |
| [eil33-2](eil33-2/b8f26c9d6529/README.md) | Set partitioning for capacitated vehicle routing | Transportation and routing | withdrawn | 2 | 667 | – | 0.9837 |
| [energy-cost-aware-scheduling](energy-cost-aware-scheduling/376feec78239/README.md) | Cloud task scheduling with electricity and server switching costs | Scheduling and timetabling | withdrawn | 4 | 879 | – | – |
| [enlight-hard](enlight-hard/1093b68f78e0/README.md) | Minimum presses in the EnLight puzzle | Logic and puzzles | withdrawn | 1 | 2,592 | – | 0.9055 |
| [evolomino-puzzle](evolomino-puzzle/39c278a0d673/README.md) | Evolomino puzzle | Logic and puzzles | withdrawn | 3 | 5,158 | – | – |
| [facility-location-description](facility-location-description/cb219abb4215/README.md) | Single-source capacitated facility location | Location and layout | withdrawn | 3 | 752 | – | – |
| [fhnw-binpack4-4](fhnw-binpack4-4/a1d364a6dce3/README.md) | Three-dimensional bin packing with upright boxes in one container | Packing, cutting and knapsack | Imitation | 1 | 444 | – | 0.9855 |
| [fhnw-schedule-paira100](fhnw-schedule-paira100/8556cdef8651/README.md) | Continuous-time project selection and scheduling | Scheduling and timetabling | Synthetic | 3 | 189 | – | 0.8655 |
| [fuel-break-treatment-prioritization](fuel-break-treatment-prioritization/853df9f9d3ee/README.md) | Fuel break treatment planning for wildfire containment | Production, supply chain and natural resources | withdrawn | 6 | 4,952 | – | – |
| [generalized-assignment-description](generalized-assignment-description/560531e6c7d0/README.md) | Generalized assignment | Covering, partitioning and assignment | Synthetic | 3 | 320 | – | – |
| [gmu-35-40](gmu-35-40/5c730bd30e05/README.md) | Timber harvest scheduling with limits on contiguous opening size | Production, supply chain and natural resources | Scenario | 2 | 145 | – | 0.9426 |
| [graphdraw-domain](graphdraw-domain/e8cbd694c1a0/README.md) | Rectangular symbol placement for graph drawing | Location and layout | Imitation | 1 | 254 | – | 0.9999 |
| [hub-location-description](hub-location-description/33559edb156c/README.md) | Uncapacitated single-allocation hub median | Location and layout | withdrawn | 3 | 1,728 | – | – |
| [industrial-test-scheduling](industrial-test-scheduling/5949fb5c558d/README.md) | Test scheduling on eligible machines with shared resources | Scheduling and timetabling | Synthetic | 3 | 715 | – | – |
| [integrated-process-planning-scheduling](integrated-process-planning-scheduling/f7ba55f2cddd/README.md) | Integrated process planning and scheduling with alternative routes | Scheduling and timetabling | Scenario | 4 | 3,414 | – | – |
| [irish-electricity](irish-electricity/f8b4ca8aff40/README.md) | Unit commitment for an Irish power system | Energy and utilities | Synthetic | 3 | 6,912 | – | 0.7882 |
| [ivu52](ivu52/707c3cb6993b/README.md) | Set partitioning for bus driver duty scheduling | Transportation and routing | Scenario | 2 | 74,480 | – | 0.8188 |
| [job-shop-description](job-shop-description/d147ddbd83d5/README.md) | Job shop scheduling with minimum makespan | Scheduling and timetabling | Synthetic | 2 | 322 | – | – |
| [kidney-exchange-cycles](kidney-exchange-cycles/2d849a46f1b9/README.md) | Kidney exchange with bounded cycles | Covering, partitioning and assignment | withdrawn | 1 | 25,520 | – | – |
| [lectsched-5-obj](lectsched-5-obj/c04795669354/README.md) | University lecture scheduling with minimum course overlaps | Scheduling and timetabling | Scenario | 2 | 7,920 | – | 0.7338 |
| [lr1dr04vc05v17a-t360](lr1dr04vc05v17a-t360/050b428473cf/README.md) | Maritime inventory routing | Transportation and routing | Scenario | 2 | 844 | – | – |
| [map10](map10/884e3ea37418/README.md) | Land parcel selection for red-cockaded woodpecker conservation | Production, supply chain and natural resources | withdrawn | 3 | 11,778 | – | 0.7364 |
| [markshare-4-0](markshare-4-0/d3ae3bcb599b/README.md) | Market sharing with indivisible customer accounts | Statistics, finance and machine learning | Imitation | 2 | 34 | – | 1.0 |
| [maximal-covering-description](maximal-covering-description/677e47f980b0/README.md) | Maximal covering location | Location and layout | withdrawn | 2 | 2,600 | – | – |
| [maximum-density-still-life](maximum-density-still-life/32ae2abe4a68/README.md) | Maximum density still life in Conway's Game of Life | Logic and puzzles | withdrawn | 1 | 242 | – | – |
| [multidimensional-knapsack-description](multidimensional-knapsack-description/7cf9b4d390ad/README.md) | Multidimensional binary knapsack | Packing, cutting and knapsack | Synthetic | 3 | 40 | – | – |
| [n5-3](n5-3/a8eac9902280/README.md) | Capacitated multicommodity network design | Network design and telecommunications | Scenario | 1 | 1,640 | – | 0.9261 |
| [net12](net12/467c0622bd24/README.md) | Survivable network design with shared backup capacity | Network design and telecommunications | Synthetic | 1 | 3,952 | – | 0.9541 |
| [netdiversion](netdiversion/0cf521346814/README.md) | Directed network diversion | Network design and telecommunications | Synthetic | 2 | 1,711 | – | 0.6599 |
| [nursesched-sprint02](nursesched-sprint02/5257fac8ee13/README.md) | Nurse rostering with contract rules and shift requests | Scheduling and timetabling | Scenario | 2 | 4,280 | – | 0.6656 |
| [operating-room-assistant-surgeons](operating-room-assistant-surgeons/679389640a9b/README.md) | Operating room planning and scheduling with assistant surgeons | Scheduling and timetabling | Scenario | 4 | 619 | – | – |
| [opm2-z10-s4](opm2-z10-s4/3710ce7a7a1f/README.md) | Precedence-constrained knapsack for open-pit mining | Production, supply chain and natural resources | withdrawn | 2 | 3,240 | – | 0.9702 |
| [parallel-machine-description](parallel-machine-description/4e297f3796c3/README.md) | Unrelated parallel machine scheduling with sequence-dependent setups | Scheduling and timetabling | Imitation | 2 | 78 | – | – |
| [partial-latin-square-extension](partial-latin-square-extension/6e9380a84245/README.md) | Partial Latin square extension | Logic and puzzles | Synthetic | 3 | 1,035 | – | – |
| [patient-transportation-medical-appointments](patient-transportation-medical-appointments/c8572607c713/README.md) | Patient transport to and from medical appointments | Transportation and routing | withdrawn | 4 | – | – | – |
| [peaceable-armies-of-queens](peaceable-armies-of-queens/868e276e1574/README.md) | Peaceably coexisting armies of queens | Logic and puzzles | withdrawn | 1 | 99 | – | – |
| [peg-solitaire-a3](peg-solitaire-a3/ca0e0593fb03/README.md) | Peg solitaire with fixed starting and finishing positions | Logic and puzzles | Synthetic | 2 | – | – | 0.9291 |
| [pg5-34](pg5-34/2ab10b5c22d7/README.md) | Multiproduct order allocation with partial shipments | Production, supply chain and natural resources | Synthetic | 2 | 1,292 | – | 1.0 |
| [physiciansched3-3](physiciansched3-3/712f4f7f81e4/README.md) | Quarterly physician scheduling for specialty groups | Scheduling and timetabling | Scenario | 3 | – | – | 0.7175 |
| [pigeon-10](pigeon-10/b91be503d7be/README.md) | Three-dimensional container loading with unit cubes | Packing, cutting and knapsack | withdrawn | 1 | 598 | – | 0.8951 |
| [piperout-08](piperout-08/f4367fbe9412/README.md) | Pipe routing with flexibility constraints | Engineering and physical sciences | withdrawn | 3 | 12,145 | – | 0.76 |
| [progressive-party](progressive-party/78b385f39278/README.md) | Progressive party scheduling | Scheduling and timetabling | withdrawn | 2 | 1,185 | – | – |
| [rail507](rail507/832e9b2a3df7/README.md) | Railway crew scheduling by set covering | Transportation and routing | Scenario | 2 | – | – | 0.901 |
| [ran14x18-disj-8](ran14x18-disj-8/d3da75b43bb1/README.md) | Fixed charge transportation | Network design and telecommunications | Synthetic | 3 | 162 | – | 0.5573 |
| [reblock115](reblock115/bf6d7cb9e892/README.md) | Multi-period open-pit mine production scheduling | Production, supply chain and natural resources | Scenario | 2 | 430 | – | 0.9934 |
| [ridesharing-driver-rider-matching](ridesharing-driver-rider-matching/6948c3dcc8d5/README.md) | Fixed-route ridesharing with flexible drivers and time windows | Transportation and routing | withdrawn | 4 | – | – | – |
| [rmatr100-p10](rmatr100-p10/5afba77ea3d5/README.md) | Discrete p-median with a square service cost matrix | Location and layout | withdrawn | 2 | 1,080 | – | 0.8354 |
| [rococob10-011000](rococob10-011000/6fa3d4abac59/README.md) | Link capacity design and routing in telecommunications networks | Network design and telecommunications | Scenario | 2 | 732 | – | 0.6697 |
| [roi2alpha3n4](roi2alpha3n4/3e9f9242e607/README.md) | Scalp light source and detector placement for cortical coverage | Location and layout | Scenario | 1 | 1,182 | – | 0.7345 |
| [roll3000](roll3000/179474cae273/README.md) | Rolling stock and line planning | Transportation and routing | Synthetic | 4 | 9,555 | – | 0.5326 |
| [routing-spectrum-assignment](routing-spectrum-assignment/eb6ed72bee3b/README.md) | Routing and spectrum assignment in elastic optical networks | Network design and telecommunications | Scenario | 4 | 303 | – | – |
| [satellites2-40](satellites2-40/d33bc76eb463/README.md) | Satellite observation scheduling | Scheduling and timetabling | Scenario | 2 | 1,410 | – | 0.6545 |
| [set-multicover-description](set-multicover-description/cb7664155605/README.md) | Weighted set multicover | Covering, partitioning and assignment | Scenario | 3 | 285 | – | – |
| [seymour](seymour/5c4205d7ba26/README.md) | Minimum set cover for local patterns in the four-color problem | Covering, partitioning and assignment | Imitation | 2 | 1,372 | – | 0.9997 |
| [shipsched](shipsched/9b6bb8a961ea/README.md) | Ship scheduling on the Kiel Canal | Transportation and routing | Scenario | 1 | 1,340 | – | 0.8925 |
| [single-machine-tardiness-description](single-machine-tardiness-description/f215bb2978f6/README.md) | Single-machine scheduling with release dates and weighted tardiness | Scheduling and timetabling | Synthetic | 3 | 63 | – | – |
| [snp-02-004-104](snp-02-004-104/5c18eab251e1/README.md) | Multi-period supply network planning with production and shipping lots | Production, supply chain and natural resources | Scenario | 3 | 144,140 | – | 0.8948 |
| [sorrell3](sorrell3/262941f344c9/README.md) | Maximum independent set | Graph problems | Synthetic | 2 | 112 | – | 0.945 |
| [sp97ar](sp97ar/d236802f8e50/README.md) | Minimum-cost railway line planning | Transportation and routing | withdrawn | 3 | – | – | 0.876 |
| [square41](square41/b686d0dbb78c/README.md) | Tiling a square with the fewest smaller integer-sided squares | Packing, cutting and knapsack | withdrawn | 1 | 4,624 | – | – |
| [state-task-network-batch-scheduling](state-task-network-batch-scheduling/dec0ccb3d6b3/README.md) | State-task network scheduling for multipurpose batch plants | Scheduling and timetabling | Scenario | 2 | 341 | – | – |
| [steel-mill-slab-design](steel-mill-slab-design/1cfa2fc328cc/README.md) | Steel mill slab design | Packing, cutting and knapsack | Synthetic | 1 | – | – | – |
| [stockholm](stockholm/4cc4c6303ec4/README.md) | Toll booth placement | Location and layout | Scenario | 2 | 728 | – | 0.9276 |
| [student-project-allocation-stable](student-project-allocation-stable/75af31d122ab/README.md) | Maximum stable student-project allocation with project preferences | Covering, partitioning and assignment | Synthetic | 3 | 1,176 | – | – |
| [swath1](swath1/d436a9e02bd3/README.md) | Shortest radar surveillance tour | Transportation and routing | Scenario | 2 | 1,457 | – | 0.6916 |
| [thor50dday](thor50dday/37b570114e58/README.md) | Minimum Steiner tree in a graph | Network design and telecommunications | withdrawn | 1 | 1,250 | – | 0.864 |
| [timtab1](timtab1/21a80681f7be/README.md) | Periodic public transport timetabling | Transportation and routing | Scenario | 2 | 301 | – | 0.8837 |
| [toll-like](toll-like/9e5091168b14/README.md) | Minimum edge deletion for signed graph balance | Graph problems | Synthetic | 1 | 597 | – | 1.0 |
| [traveling-tournament](traveling-tournament/4111709ffdd8/README.md) | Traveling tournament problem | Scheduling and timetabling | Synthetic | 1 | – | – | – |
| [triptim1](triptim1/9cb3ffaa5a10/README.md) | Minimum fleet trip timetabling | Transportation and routing | Synthetic | 2 | 3,746 | – | 0.441 |
| [tsp-time-windows-description](tsp-time-windows-description/b6df51af1943/README.md) | Asymmetric traveling salesman problem with time windows | Transportation and routing | Synthetic | 2 | 306 | – | – |
| [unitcal-7](unitcal-7/461161b62ae7/README.md) | California unit commitment with spinning reserve and power purchases | Energy and utilities | withdrawn | 2 | – | – | 0.8101 |
| [v150d30-2hopcds](v150d30-2hopcds/cd227ca55889/README.md) | Minimum relay selection for two-hop wireless communication | Network design and telecommunications | Scenario | 2 | 60 | – | 0.9739 |
| [variable-speed-pump-scheduling](variable-speed-pump-scheduling/e44c97f66dfb/README.md) | Variable-speed pump scheduling in water distribution networks | Energy and utilities | Synthetic | 4 | 792 | – | – |
| [vertex-coloring-description](vertex-coloring-description/86377ddfe3df/README.md) | Minimum vertex coloring | Graph problems | withdrawn | 2 | 3,660 | – | – |
| [wachplan](wachplan/8527d54e3695/README.md) | Cyclic watch scheduling for a sail training crew | Scheduling and timetabling | withdrawn | 1 | 3,445 | – | 0.8108 |
| [wind-farm-cable-routing-interference](wind-farm-cable-routing-interference/c210461a4187/README.md) | Wind farm turbine placement and cable routing with wake losses | Energy and utilities | withdrawn | 2 | 2,662 | – | – |
