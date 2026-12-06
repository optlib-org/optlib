---
name: timetabling-and-rostering
description: Assigning events or people to time slots under rules - course, exam and school timetabling, nurse, physician and crew rostering, shift planning, sports league scheduling, and periodic (cyclic) timetabling of trips or trains.
---
Formulation
- Assignment binaries over the allowed combinations only:
  - x[e,t,r] for event e in period t and room r;
  - x[p,d,s] for person p on day d working shift s;
  - x[i,j,k] for team i hosting team j in round k.
  Do not create variables for assignments that a hard rule forbids (room too small, person unqualified or unavailable).
- Hard rules become constraints:
  - every event or lecture is scheduled the required number of times;
  - at most one event per room and period, and one shift per person and day;
  - conflicting events (shared students, teacher or curriculum) never share a period: sum over the conflict group <= 1;
  - coverage per day and shift: sum_p x[p,d,s] >= requirement;
  - forbidden successions such as a late shift followed by an early one: x[p,d,late] + x[p,d+1,early] <= 1;
  - maximum consecutive working days as sliding windows over days;
  - contract minimum and maximum shifts;
  - in sports, each team plays once per round and each pair meets the required number of times.
- Soft rules use nonnegative slack variables with penalty weights in the objective. Examples: preferences, compactness or isolated lectures, room stability, minimum working days, home/away breaks, coverage shortfall or overstaffing.
- Periodic timetabling:
  - event times pi[i] in [0, T) and an integer period offset q[a] for each activity arc;
  - l[a] <= pi[j] - pi[i] + T q[a] <= u[a];
  - minimize weighted slack or passenger travel time.

Data that keeps instances hard
- Requirements use 70-95% of available staff or room capacity.
- Heterogeneous contracts, qualifications and availability (10-30% of slots unavailable), and individual preferences.
- A conflict graph density of about 10-30%. Rooms at 1.1-1.5 times the lectures per period.
- Weighted soft constraints (weights such as 1, 2, 5, 10) make the objective informative. Pure feasibility versions are often either trivial or infeasible.
- Periodic arcs with spans u - l between a few minutes and the full period, and a cycle period of 60 or 120.

Planting a feasible solution
- Construct a schedule first: a greedy assignment that respects every hard rule, a round-robin circle method for sports, or event times for periodic timetabling.
- Then derive requirements and availability that keep it feasible. For example, set coverage requirements to the witness counts minus random slack, and never mark a witness assignment unavailable.
- Record it as the witness. Soft-rule slacks are computed from it.

Common mistakes
- Sliding windows that run past the first or last day.
- Requirements that exceed available people or rooms without a shortfall slack (infeasible).
- An event counted once per room instead of once per period.
- Creating every (event, period, room) variable when most are forbidden, which inflates size.
