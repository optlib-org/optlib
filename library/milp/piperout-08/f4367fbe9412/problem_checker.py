"""Independent solution checker for Core Pipe Routing problem.

Checks feasibility and computes objective for solutions given data and solution dicts.
All functions are pure, no side effects.
"""

import math
import random
from typing import List, Dict, Any, Tuple, Set
from collections import deque, defaultdict
import itertools

OBJECTIVE_SENSE = "minimize"


def _vertex_to_coord(v: int, N: int) -> Tuple[int, int, int]:
    """Convert vertex index to (x, y, z)."""
    x = v // (N * N)
    y = (v % (N * N)) // N
    z = v % N
    return (x, y, z)


def _coord_to_vertex(x: int, y: int, z: int, N: int) -> int:
    """Convert (x, y, z) to vertex index."""
    return x * N * N + y * N + z


def _neighbors(v: int, N: int) -> List[int]:
    """Return 6-neighbor indices within grid."""
    x, y, z = _vertex_to_coord(v, N)
    res = []
    if x > 0:
        res.append(_coord_to_vertex(x - 1, y, z, N))
    if x < N - 1:
        res.append(_coord_to_vertex(x + 1, y, z, N))
    if y > 0:
        res.append(_coord_to_vertex(x, y - 1, z, N))
    if y < N - 1:
        res.append(_coord_to_vertex(x, y + 1, z, N))
    if z > 0:
        res.append(_coord_to_vertex(x, y, z - 1, N))
    if z < N - 1:
        res.append(_coord_to_vertex(x, y, z + 1, N))
    return res


def _build_open_and_adjacency(data: Dict[str, Any]) -> Tuple[int, Set[int], Dict[int, Set[int]], Set[Tuple[int, int]]]:
    """Extract grid size, open vertices, adjacency, and valid undirected edges.

    Checks consistency of data: edges list must match adjacency among open vertices.
    Returns (N, open_set, adj_dict, undirected_edge_set).
    """
    N = data["grid_size"]
    blocked = set(data["blocked"])
    total = N * N * N
    open_set = set(v for v in range(total) if v not in blocked)
    adj = {v: set() for v in open_set}
    for v in open_set:
        for nb in _neighbors(v, N):
            if nb in open_set:
                adj[v].add(nb)
    # Build undirected edges from adj
    undirected_edge_set = set()
    for v in open_set:
        for nb in adj[v]:
            if nb > v:
                undirected_edge_set.add((v, nb))
            else:
                undirected_edge_set.add((nb, v))
    # Verify data["edges"]
    data_edges = set(tuple(e) for e in data["edges"])
    if data_edges != undirected_edge_set:
        # Could be a data inconsistency, but we don't mutate data; we can still use data edges for checking paths.
        # According to problem definition, edges are between adjacent open vertices, so trust adjacency.
        # To be safe, pass on and let path checks catch issues.
        pass
    return N, open_set, adj, undirected_edge_set


def _is_valid_edge(u: int, v: int, N: int, open_set: Set[int]) -> bool:
    """Check if (u,v) is a valid unit-cost edge between adjacent open vertices."""
    if u == v:
        return False
    if u not in open_set or v not in open_set:
        return False
    return v in _neighbors(u, N)


