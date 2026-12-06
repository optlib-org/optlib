---
name: set-covering-and-partitioning
description: Set covering, set partitioning, set packing and multicover models over a 0-1 matrix of rows (items, trips, customers, constraints to cover) and columns (subsets such as duties, pairings, routes, shifts, patterns).
---
Formulation
- min c x subject to A x >= 1 (covering), A x = 1 (partitioning), A x <= 1 (packing) or A x >= b (multicover), with x binary.
- Store columns sparsely as lists of covered row indices.
- When columns stand for structured objects (crew duties, pairings, vehicle routes, shifts), generate them from an underlying model rather than as random subsets:
  - trips on a timetable chained into duties and pairings (below);
  - customers with coordinates grouped into routes within vehicle capacity;
  - shifts over demand periods.
  Then derive each column's cost from the object (paid time, route length, fixed cost per duty) plus noise.
- Keep a pool of legal columns, as a pairing or route generator makes one: for each row, a number of the legal columns that contain it, drawn at random (or weighted toward cheaper ones). That number is a difficulty parameter. Every legal column, or only the cheapest ones per row, make the LP relaxation integral.

Crew pairing from a timetable (airline, railway or bus crews)
1. Shape the timetable like a real network. Airline: two or three hubs with a connection bank every 2-3 hours (arrivals in the 30 minutes before, departures in the 40 minutes after). Each aircraft flies trips from its home hub between banks: out and back to a nearby spoke (blocks of 40-120 minutes), a triangle over two spokes or a tour through another hub; a day's last trip may stop overnight at the spoke and return next morning after the crew's rest. Aircraft and days set the size. Flights between random airports at uniform times rarely connect: trivial instances.
2. Duties: connecting flights (same station, connection time within its bounds) within the duty limits on span with briefing and debriefing, flying time and legs.
3. Pairings: duties chained by rests at the same station, from a crew base back to it, at most the maximum number of duties. Keep each pairing's duties in the data for its checks.
4. Cost by the pay rules, as the pay above the flying time: a duty pays the most of its flying time, a share of its span and a guarantee; a pairing the more of its duties' sum and a share of its time away, plus per diem by the hour away and a hotel per layover.
5. Pool: about 20 pairings per flight, drawn by random extension through connections and rests, give instances of a few hundred flights that take a solver tens of seconds.
6. Planted partition: each aircraft trip as a pairing of its own (an overnight trip is two duties around the rest).

Data that keeps instances hard
- Each row is covered by several columns: at least 2 and typically 5-50. A row with a single column fixes that column in presolve.
- Columns cover a small share of rows (density about 1-5%).
- Costs grow with what a column does (its size or length) plus noise. Independent costs let a few cheap large columns dominate.
- Remove duplicate columns and columns dominated by a cheaper superset. They add size, not difficulty.
- Random weighted covering (a few hundred rows, a few thousand columns, 2-5% density, costs 1-100) is moderately hard; unicost covering is often harder.
- For partitioning, random columns almost never admit an exact partition. Plant several partitions (2-5 disjoint decompositions of the rows), then add random or structured columns.

Planting a feasible solution
- Partitioning: split the rows into disjoint groups that obey the column-generation rules; each is a column, together the witness. Make them no cheaper than the pool's alternatives: the LP relaxation picks an efficient planted partition (pairings that follow each aircraft).
- Covering: any set of columns covering every row (a greedy cover, for example).
- Multicover with requirement b[i]: check that b[i] <= the number of columns covering row i. The witness picks b[i] distinct covering columns for every row.

Common mistakes
- Rows that no column covers (infeasible).
- Columns built as tuples or sets in the data instead of lists of indices.
- A partitioning instance without a planted partition (infeasible).
- Costs from a formula that makes the LP relaxation integral.
