"""
Sweep Algorithm (Gillett & Miller, 1974)

Deterministic constructive heuristic for heterogeneous fleet VRP.
Assigns vehicles during construction — naturally respects per-vehicle capacity.

1. Compute polar angle of each customer relative to depot
2. Sort customers by angle
3. Sort vehicles by preference (fuel: best mileage first, distance: largest capacity first)
4. Sweep through customers: add to current vehicle until full, then next vehicle
5. Try multiple starting rotations, keep best
6. Apply 2-opt within each route
"""

import math
import time
from typing import List, Tuple
from models.instance import VRPInstance
from models.solution import Solution, Route
from solver.evaluator import Evaluator
from solver.local_search import two_opt


def _polar_angle(depot_x: float, depot_y: float, cx: float, cy: float) -> float:
    """Polar angle in [0, 2π) from depot to customer."""
    angle = math.atan2(cy - depot_y, cx - depot_x)
    if angle < 0:
        angle += 2 * math.pi
    return angle


def _sort_vehicles(instance: VRPInstance, min_demand: float) -> Tuple[list, list]:
    """
    Sort vehicles by preference. Filter out unusable ones.
    Returns (usable_vehicles, unusable_vehicles).
    """
    usable = [v for v in instance.vehicles if v.capacity_kg >= min_demand]
    unusable = [v for v in instance.vehicles if v.capacity_kg < min_demand]

    if instance.objective == "fuel":
        usable.sort(key=lambda v: -v.mileage_kmpl)
    else:
        usable.sort(key=lambda v: -v.capacity_kg)

    return usable, unusable


def _do_sweep(
    sorted_customers: List[Tuple[int, float, float]],
    usable_vehicles: list,
    unusable_vehicles: list,
    instance: VRPInstance
) -> List[Tuple]:
    """
    Core sweep logic.
    sorted_customers: list of (cid, angle, demand) sorted by angle.
    Returns: list of (vehicle, [customer_ids]) tuples.
    """
    vehicle_routes = []
    v_idx = 0
    current_load = 0.0
    current_customers = []

    for cid, angle, demand in sorted_customers:

        # No more usable vehicles — squeeze into existing routes
        if v_idx >= len(usable_vehicles):
            best_r = -1
            best_rem = -1
            for vr_i, (v, custs) in enumerate(vehicle_routes):
                load = sum(instance.get_node(c).demand for c in custs)
                rem = v.capacity_kg - load
                if rem >= demand and rem > best_rem:
                    best_r = vr_i
                    best_rem = rem
            if best_r != -1:
                vehicle_routes[best_r][1].append(cid)
            else:
                # Should not happen if pre-check passed
                vehicle_routes[0][1].append(cid)
            continue

        vehicle = usable_vehicles[v_idx]

        # Skip vehicles that can't even carry this single customer
        while v_idx < len(usable_vehicles) and usable_vehicles[v_idx].capacity_kg < demand:
            if current_customers:
                vehicle_routes.append((usable_vehicles[v_idx], []))
            v_idx += 1

        if v_idx >= len(usable_vehicles):
            # Overflow — same logic as above
            best_r = -1
            best_rem = -1
            for vr_i, (v, custs) in enumerate(vehicle_routes):
                load = sum(instance.get_node(c).demand for c in custs)
                rem = v.capacity_kg - load
                if rem >= demand and rem > best_rem:
                    best_r = vr_i
                    best_rem = rem
            if best_r != -1:
                vehicle_routes[best_r][1].append(cid)
            continue

        vehicle = usable_vehicles[v_idx]

        if current_load + demand <= vehicle.capacity_kg:
            current_customers.append(cid)
            current_load += demand
        else:
            # Close current route
            if current_customers:
                vehicle_routes.append((vehicle, current_customers))
            v_idx += 1

            # Find next vehicle that can carry this customer
            while v_idx < len(usable_vehicles) and usable_vehicles[v_idx].capacity_kg < demand:
                vehicle_routes.append((usable_vehicles[v_idx], []))
                v_idx += 1

            if v_idx < len(usable_vehicles):
                current_customers = [cid]
                current_load = demand
            else:
                current_customers = []
                current_load = 0.0
                # Overflow
                best_r = -1
                best_rem = -1
                for vr_i, (v, custs) in enumerate(vehicle_routes):
                    load = sum(instance.get_node(c).demand for c in custs)
                    rem = v.capacity_kg - load
                    if rem >= demand and rem > best_rem:
                        best_r = vr_i
                        best_rem = rem
                if best_r != -1:
                    vehicle_routes[best_r][1].append(cid)

    # Close last route
    if current_customers and v_idx < len(usable_vehicles):
        vehicle_routes.append((usable_vehicles[v_idx], current_customers))

    # Add empty routes for unused vehicles
    used_ids = set(v.id for v, _ in vehicle_routes)
    for v in usable_vehicles:
        if v.id not in used_ids:
            vehicle_routes.append((v, []))
    for v in unusable_vehicles:
        vehicle_routes.append((v, []))

    return vehicle_routes