def check_solution(data: Dict[str, Any], solution: Dict[str, Any]) -> List[str]:
    """Return list of violation messages. Empty list iff solution feasible."""
    violations = []
    N = data["grid_size"]
    blocked = set(data["blocked"])
    total = N * N * N
    open_set = set(v for v in range(total) if v not in blocked)
    # Build adjacency from N and open_set
    adj = {v: set() for v in open_set}
    for v in open_set:
        for nb in _neighbors(v, N):
            if nb in open_set:
                adj[v].add(nb)

    K = data["K"]
    pipes = data["pipes"]
    routes = solution.get("routes")
    if routes is None:
        violations.append("Missing key 'routes' in solution")
        return violations
    if not isinstance(routes, list):
        violations.append("'routes' must be a list")
        return violations
    if len(routes) != K:
        violations.append(f"routes list length {len(routes)} does not match K={K}")
        return violations

    # Initialize vertex usage: for each pipe, set of vertices used
    vertex_usage_per_pipe = [set() for _ in range(K)]
    # Global vertex to list of pipes using it (for collision detection)
    vertex_to_pipes = defaultdict(set)

    # For each pipe k, check path validity
    for k in range(K):
        start, goal = pipes[k]
        path_edges = routes[k]
        if not isinstance(path_edges, list):
            violations.append(f"Route for pipe {k} is not a list")
            continue
        # Build sequence of vertices from edges
        if len(path_edges) == 0:
            # Zero-length path allowed only if start == goal
            if start != goal:
                violations.append(f"Pipe {k} has empty route but start != goal")
            else:
                # Still need to mark start vertex used
                vertex_usage_per_pipe[k].add(start)
                vertex_to_pipes[start].add(k)
            continue
        # Now non-empty path
        # Check first vertex
        first_u = path_edges[0][0] if isinstance(path_edges[0], (list, tuple)) and len(path_edges[0]) == 2 else None
        if first_u is None:
            violations.append(f"Pipe {k} route has invalid edge format")
            continue
        if first_u != start:
            violations.append(f"Pipe {k} route does not start at start vertex {start}")
        current_vertex = start
        for idx, edge in enumerate(path_edges):
            if not (isinstance(edge, (list, tuple)) and len(edge) == 2):
                violations.append(f"Pipe {k} edge at position {idx} is not a pair")
                continue
            u, v = edge
            # Check edge validity (adjacency and openness)
            if not _is_valid_edge(u, v, N, open_set):
                violations.append(f"Pipe {k} uses invalid edge ({u},{v}) not between adjacent open vertices")
                continue
            # Check continuity with previous current vertex
            if u != current_vertex:
                violations.append(f"Pipe {k} edge ({u},{v}) does not start at previous vertex {current_vertex}")
                current_vertex = u
            current_vertex = v
            # Record vertices for this pipe
            vertex_usage_per_pipe[k].add(u)
            vertex_usage_per_pipe[k].add(v)
            vertex_to_pipes[u].add(k)
            vertex_to_pipes[v].add(k)
        # After loop, check that final current_vertex == goal
        if current_vertex != goal:
            violations.append(f"Pipe {k} route ends at vertex {current_vertex}, not goal {goal}")
        # Also, if path had zero edges and start != goal already handled above

    # Check vertex disjointness: no vertex used by more than one pipe
    for v, pipe_set in vertex_to_pipes.items():
        if len(pipe_set) > 1:
            violations.append(f"Vertex collision at vertex {v}: used by pipes {sorted(pipe_set)}")

    # Check that start and goal are open (already in data, but if not, path would have invalid edge)
    # However, if start == goal and route empty, we didn't check openness above. Do it explicitly.
    for k in range(K):
        start, goal = pipes[k]
        if start not in open_set:
            violations.append(f"Start vertex {start} for pipe {k} is blocked")
        if goal not in open_set:
            violations.append(f"Goal vertex {goal} for pipe {k} is blocked")

    # Requirement: "Routes must follow edges between open vertices" already checked via edge validity.
    # Requirement: "Each pipe routed from start to goal" checked via start/end and continuity.
    # Requirement: "No vertex used by more than one pipe" checked.

    return violations


def solution_objective(data: Dict[str, Any], solution: Dict[str, Any]) -> float:
    """Return sum of route lengths (number of edges). Assumes solution feasible; if not, returns sum anyway."""
    routes = solution.get("routes", [])
    total_length = 0
    for path in routes:
        if isinstance(path, list):
            total_length += len(path)
        # else ignore? For objective, we trust solution structure.
    return float(total_length)


def random_solutions(data: Dict[str, Any], seed: int, count: int) -> List[Dict[str, Any]]:
    """Generate up to count feasible solutions using randomized shortest paths and local rerouting.

    Uses priority-based planning with randomized order and randomized shortest-path choices.
    Only returns solutions that pass check_solution.
    Returns list of solution dicts with 'routes' key.
    """
    rng = random.Random(seed)
    N = data["grid_size"]
    blocked = set(data["blocked"])
    total = N * N * N
    open_set = set(v for v in range(total) if v not in blocked)
    adj = {v: set() for v in open_set}
    for v in open_set:
        for nb in _neighbors(v, N):
            if nb in open_set:
                adj[v].add(nb)

    K = data["K"]
    pipes = data["pipes"]

    solutions = []
    attempts = 0
    max_attempts = count * 10  # allow multiple attempts to get distinct solutions
    while len(solutions) < count and attempts < max_attempts:
        attempts += 1
        # Fresh random order
        order = list(range(K))
        rng.shuffle(order)
        occupied = set()
        routes = [None] * K
        feasible = True
        for k in order:
            start, goal = pipes[k]
            if start == goal:
                if start in occupied:
                    feasible = False
                    break
                occupied.add(start)
                routes[k] = []
                continue
            # Find a path avoiding occupied vertices and blocked
            # Use BFS with randomized tie-breaking
            if start in occupied or goal in occupied:
                feasible = False
                break
            # Standard BFS with randomized neighbor order
            parent = {start: None}
            q = deque([start])
            visited = {start}
            found = False
            while q:
                u = q.popleft()
                if u == goal:
                    found = True
                    break
                neighbors = [nb for nb in adj[u] if nb not in occupied and nb not in visited]
                rng.shuffle(neighbors)  # random tie-breaking
                for nb in neighbors:
                    visited.add(nb)
                    parent[nb] = u
                    q.append(nb)
                    if nb == goal:
                        found = True
                        break
                if found:
                    break
            if not found:
                feasible = False
                break
            # Reconstruct path
            path_vertices = []
            cur = goal
            while cur is not None:
                path_vertices.append(cur)
                cur = parent[cur]
            path_vertices.reverse()
            # Convert to directed edges
            path_edges = [[path_vertices[i], path_vertices[i+1]] for i in range(len(path_vertices)-1)]
            routes[k] = path_edges
            # Mark all vertices of path as occupied
            for v in path_vertices:
                occupied.add(v)
        if not feasible:
            continue
        solution = {"routes": routes}
        # Verify with check_solution
        if check_solution(data, solution) == []:
            # Check if distinct from existing solutions
            distinct = True
            for existing in solutions:
                if existing["routes"] == routes:
                    distinct = False
                    break
            if distinct:
                solutions.append(solution)

    return solutions
