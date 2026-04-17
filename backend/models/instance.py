"""
VRP Instance and Node data models.
All times are in minutes from midnight. Distances in km. Demands in kg.
"""

from dataclasses import dataclass, field
from typing import List
import math


@dataclass
class Node:
    id: int
    x: float                              # canvas x coordinate
    y: float                              # canvas y coordinate
    demand: float = 50.0                   # freight demand in kg
    earliest: float = 0.0                 # time window open  (minutes from midnight)
    latest: float = float('inf')          # time window close (minutes from midnight)
    service_time: float = 10.0             # time spent servicing this node (minutes)
    label: str = ""

    def __post_init__(self):
        if not self.label:
            self.label = f"N{self.id}"

    def distance_to(self, other: "Node") -> float:
        return math.sqrt((self.x - other.x) ** 2 + (self.y - other.y) ** 2)

    def has_time_window(self) -> bool:
        return self.latest < float('inf')


@dataclass
class SpeedSegment:
    start: float    # minutes from midnight
    end: float
    speed: float    # km/h


@dataclass
class Vehicle:
    id: int
    capacity_kg: float = float('inf')   # max freight in kg (hard constraint)
    mileage_kmpl: float = 10.0          # fuel efficiency: km per litre
    start_node_id: int = 0
    end_node_id: int = 0
    label: str = ""

    def __post_init__(self):
        if not self.label:
            self.label = f"Truck {self.id + 1}"

    # Alias so existing evaluator code (vehicle.capacity) keeps working
    @property
    def capacity(self) -> float:
        return self.capacity_kg

    def fuel_litres(self, distance_km: float) -> float:
        """Litres consumed to travel distance_km."""
        if self.mileage_kmpl <= 0:
            return float('inf')
        return distance_km / self.mileage_kmpl


@dataclass
class VRPInstance:
    nodes: List[Node]
    vehicles: List[Vehicle]
    speed_segments: List[SpeedSegment] = field(default_factory=list)
    default_speed: float = 60.0
    day_start: float = 0.0
    day_end: float = float('inf')
    distance_scale: float = 1.0
    max_route_time: float = float('inf')   # max journey minutes per vehicle
    objective: str = "distance"            # "distance" | "fuel"

    # ------------------------------------------------------------------ #
    # Variant detection                                                    #
    # ------------------------------------------------------------------ #

    def has_time_windows(self) -> bool:
        return any(n.has_time_window() for n in self.nodes if n.id != 0)

    def has_time_dependent_speeds(self) -> bool:
        return len(self.speed_segments) > 0

    def has_working_hours(self) -> bool:
        return self.day_end < float('inf')

    def has_capacity_constraints(self) -> bool:
        return any(v.capacity_kg < float('inf') for v in self.vehicles)

    def variant_name(self) -> str:
        if self.has_time_dependent_speeds():
            return "TD-VRPTW"
        if self.has_time_windows():
            return "VRPTW"
        if len(self.vehicles) > 1:
            return "mVRP"
        return "TSP"

    # ------------------------------------------------------------------ #
    # Convenience                                                          #
    # ------------------------------------------------------------------ #

    def num_customers(self) -> int:
        return len(self.nodes) - 1

    def customer_nodes(self) -> List[Node]:
        return [n for n in self.nodes if n.id != 0]

    def get_node(self, node_id: int) -> Node:
        return self.nodes[node_id]

    def depot(self) -> Node:
        return self.nodes[0]

    def num_vehicles(self) -> int:
        return len(self.vehicles)

    def total_demand(self) -> float:
        return sum(n.demand for n in self.customer_nodes())

    # ------------------------------------------------------------------ #
    # Factory from raw dict (from API request)                             #
    # ------------------------------------------------------------------ #

    @classmethod
    def from_dict(cls, data: dict) -> "VRPInstance":
        """
        Build a VRPInstance from the JSON payload.

        Vehicle fields:
          id, capacity_kg, mileage_kmpl, label, start_node_id, end_node_id

        Top-level fields:
          objective: "distance" | "fuel"
          max_route_time: float (minutes, optional)
        """
        nodes = [
            Node(
                id=n["id"],
                x=n["x"],
                y=n["y"],
                demand=float(n.get("demand", 0.0)),
                earliest=n.get("earliest", 0.0),
                latest=n.get("latest", float('inf')),
                service_time=n.get("service_time", 0.0),
                label=n.get("label", f"N{n['id']}")
            )
            for n in data["nodes"]
        ]

        vehicles = [
            Vehicle(
                id=v["id"],
                # accept both capacity_kg (new) and capacity (legacy)
                capacity_kg=float(v.get("capacity_kg", v.get("capacity", float('inf')))),
                mileage_kmpl=float(v.get("mileage_kmpl", 10.0)),
                start_node_id=v.get("start_node_id", 0),
                end_node_id=v.get("end_node_id", 0),
                label=v.get("label", f"Truck {v['id'] + 1}")
            )
            for v in data.get("vehicles", [{"id": 0}])
        ]

        speed_segments = [
            SpeedSegment(start=s["start"], end=s["end"], speed=s["speed"])
            for s in data.get("speed_segments", [])
        ]

        return cls(
            nodes=nodes,
            vehicles=vehicles,
            speed_segments=speed_segments,
            default_speed=data.get("default_speed", 60.0),
            day_start=data.get("day_start", 0.0),
            day_end=data.get("day_end", float('inf')),
            distance_scale=data.get("distance_scale", 1.0),
            max_route_time=data.get("max_route_time", float('inf')),
            objective=data.get("objective", "distance")
        )