def _evaluate_sweep(
    vehicle_routes: List[Tuple],
    instance: VRPInstance,
    evaluator: Evaluator,
    start_time: float,
    time_limit: float
) -> Solution:
    """Build full routes, apply 2-opt, evaluate, return Solution."""
    routes = []
    for vehicle, customer_seq in vehicle_routes:
        v_idx = next(
            i for i, v in enumerate(instance.vehicles) if v.id == vehicle.id
        )
        full = [vehicle.start_node_id] + customer_seq + [vehicle.end_node_id]

        if time.time() - start_time < time_limit * 0.9:
            full = two_opt(full, v_idx, instance, evaluator)

        route = evaluator.evaluate_route(full, vehicle)
        routes.append(route)

    # Sort by vehicle ID for consistent output
    routes.sort(key=lambda r: r.vehicle_id)
    sol = Solution(routes=routes)
    sol.recompute_total_cost()
    return sol


def solve_sweep(
    instance: VRPInstance,
    time_limit_seconds: float = 10.0,
    seed: int = 42
) -> Tuple[Solution, dict]:
    """
    Run Sweep algorithm with multiple starting angle rotations.
    Returns (best_solution, stats).
    """
    start_time = time.time()
    evaluator = Evaluator(instance)

    depot = instance.depot()
    customers = instance.customer_nodes()

    if not customers:
        routes = []
        for v in instance.vehicles:
            r = evaluator.evaluate_route([v.start_node_id, v.end_node_id], v)
            routes.append(r)
        sol = Solution(routes=routes, total_cost=0.0, feasible=True)
        return sol, {
            "iterations": 0, "improvements": 0,
            "initial_cost": 0, "best_cost": 0, "history": []
        }

    # Compute angles
    customer_angles = []
    for c in customers:
        angle = _polar_angle(depot.x, depot.y, c.x, c.y)
        customer_angles.append((c.id, angle, c.demand))
    customer_angles.sort(key=lambda x: x[1])

    min_demand = min(c.demand for c in customers)
    usable, unusable = _sort_vehicles(instance, min_demand)

    # Try multiple rotations — start sweep from each customer's angle
    best_solution = None
    best_cost = float('inf')
    num_rotations = min(len(customers), 10)

    for rot in range(num_rotations):
        if time.time() - start_time > time_limit_seconds * 0.9:
            break

        if rot == 0:
            ordered = list(customer_angles)
        else:
            offset = customer_angles[rot][1]
            ordered = []
            for cid, angle, demand in customer_angles:
                new_angle = angle - offset
                if new_angle < 0:
                    new_angle += 2 * math.pi
                ordered.append((cid, new_angle, demand))
            ordered.sort(key=lambda x: x[1])

        vr = _do_sweep(ordered, usable, unusable, instance)
        sol = _evaluate_sweep(vr, instance, evaluator, start_time, time_limit_seconds)

        if sol.feasible and sol.total_cost < best_cost:
            best_cost = sol.total_cost
            best_solution = sol

    # If no feasible rotation found, return best infeasible
    if best_solution is None:
        vr = _do_sweep(customer_angles, usable, unusable, instance)
        best_solution = _evaluate_sweep(
            vr, instance, evaluator, start_time, time_limit_seconds
        )

    stats = {
        "iterations": num_rotations,
        "improvements": 0,
        "initial_cost": best_solution.total_cost,
        "best_cost": best_solution.total_cost,
        "history": [(0, round(best_solution.total_cost, 4))]
    }

    return best_solution, stats