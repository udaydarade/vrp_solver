"""
Initial Solution Builder — Solomon's I1 Greedy Insertion Heuristic.

Constructs a feasible (or near-feasible) starting solution for ALNS.

Strategy:
1. Start each route with just depot → depot.
2. Seed each route with the farthest unassigned customer from the depot.
3. Repeatedly pick the customer with the best (cheapest feasible) insertion
   across all routes.
4. If a customer cannot be inserted feasibly into any route, place it
   into the route where it causes the least infeasibility (ALNS will fix it).
"""

import random
from typing import List, Set
from models.instance import VRPInstance
from models.solution import Route, Solution
from solver.evaluator import Evaluator


def build_initial_solution(instance: VRPInstance, evaluator: Evaluator) -> Solution:
    """
    Build an initial solution using greedy insertion.
    Returns a Solution with all customers assigned.
    """
    K = instance.num_vehicles()
    depot_id = instance.depot().id
    customer_ids = [n.id for n in instance.customer_nodes()]

    if not customer_ids:
        # No customers — return empty routes
        routes = []
        for v in instance.vehicles:
            r = Route(vehicle_id=v.id, node_ids=[depot_id, depot_id])
            routes.append(evaluator.evaluate_route(r.node_ids, v))
        sol = Solution(routes=routes, total_cost=0.0, feasible=True)
        return sol

    # Initialize routes as depot→depot
    route_node_lists = []
    for v in instance.vehicles:
        start = v.start_node_id
        end = v.end_node_id
        route_node_lists.append([start, end])

    unassigned: Set[int] = set(customer_ids)

    # ------------------------------------------------------------------ #
    # Step 1: Seed each route with the farthest unassigned customer        #
    # ------------------------------------------------------------------ #
    depot_node = instance.depot()
    for v_idx in range(K):
        if not unassigned:
            break
        vehicle = instance.vehicles[v_idx]
        # Only consider customers this vehicle can actually carry
        feasible_for_vehicle = [
            nid for nid in unassigned
            if instance.get_node(nid).demand <= vehicle.capacity_kg
        ]
        if not feasible_for_vehicle:
            continue  # This vehicle can't carry any remaining customer — skip it
        farthest_id = max(
            feasible_for_vehicle,
            key=lambda nid: depot_node.distance_to(instance.get_node(nid))
        )
        route_node_lists[v_idx].insert(1, farthest_id)
        unassigned.remove(farthest_id)

    # ------------------------------------------------------------------ #
    # Step 2: Greedy insertion                                             #
    # ------------------------------------------------------------------ #
    while unassigned:
        best_customer = None
        best_vehicle_idx = None
        best_position = None
        best_cost = float('inf')
        found_feasible = False

        for cid in unassigned:
            for v_idx, vehicle in enumerate(instance.vehicles):
                pos, cost, feasible = evaluator.best_insertion(
                    route_node_lists[v_idx], cid, vehicle, feasible_only=True
                )
                if pos == -1 or not feasible:
                    continue

                # Only accept feasible insertions
                if cost < best_cost:
                    best_customer = cid
                    best_vehicle_idx = v_idx
                    best_position = pos
                    best_cost = cost

        if best_customer is None:
            # Fallback: assign remaining customers to routes by remaining capacity (greedy)
            for cid in list(unassigned):
                customer_demand = instance.get_node(cid).demand
                best_v = -1
                best_remaining = -1
                for v_idx, vehicle in enumerate(instance.vehicles):
                    current_load = sum(
                        instance.get_node(nid).demand
                        for nid in route_node_lists[v_idx][1:-1]
                    )
                    remaining_cap = vehicle.capacity_kg - current_load
                    if remaining_cap >= customer_demand and remaining_cap > best_remaining:
                        best_v = v_idx
                        best_remaining = remaining_cap
                if best_v == -1:
                    best_v = max(
                        range(len(instance.vehicles)),
                        key=lambda v: instance.vehicles[v].capacity_kg - sum(
                            instance.get_node(nid).demand
                            for nid in route_node_lists[v][1:-1]
                        )
                    )
                route_node_lists[best_v].insert(-1, cid)
                unassigned.remove(cid)
            break

        route_node_lists[best_vehicle_idx].insert(best_position, best_customer)
        unassigned.remove(best_customer)

    # ------------------------------------------------------------------ #
    # Step 3: Evaluate all routes and assemble Solution                    #
    # ------------------------------------------------------------------ #
    routes = []
    for v_idx, vehicle in enumerate(instance.vehicles):
        route = evaluator.evaluate_route(route_node_lists[v_idx], vehicle)
        routes.append(route)

    solution = Solution(routes=routes)
    solution.recompute_total_cost()
    return solution
