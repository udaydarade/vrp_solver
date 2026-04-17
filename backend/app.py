"""
Flask API for the VRP Solver.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, request, jsonify
from flask_cors import CORS

from models.instance import VRPInstance
from solver.alns import solve
from solver.sweep import solve_sweep

app = Flask(__name__)
CORS(app)


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "message": "VRP Solver is running"})


@app.route("/api/solve", methods=["POST"])
def solve_vrp():
    """
    Solve a VRP instance.

    New fields in request body:
      - objective:       "distance" | "fuel"
      - algorithm:       "alns"    | "sweep"
      - max_route_time:  float (minutes, optional)
      - vehicles[]:      [{id, capacity_kg, mileage_kmpl, label, ...}, ...]
    """
    try:
        data = request.get_json()
        if not data:
            return jsonify({"status": "error", "message": "No JSON body"}), 400

        if "nodes" not in data or len(data["nodes"]) < 2:
            return jsonify({
                "status": "error",
                "message": "At least 2 nodes required (depot + 1 customer)"
            }), 400

        instance      = VRPInstance.from_dict(data)
        variant       = instance.variant_name()
        algorithm     = data.get("algorithm", "alns")
        max_iter      = data.get("max_iterations", 50)
        time_limit    = data.get("time_limit", 12)

        # ── Pre-check feasibility ────────────────────────────────────────
        customers = instance.customer_nodes()
        if customers:
            max_vehicle_cap = max(v.capacity_kg for v in instance.vehicles)

            # Check 1: Can every customer be served by at least one vehicle?
            for node in customers:
                if node.demand > max_vehicle_cap:
                    return jsonify({
                        "error": True,
                        "message": f"Node '{node.label}' demands {node.demand:.0f} kg but the largest truck can only carry {max_vehicle_cap:.0f} kg. No vehicle can serve this node."
                    }), 400

            # Check 2: Is there enough usable capacity?
            min_demand = min(n.demand for n in customers)
            usable_vehicles = [v for v in instance.vehicles if v.capacity_kg >= min_demand]
            usable_capacity = sum(v.capacity_kg for v in usable_vehicles)
            total_demand = sum(n.demand for n in customers)

            if total_demand > usable_capacity:
                return jsonify({
                    "error": True,
                    "message": f"Total demand ({total_demand:.0f} kg) exceeds usable fleet capacity ({usable_capacity:.0f} kg). Trucks with capacity below {min_demand:.0f} kg cannot serve any customer. Add more trucks or increase capacity."
                }), 400

        # ── Run solver ────────────────────────────────────────────────
        if algorithm == "sweep":
            best_solution, stats = solve_sweep(
                instance,
                time_limit_seconds=time_limit
            )
        else:
            best_solution, stats = solve(
                instance,
                max_iterations=max_iter,
                time_limit_seconds=time_limit
            )

        stats["algorithm"] = algorithm
        status = "ok" if best_solution.feasible else "infeasible"

        return jsonify({
            "status":   status,
            "variant":  variant,
            "objective": instance.objective,
            "solution": best_solution.to_dict(),
            "stats":    stats,
            # Pass vehicle meta back so the frontend can label routes correctly
            "vehicles": [
                {
                    "id":           v.id,
                    "label":        v.label,
                    "capacity_kg":  v.capacity_kg,
                    "mileage_kmpl": v.mileage_kmpl
                }
                for v in instance.vehicles
            ]
        })

    except Exception as e:
        import traceback
        return jsonify({
            "status":    "error",
            "message":   str(e),
            "traceback": traceback.format_exc()
        }), 500


if __name__ == "__main__":
    app.run(debug=True, port=5000)
