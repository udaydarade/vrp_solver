"""
Local Search Post-Processing.

Applied after ALNS converges to polish the final solution.

  1. 2-opt  — within each route, reverse segments to reduce crossings
  2. Or-opt — move single customers or segments between routes
"""

from typing import List
from models.instance import VRPInstance
from models.solution import Solution
from solver.evaluator import Evaluator


def two_opt(
    route_nodes: List[int],
    vehicle_idx: int,
    instance: VRPInstance,
    evaluator: Evaluator
) -> List[int]:
    """
    Classic 2-opt for a single route.
    Repeatedly reverses segments [i+1 .. j] if it improves total distance.
    Runs until no improvement found.
    """
    vehicle = instance.vehicles[vehicle_idx]
    improved = True

    while improved:
        improved = False
        best_route = route_nodes
        best_cost = evaluator.evaluate_route(route_nodes, vehicle).optimization_cost

        n = len(route_nodes)
        for i in range(1, n - 2):
            for j in range(i + 1, n - 1):
                # Reverse segment between i and j (inclusive)
                new_route = (
                    route_nodes[:i] +
                    list(reversed(route_nodes[i:j + 1])) +
                    route_nodes[j + 1:]
                )
                new_eval = evaluator.evaluate_route(new_route, vehicle)
                if new_eval.feasible and new_eval.optimization_cost < best_cost - 1e-9:
                    best_route = new_route
                    best_cost = new_eval.optimization_cost
                    improved = True

        route_nodes = best_route

    return route_nodes


def or_opt(
    route_lists: List[List[int]],
    instance: VRPInstance,
    evaluator: Evaluator
) -> List[List[int]]:
    """
    Or-opt: try moving single customers from one route to another.
    Also tries moving a customer to a different position within the same route.

    Accepts only improvements.
    """
    improved = True

    while improved:
        improved = False

        for src_idx in range(len(route_lists)):
            src_route = route_lists[src_idx]
            src_vehicle = instance.vehicles[src_idx]

            # Iterate over each customer in source route
            customers = src_route[1:-1]  # exclude depot at both ends

            for customer_id in customers:
                src_eval = evaluator.evaluate_route(src_route, src_vehicle)
                src_cost = src_eval.optimization_cost

                best_gain = 1e-9   # minimum improvement threshold
                best_dst_idx = -1
                best_dst_pos = -1

                # Try inserting into every route (including same route at different pos)
                for dst_idx in range(len(route_lists)):
                    dst_vehicle = instance.vehicles[dst_idx]

                    # Temporarily remove from source
                    temp_src = list(src_route)
                    temp_src.remove(customer_id)

                    if dst_idx == src_idx:
                        base_route = temp_src
                    else:
                        base_route = list(route_lists[dst_idx])

                    for pos in range(1, len(base_route)):
                        candidate = list(base_route)
                        candidate.insert(pos, customer_id)

                        dst_eval = evaluator.evaluate_route(candidate, dst_vehicle)
                        if not dst_eval.feasible:
                            continue

                        # Cost after move
                        temp_src_eval = evaluator.evaluate_route(temp_src, src_vehicle)
                        if dst_idx == src_idx:
                            new_total = dst_eval.optimization_cost
                            old_total = src_cost
                        else:
                            old_dst_eval = evaluator.evaluate_route(
                                route_lists[dst_idx], dst_vehicle
                            )
                            new_total = temp_src_eval.optimization_cost + dst_eval.optimization_cost
                            old_total = src_cost + old_dst_eval.optimization_cost

                        gain = old_total - new_total
                        if gain > best_gain:
                            best_gain = gain
                            best_dst_idx = dst_idx
                            best_dst_pos = pos

                # Apply best move found for this customer
                if best_dst_idx != -1:
                    # Remove from source
                    route_lists[src_idx].remove(customer_id)

                    if best_dst_idx == src_idx:
                        route_lists[src_idx].insert(best_dst_pos, customer_id)
                    else:
                        route_lists[best_dst_idx].insert(best_dst_pos, customer_id)

                    improved = True
                    # Rebuild src_route reference since we modified it
                    src_route = route_lists[src_idx]

    return route_lists


def local_search(solution: Solution, instance: VRPInstance, evaluator: Evaluator) -> Solution:
    """
    Apply 2-opt per route, then Or-opt across routes.
    Returns an improved Solution.
    """
    route_lists = [list(r.node_ids) for r in solution.routes]

    # 1. 2-opt within each route
    for v_idx in range(len(route_lists)):
        route_lists[v_idx] = two_opt(route_lists[v_idx], v_idx, instance, evaluator)

    # 2. Or-opt across routes
    route_lists = or_opt(route_lists, instance, evaluator)

    # Rebuild solution
    from models.solution import Route, Solution as Sol
    new_routes = []
    for v_idx, vehicle in enumerate(instance.vehicles):
        route = evaluator.evaluate_route(route_lists[v_idx], vehicle)
        new_routes.append(route)

    new_sol = Sol(routes=new_routes)
    new_sol.recompute_total_cost()
    return new_sol
