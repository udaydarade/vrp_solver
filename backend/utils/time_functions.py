"""
Time-dependent travel time functions.

Speed profile is a list of SpeedSegments (start, end, speed).
All times are in minutes from midnight.
Distances are in km (after applying distance_scale).
"""

from typing import List
from models.instance import SpeedSegment


def speed_at(time: float, segments: List[SpeedSegment], default_speed: float) -> float:
    """Return the speed (km/h) at a given time."""
    for seg in segments:
        if seg.start <= time < seg.end:
            return seg.speed
    return default_speed


def next_segment_boundary(time: float, segments: List[SpeedSegment]) -> float:
    """
    Return the time (in minutes) until the next speed zone boundary.
    Returns infinity if no upcoming boundary exists.
    """
    for seg in segments:
        if seg.start > time:
            return seg.start - time
        if seg.start <= time < seg.end:
            return seg.end - time
    return float('inf')


def compute_travel_time(
    distance_km: float,
    departure_time: float,
    segments: List[SpeedSegment],
    default_speed: float
) -> float:
    """
    Compute travel time (in minutes) for a given distance starting
    at departure_time, using the piecewise speed profile.

    If no segments are provided, uses default_speed throughout.

    Algorithm:
      Walk forward in time, consuming distance zone-by-zone.
      In each zone, compute how far we'd travel before the zone ends.
      If we finish in this zone, interpolate the exact finish time.
      Otherwise, consume the zone and move to the next.
    """
    if distance_km <= 0:
        return 0.0

    if not segments:
        # Constant speed case
        return (distance_km / default_speed) * 60.0  # convert hours → minutes

    remaining_km = distance_km
    current_time = departure_time

    MAX_ITERATIONS = 10_000  # safety guard against infinite loops
    iteration = 0

    while remaining_km > 1e-9 and iteration < MAX_ITERATIONS:
        iteration += 1

        spd = speed_at(current_time, segments, default_speed)   # km/h
        spd_per_min = spd / 60.0                                 # km/min

        if spd_per_min <= 0:
            # No movement possible (e.g. outside working hours with 0 speed)
            # Return a large penalty instead of infinite loop
            return float('inf')

        # Time until next zone boundary (in minutes)
        boundary_mins = next_segment_boundary(current_time, segments)

        # Distance we can cover before the boundary
        dist_in_zone = spd_per_min * boundary_mins

        if dist_in_zone >= remaining_km:
            # We finish within this zone
            current_time += remaining_km / spd_per_min
            remaining_km = 0.0
        else:
            # Cross into the next zone
            remaining_km -= dist_in_zone
            current_time += boundary_mins

    return current_time - departure_time   # total travel time in minutes


def format_time(minutes: float) -> str:
    """Convert minutes-from-midnight to HH:MM string."""
    if minutes == float('inf'):
        return "∞"
    h = int(minutes) // 60
    m = int(minutes) % 60
    return f"{h:02d}:{m:02d}"


def parse_time(time_str: str) -> float:
    """Convert HH:MM string to minutes from midnight."""
    parts = time_str.strip().split(":")
    return int(parts[0]) * 60 + int(parts[1])
