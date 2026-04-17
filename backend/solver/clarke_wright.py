"""
Clarke-Wright Savings Algorithm (Clarke & Wright, 1964)

A classical constructive heuristic for VRP. Fast, deterministic, and
produces good solutions — makes for a clean comparison against ALNS.

Algorithm:
  1. Start with K "trivial" routes: depot → customer_i → depot (one per customer)
  2. Compute savings S(i,j) = d(depot,i) + d(depot,j) - d(i,j) for all pairs
     (merging i and j into one route saves this much distance vs. two separate routes)
  3. Sort savings descending
  4. For each (i,j) pair in savings order, merge their routes if:
       a. i and j are on different routes
       b. i is at the END of its route (just before depot return)
       c. j is at the START of its route (just after depot)
       d. Merged route does not exceed vehicle capacity
       e. Merged route does not exceed max_route_time (if set)
       f. Merged route does not violate time windows (if set)
  5. After merging, assign routes to vehicles (if K vehicles, pick K longest)
  6. Apply 2-opt within each route to clean up crossings

Complexity: O(n² log n) for savings + O(n²) merging.
Quality: Within 5-15% of optimal for most instances. Faster than ALNS.
"""

import time
from typing import List, Tuple, Dict
from models.instance import VRPInstance
from models.solution import Solution, Route
from solver.evaluator import Evaluator
from solver.local_search import two_opt


def solve_clarke_wright(
    instance: VRPInstance,
    time_limit_seconds: float = 10.0,
    seed: int = 42           # unused, kept for API consistency
) -> Tuple[Solution, dict]:
    """
    Run Clarke-Wright Savings on the given VRP instance.

    Returns: (solution, stats_dict)
    """
    start_time = time.time()
    evaluator  = Evaluator(instance)

    depot      = instance.depot()
    customers  = instance.customer_nodes()
    K          = instance.num_vehicles()

    if not customers:
        routes = []
        for v in instance.vehicles:
            r = evaluator.evaluate_route([v.start_node_id, v.end_node_id], v)
            routes.append(r)
        sol = Solution(routes=routes, total_cost=0.0, feasible=True)
        return sol, {"iterations": 0, "improvements": 0, "initial_cost": 0, "best_cost": 0, "history": []}

    # ------------------------------------------------------------------ #
    # Step 1: trivial routes — one customer per route                     #
    # ------------------------------------------------------------------ #
    # Each route stored as ordered list of customer node IDs (no depot bookends yet)
    # route_of[cid] → index in active_routes
    # position_of[cid] → 'start' or 'end' (can that end be merged?)
    active_routes: List[List[int]] = [[c.id] for c in customers]
    route_of:      Dict[int, int]  = {c.id: i for i, c in enumerate(customers)}

    # ------------------------------------------------------------------ #
    # Step 2: compute all savings                                         #
    # ------------------------------------------------------------------ #
    savings: List[Tuple[float, int, int]] = []
    for i_idx, ci in enumerate(customers):
        for cj in customers[i_idx + 1:]:
            s = (
                depot.distance_to(ci) +
                depot.distance_to(cj) -
                ci.distance_to(cj)
            )
            savings.append((s, ci.id, cj.id))

    savings.sort(key=lambda x: -x[0])   # descending

    # ------------------------------------------------------------------ #
    # Step 3 & 4: merge routes greedily                                   #
    # ------------------------------------------------------------------ #
    for saving, i_id, j_id in savings:
        if saving <= 0:
            break  # no more beneficial merges

        if time.time() - start_time > time_limit_seconds * 0.7:
            break  # leave time for post-processing

        ri = route_of.get(i_id)
        rj = route_of.get(j_id)

        if ri is None or rj is None:
            continue
        if ri == rj:
            continue  # already on the same route

        route_i = active_routes[ri]
        route_j = active_routes[rj]

        # i must be at END of its route, j must be at START of its route
        # (or vice versa — try both orientations)
        merged = None

        if route_i[-1] == i_id and route_j[0] == j_id:
            merged = route_i + route_j
        elif route_j[-1] == i_id and route_i[0] == j_id:
            merged = route_j + route_i
        elif route_i[0] == i_id and route_j[-1] == j_id:
            merged = route_j + route_i
        elif route_j[0] == i_id and route_i[-1] == j_id:
            merged = route_i + route_j

        if merged is None:
            continue  # neither node is at a mergeable endpoint

        # Check feasibility of the merged route
        full_route = [0] + merged + [0]
        max_capacity_vehicle = max(instance.vehicles, key=lambda v: v.capacity_kg)
        test_eval = evaluator.evaluate_route(full_route, max_capacity_vehicle)

        if not test_eval.feasible:
            continue

        # Accept merge — update data structures
        new_idx = len(active_routes)
        active_routes.append(merged)
        active_routes[ri] = None   # type: ignore  (mark as consumed)
        active_routes[rj] = None   # type: ignore

        for cid in merged:
            route_of[cid] = new_idx

    # ------------------------------------------------------------------ #
    # Step 5: Match routes to vehicles by capacity                        #
    # ------------------------------------------------------------------ #
    # Sort routes by total demand (heaviest first)
    def route_demand(r):
        return sum(instance.get_node(nid).demand for nid in r)

    final_routes = [r for r in active_routes if r is not None]
    final_routes.sort(key=route_demand, reverse=True)

    # Sort vehicles by capacity (largest first)
    vehicle_order = sorted(range(len(instance.vehicles)), 
                           key=lambda i: instance.vehicles[i].capacity_kg, 
                           reverse=True)

    # If more routes than vehicles, merge smallest excess into nearest fitting route
    while len(final_routes) > K:
        smallest = final_routes.pop()
        best_target = -1
        best_cost = float('inf')

        for t_idx in range(len(final_routes)):
            v_idx = vehicle_order[min(t_idx, K - 1)]
            vehicle = instance.vehicles[v_idx]
            candidate = [vehicle.start_node_id] + final_routes[t_idx] + smallest + [vehicle.end_node_id]
            ev = evaluator.evaluate_route(candidate, vehicle)
            if ev.feasible and ev.optimization_cost < best_cost:
                best_cost = ev.optimization_cost
                best_target = t_idx

        if best_target == -1:
            best_target = 0
        final_routes[best_target] = final_routes[best_target] + smallest

    # Pad with empty routes if fewer routes than vehicles
    while len(final_routes) < K:
        final_routes.append([])

    # ------------------------------------------------------------------ #
    # Step 6: 2-opt within each route, assigned to matched vehicle        #
    # ------------------------------------------------------------------ #
    polished_routes = []
    for order_idx, v_idx in enumerate(vehicle_order):
        vehicle = instance.vehicles[v_idx]
        customer_seq = final_routes[order_idx] if order_idx < len(final_routes) else []
        full = [vehicle.start_node_id] + customer_seq + [vehicle.end_node_id]

        if time.time() - start_time < time_limit_seconds * 0.9:
            full = two_opt(full, v_idx, instance, evaluator)

        route = evaluator.evaluate_route(full, vehicle)
        polished_routes.append(route)

    # Reorder routes to match vehicle ID order for consistent output
    polished_routes.sort(key=lambda r: r.vehicle_id)

    solution = Solution(routes=polished_routes)
    solution.recompute_total_cost()

    elapsed = time.time() - start_time
    stats = {
        "iterations": len(savings),
        "improvements": 0,
        "initial_cost": solution.total_cost,
        "best_cost":    solution.total_cost,
        "history":      [(0, round(solution.total_cost, 4))]
    }

    return solution, stats
