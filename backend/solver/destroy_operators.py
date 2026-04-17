"""
Destroy Operators for ALNS.

Each operator takes a Solution and returns:
  - modified route_node_lists (list of lists, mutable)
  - removed_customers (list of node IDs that were removed)

Three operators implemented:
  1. Random removal  — remove q random customers
  2. Worst removal   — remove the q most expensive customers (highest detour cost)
  3. Related removal — remove q customers that are geographically close to each other
     (Shaw, 1998)
"""

import random
import math
from typing import List, Tuple
from models.instance import VRPInstance
from models.solution import Solution
from solver.evaluator import Evaluator


def _solution_to_lists(solution: Solution) -> List[List[int]]:
    """Extract mutable route node lists from a solution."""
    return [list(r.node_ids) for r in solution.routes]


def _compute_removal_count(num_customers: int, fraction: float = 0.25) -> int:
    """Number of customers to remove. Remove ~25% of customers, min 1, max 15."""
    q = max(1, int(num_customers * fraction))
    return min(q, 15)


# ------------------------------------------------------------------ #
# Operator 1: Random Removal                                          #
# ------------------------------------------------------------------ #

def random_removal(
    solution: Solution,
    instance: VRPInstance,
    evaluator: Evaluator,
    rng: random.Random
) -> Tuple[List[List[int]], List[int]]:
    """Remove q randomly selected customers from the solution."""
    route_lists = _solution_to_lists(solution)
    all_customers = solution.all_served_customers()

    if not all_customers:
        return route_lists, []

    q = _compute_removal_count(len(all_customers))
    to_remove = rng.sample(all_customers, min(q, len(all_customers)))

    for nid in to_remove:
        for route in route_lists:
            if nid in route:
                route.remove(nid)
                break

    return route_lists, to_remove


# ------------------------------------------------------------------ #
# Operator 2: Worst Removal                                           #
# ------------------------------------------------------------------ #

def worst_removal(
    solution: Solution,
    instance: VRPInstance,
    evaluator: Evaluator,
    rng: random.Random
) -> Tuple[List[List[int]], List[int]]:
    """
    Remove the q customers whose removal saves the most distance.
    With some randomization (noise) so it doesn't always remove the same nodes.
    """
    route_lists = _solution_to_lists(solution)
    all_customers = solution.all_served_customers()

    if not all_customers:
        return route_lists, []

    q = _compute_removal_count(len(all_customers))

    # Compute removal savings for each customer
    savings = []
    for nid in all_customers:
        for r_idx, route in enumerate(route_lists):
            if nid in route:
                pos = route.index(nid)
                prev_node = instance.get_node(route[pos - 1])
                next_node = instance.get_node(route[pos + 1])
                curr_node = instance.get_node(nid)

                # Cost of detour through this node
                detour = (
                    prev_node.distance_to(curr_node) +
                    curr_node.distance_to(next_node) -
                    prev_node.distance_to(next_node)
                )
                # Fuel-aware: scale detour by vehicle efficiency for fuel objective
                if instance.objective == "fuel":
                    vehicle = instance.vehicles[r_idx]
                    detour = detour / vehicle.mileage_kmpl
                # Add random noise to avoid deterministic behavior
                noise = rng.uniform(0.9, 1.1)
                savings.append((nid, detour * noise))
                break

    # Sort by descending saving (most expensive nodes first)
    savings.sort(key=lambda x: -x[1])

    to_remove = [nid for nid, _ in savings[:q]]

    for nid in to_remove:
        for route in route_lists:
            if nid in route:
                route.remove(nid)
                break

    return route_lists, to_remove


# ------------------------------------------------------------------ #
# Operator 3: Related (Shaw) Removal                                  #
# ------------------------------------------------------------------ #

def related_removal(
    solution: Solution,
    instance: VRPInstance,
    evaluator: Evaluator,
    rng: random.Random
) -> Tuple[List[List[int]], List[int]]:
    """
    Remove q customers that are geographically related (close to each other).

    Algorithm (Shaw 1998):
    1. Pick a random seed customer.
    2. Sort remaining customers by relatedness to seed.
    3. Randomly pick next customer from the sorted list (biased toward top).
    4. Repeat until q removed.

    Relatedness = distance between nodes (lower = more related).
    """
    route_lists = _solution_to_lists(solution)
    all_customers = solution.all_served_customers()

    if not all_customers:
        return route_lists, []

    q = _compute_removal_count(len(all_customers))

    # Seed customer
    seed_id = rng.choice(all_customers)
    removed = [seed_id]
    remaining = [c for c in all_customers if c != seed_id]

    while len(removed) < q and remaining:
        # Use the last removed customer as reference
        ref_node = instance.get_node(removed[-1])

        # Sort remaining by distance to reference
        remaining.sort(key=lambda nid: ref_node.distance_to(instance.get_node(nid)))

        # Randomly select from the top (biased: pick from top ~50%)
        pick_from = max(1, len(remaining) // 2)
        chosen = remaining[rng.randint(0, pick_from - 1)]

        removed.append(chosen)
        remaining.remove(chosen)

    for nid in removed:
        for route in route_lists:
            if nid in route:
                route.remove(nid)
                break

    return route_lists, removed


# ------------------------------------------------------------------ #
# Operator 4: Route Elimination                                       #
# ------------------------------------------------------------------ #

def route_elimination(
    solution: Solution,
    instance: VRPInstance,
    evaluator: Evaluator,
    rng: random.Random
) -> Tuple[List[List[int]], List[int]]:
    """
    Remove all customers from the 1-2 worst-performing routes.
    Routes are scored by inefficiency: cost per customer.
    
    This often creates larger repair challenges that lead to good solutions.
    """
    route_lists = _solution_to_lists(solution)
    
    # Identify non-empty routes and score them
    route_scores = []
    for r_idx, route in enumerate(solution.routes):
        if route.num_customers() > 0:
            # Cost per customer (inefficiency score)
            if instance.objective == "fuel":
                cost = route.optimization_cost  # fuel in liters
            else:
                cost = route.total_distance    # distance in km
            
            inefficiency = cost / route.num_customers()
            route_scores.append((r_idx, inefficiency))
    
    if not route_scores:
        # No customers to remove
        return route_lists, []
    
    # Sort by inefficiency descending (worst first)
    route_scores.sort(key=lambda x: -x[1])
    
    # Pick 1-2 worst routes
    num_to_eliminate = min(2, len(route_scores))
    if len(route_scores) == 1:
        # Only one non-empty route; eliminate it
        num_to_eliminate = 1
    
    routes_to_eliminate = [r_idx for r_idx, _ in route_scores[:num_to_eliminate]]
    
    # Collect all customers from those routes
    to_remove = []
    for r_idx in routes_to_eliminate:
        for customer_id in solution.routes[r_idx].customers():
            to_remove.append(customer_id)
        # Clear the route
        route_lists[r_idx] = [route_lists[r_idx][0], route_lists[r_idx][-1]]  # Keep only depot/depot
    
    return route_lists, to_remove
