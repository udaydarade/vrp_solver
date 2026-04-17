"""
Route Evaluator — the heart of the solver.

Computes for any route:
  - total_distance (km) — always computed, shown in UI
  - total_fuel (litres) — distance / vehicle.mileage_kmpl
  - optimization_cost — whichever metric the instance.objective selects;
    this is what ALNS and Clarke-Wright minimize
  - Full arrival/departure schedule
  - Feasibility (capacity_kg, time windows, working hours, max_route_time)

Called thousands of times inside ALNS — kept as fast as possible.
"""

from typing import List, Tuple
from models.instance import VRPInstance, Vehicle
from models.solution import Route, StopInfo
from utils.time_functions import compute_travel_time


class Evaluator:
    def __init__(self, instance: VRPInstance):
        self.inst = instance

    # ------------------------------------------------------------------ #
    # Primary evaluation                                                   #
    # ------------------------------------------------------------------ #

    def evaluate_route(self, node_ids: List[int], vehicle: Vehicle) -> Route:
        """
        Fully evaluate a route for a given vehicle.

        node_ids must start and end with the depot (or vehicle start/end node).
        Returns a Route with schedule, costs, and feasibility info populated.
        """
        inst  = self.inst
        route = Route(vehicle_id=vehicle.id, node_ids=list(node_ids))

        if len(node_ids) < 2:
            route.feasible = False
            route.infeasibility_reason = "Route must have at least start and end node"
            return route

        current_time        = inst.day_start
        cumulative_distance = 0.0
        total_load          = 0.0
        schedule            = []
        prev_node           = inst.get_node(node_ids[0])

        # Depot departure record
        schedule.append(StopInfo(
            node_id=prev_node.id,
            arrival_time=current_time,
            wait_time=0.0,
            service_start=current_time,
            service_end=current_time,
            cumulative_distance=0.0
        ))

        for nid in node_ids[1:]:
            next_node   = inst.get_node(nid)
            raw_dist    = prev_node.distance_to(next_node)
            distance_km = raw_dist * inst.distance_scale

            cumulative_distance += distance_km

            # Travel time (handles time-dependent speeds automatically)
            travel_mins = compute_travel_time(
                distance_km,
                current_time,
                inst.speed_segments,
                inst.default_speed
            )

            if travel_mins == float('inf'):
                route.feasible = False
                route.infeasibility_reason = (
                    f"Cannot reach node {nid} — outside speed profile coverage"
                )
                route.total_distance = cumulative_distance
                route.total_load     = total_load
                route.schedule       = schedule
                self._set_optimization_cost(route, vehicle)
                return route

            arrival_time = current_time + travel_mins

            # --- Time window check ---
            if arrival_time > next_node.latest + 1e-6:
                route.feasible = False
                route.infeasibility_reason = (
                    f"Node {nid} ({next_node.label}): arrived at "
                    f"{arrival_time:.1f} min, deadline is {next_node.latest:.1f} min"
                )
                wait_time     = 0.0
                service_start = arrival_time
            else:
                wait_time     = max(0.0, next_node.earliest - arrival_time)
                service_start = arrival_time + wait_time

            service_end = service_start + next_node.service_time

            schedule.append(StopInfo(
                node_id=nid,
                arrival_time=arrival_time,
                wait_time=wait_time,
                service_start=service_start,
                service_end=service_end,
                cumulative_distance=cumulative_distance
            ))

            # Accumulate load for every customer node (not depot)
            if nid != vehicle.start_node_id and nid != vehicle.end_node_id:
                total_load += next_node.demand

            current_time = service_end
            prev_node    = next_node

        # --- Capacity check (hard constraint) ---
        if total_load > vehicle.capacity_kg + 1e-6:
            if route.feasible:
                route.feasible = False
                route.infeasibility_reason = (
                    f"{vehicle.label} overloaded: "
                    f"{total_load:.0f} kg > capacity {vehicle.capacity_kg:.0f} kg"
                )

        # --- Max journey time check ---
        journey_time = current_time - inst.day_start
        if inst.max_route_time < float('inf') and journey_time > inst.max_route_time + 1e-6:
            if route.feasible:
                route.feasible = False
                route.infeasibility_reason = (
                    f"{vehicle.label} journey {journey_time:.0f} min "
                    f"> max allowed {inst.max_route_time:.0f} min"
                )

        # --- Working hours check ---
        if inst.has_working_hours() and current_time > inst.day_end + 1e-6:
            if route.feasible:
                route.feasible = False
                route.infeasibility_reason = (
                    f"{vehicle.label} returns at {current_time:.0f} min "
                    f"but day ends at {inst.day_end:.0f} min"
                )

        route.total_distance = cumulative_distance
        route.total_fuel     = vehicle.fuel_litres(cumulative_distance)
        route.total_time     = journey_time
        route.total_load     = total_load
        route.schedule       = schedule

        self._set_optimization_cost(route, vehicle)
        return route

    def _set_optimization_cost(self, route: Route, vehicle: Vehicle) -> None:
        """
        Set route.optimization_cost based on instance.objective.
        ALNS and CW minimize this value.
        """
        if self.inst.objective == "fuel":
            route.optimization_cost = vehicle.fuel_litres(route.total_distance)
        else:
            route.optimization_cost = route.total_distance

    # ------------------------------------------------------------------ #
    # Insertion cost helpers (called thousands of times by ALNS)          #
    # ------------------------------------------------------------------ #

    def insertion_cost(
        self,
        node_ids: List[int],
        insert_node_id: int,
        position: int,
        vehicle: Vehicle
    ) -> Tuple[float, bool]:
        """
        Marginal optimization_cost of inserting insert_node_id at position.
        Returns (delta_cost, feasible).
        """
        new_route = list(node_ids)
        new_route.insert(position, insert_node_id)

        new_eval = self.evaluate_route(new_route, vehicle)
        old_eval = self.evaluate_route(node_ids, vehicle)

        delta = new_eval.optimization_cost - old_eval.optimization_cost
        return delta, new_eval.feasible

    def best_insertion(
        self,
        node_ids: List[int],
        insert_node_id: int,
        vehicle: Vehicle,
        feasible_only: bool = False
    ) -> Tuple[int, float, bool]:
        """
        Find the best (cheapest feasible) position to insert insert_node_id.
        Returns (best_position, best_delta_cost, is_feasible).
        
        If feasible_only=True, returns (-1, inf, False) if no feasible position exists.
        If feasible_only=False, falls back to cheapest infeasible position.
        """
        best_pos      = -1
        best_cost     = float('inf')
        best_feasible = False

        for pos in range(1, len(node_ids)):
            delta, feasible = self.insertion_cost(node_ids, insert_node_id, pos, vehicle)
            if feasible and delta < best_cost:
                best_cost     = delta
                best_pos      = pos
                best_feasible = True

        if not best_feasible and not feasible_only:
            # Track cheapest infeasible position (only when allowed)
            for pos in range(1, len(node_ids)):
                new_route = list(node_ids)
                new_route.insert(pos, insert_node_id)
                ev = self.evaluate_route(new_route, vehicle)
                if ev.optimization_cost < best_cost:
                    best_cost = ev.optimization_cost
                    best_pos  = pos

        return best_pos, best_cost, best_feasible
