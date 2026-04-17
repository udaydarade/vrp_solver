"""
Repair Operators for ALNS.

Each operator takes partial route_node_lists + unassigned customers
and reinserts them, returning rebuilt route_node_lists.

Two operators implemented:
  1. Greedy insertion  — insert each customer at the cheapest feasible position
  2. Regret-2 insertion — insert customer with the highest regret first
     (difference between best and second-best insertion cost)
"""

import random
from typing import List, Set
from models.instance import VRPInstance
from solver.evaluator import Evaluator


def _best_insertion_across_routes(
    route_lists: List[List[int]],
    cid: int,
    instance: VRPInstance,
    evaluator: Evaluator
):
    """
    Find the best insertion position for customer cid across all routes.
    Only considers feasible insertions (strict mode).

    Returns:
      (best_route_idx, best_position, best_cost, is_feasible)
    """
    best_route_idx = -1
    best_pos = -1
    best_cost = float('inf')

    for r_idx, route in enumerate(route_lists):
        vehicle = instance.vehicles[r_idx]
        pos, cost, feasible = evaluator.best_insertion(
            route, cid, vehicle, feasible_only=True
        )

        if pos == -1 or not feasible:
            # No feasible insertion in this route
            continue

        if cost < best_cost:
            best_route_idx = r_idx
            best_pos = pos
            best_cost = cost

    return best_route_idx, best_pos, best_cost, (best_route_idx != -1)


# ------------------------------------------------------------------ #
# Operator 1: Greedy Insertion                                        #
# ------------------------------------------------------------------ #

def greedy_insertion(
    route_lists: List[List[int]],
    unassigned: List[int],
    instance: VRPInstance,
    evaluator: Evaluator,
    rng: random.Random
) -> List[List[int]]:
    """
    Greedy: repeatedly find the cheapest feasible insertion for any unassigned customer.
    """
    remaining = list(unassigned)
    # Shuffle to avoid always inserting in the same order (prevents local bias)
    rng.shuffle(remaining)

    while remaining:
        best_customer = None
        best_route_idx = -1
        best_pos = -1
        best_cost = float('inf')

        for cid in remaining:
            r_idx, pos, cost, feasible = _best_insertion_across_routes(
                route_lists, cid, instance, evaluator
            )

            if r_idx == -1:
                continue

            # All insertions from _best_insertion_across_routes are feasible
            if cost < best_cost:
                best_customer = cid
                best_route_idx = r_idx
                best_pos = pos
                best_cost = cost

        if best_customer is None:
            # No feasible insertion found — signal failure
            return None
        else:
            route_lists[best_route_idx].insert(best_pos, best_customer)
            remaining.remove(best_customer)

    return route_lists


# ------------------------------------------------------------------ #
# Operator 2: Regret-2 Insertion                                      #
# ------------------------------------------------------------------ #

def regret_insertion(
    route_lists: List[List[int]],
    unassigned: List[int],
    instance: VRPInstance,
    evaluator: Evaluator,
    rng: random.Random
) -> List[List[int]]:
    """
    Regret-2: prioritize inserting the customer whose best and second-best
    insertion costs differ the most (high regret = it will be costly to defer).

    This tends to produce higher-quality solutions than pure greedy.
    """
    remaining = list(unassigned)

    while remaining:
        best_customer = None
        best_route_idx = -1
        best_pos = -1
        best_regret = -float('inf')
        best_primary_cost = float('inf')

        for cid in remaining:
            # Collect best insertion cost per route (feasible positions only)
            per_route_costs = []
            for r_idx, route in enumerate(route_lists):
                vehicle = instance.vehicles[r_idx]
                pos, cost, feasible = evaluator.best_insertion(
                    route, cid, vehicle, feasible_only=True
                )
                if pos != -1:  # pos != -1 means feasible insertion found
                    per_route_costs.append((r_idx, pos, cost))

            if not per_route_costs:
                continue

            # Sort by cost (ascending)
            per_route_costs.sort(key=lambda x: x[2])

            best1 = per_route_costs[0]
            cost1 = best1[2]

            if len(per_route_costs) >= 2:
                cost2 = per_route_costs[1][2]
                regret = cost2 - cost1
            else:
                regret = float('inf')  # Only one option — very high urgency

            if regret > best_regret or (regret == best_regret and cost1 < best_primary_cost):
                best_customer = cid
                best_route_idx = best1[0]
                best_pos = best1[1]
                best_regret = regret
                best_primary_cost = cost1

        if best_customer is None:
            # No feasible insertion found — signal failure
            return None
        else:
            route_lists[best_route_idx].insert(best_pos, best_customer)
            remaining.remove(best_customer)

    return route_lists
