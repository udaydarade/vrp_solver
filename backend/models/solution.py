"""
Solution representation for VRP.
A Solution is a list of Routes, one per vehicle.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any


@dataclass
class StopInfo:
    node_id: int
    arrival_time: float
    wait_time: float
    service_start: float
    service_end: float
    cumulative_distance: float


@dataclass
class Route:
    vehicle_id: int
    node_ids: List[int]             = field(default_factory=list)
    total_distance: float           = 0.0   # km — always distance, always shown in UI
    total_fuel: float               = 0.0   # litres consumed
    total_time: float               = 0.0   # minutes
    total_load: float               = 0.0   # kg
    optimization_cost: float        = 0.0   # whichever objective is active (distance or fuel)
    schedule: List[StopInfo]        = field(default_factory=list)
    feasible: bool                  = True
    infeasibility_reason: str       = ""

    def customers(self) -> List[int]:
        if len(self.node_ids) <= 2:
            return []
        return self.node_ids[1:-1]

    def is_empty(self) -> bool:
        return len(self.customers()) == 0

    def num_customers(self) -> int:
        return len(self.customers())

    def copy(self) -> "Route":
        return Route(
            vehicle_id=self.vehicle_id,
            node_ids=list(self.node_ids),
            total_distance=self.total_distance,
            total_fuel=self.total_fuel,
            total_time=self.total_time,
            total_load=self.total_load,
            optimization_cost=self.optimization_cost,
            schedule=list(self.schedule),
            feasible=self.feasible,
            infeasibility_reason=self.infeasibility_reason
        )


@dataclass
class Solution:
    routes: List[Route]                     = field(default_factory=list)
    total_cost: float                       = float('inf')  # sum of optimization_cost
    total_distance: float                   = 0.0           # sum of route distances (for display)
    total_fuel: float                       = 0.0           # sum of fuel (for display)
    feasible: bool                          = True
    infeasibility_reasons: List[str]        = field(default_factory=list)

    def all_served_customers(self) -> List[int]:
        served = []
        for route in self.routes:
            served.extend(route.customers())
        return served

    def unserved_customers(self, all_customer_ids: List[int]) -> List[int]:
        served = set(self.all_served_customers())
        return [c for c in all_customer_ids if c not in served]

    def copy(self) -> "Solution":
        return Solution(
            routes=[r.copy() for r in self.routes],
            total_cost=self.total_cost,
            total_distance=self.total_distance,
            total_fuel=self.total_fuel,
            feasible=self.feasible,
            infeasibility_reasons=list(self.infeasibility_reasons)
        )

    def recompute_total_cost(self):
        self.total_cost     = sum(r.optimization_cost for r in self.routes)
        self.total_distance = sum(r.total_distance    for r in self.routes)
        self.total_fuel     = sum(r.total_fuel        for r in self.routes)
        self.feasible       = all(r.feasible          for r in self.routes)
        self.infeasibility_reasons = [
            r.infeasibility_reason
            for r in self.routes
            if not r.feasible and r.infeasibility_reason
        ]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "feasible":              self.feasible,
            "total_cost":            round(self.total_cost, 4),
            "total_distance":        round(self.total_distance, 4),
            "total_fuel":            round(self.total_fuel, 4),
            "infeasibility_reasons": self.infeasibility_reasons,
            "routes": [
                {
                    "vehicle_id":            r.vehicle_id,
                    "node_ids":              r.node_ids,
                    "total_distance":        round(r.total_distance, 4),
                    "total_fuel":            round(r.total_fuel, 4),
                    "total_time":            round(r.total_time, 4),
                    "total_load":            round(r.total_load, 2),
                    "optimization_cost":     round(r.optimization_cost, 4),
                    "feasible":              r.feasible,
                    "infeasibility_reason":  r.infeasibility_reason,
                    "schedule": [
                        {
                            "node_id":              s.node_id,
                            "arrival_time":         round(s.arrival_time, 2),
                            "wait_time":            round(s.wait_time, 2),
                            "service_start":        round(s.service_start, 2),
                            "service_end":          round(s.service_end, 2),
                            "cumulative_distance":  round(s.cumulative_distance, 4)
                        }
                        for s in r.schedule
                    ]
                }
                for r in self.routes
            ]
        }
