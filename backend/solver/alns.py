"""
ALNS — Adaptive Large Neighborhood Search

Core loop:
  1. Start from an initial solution.
  2. At each iteration:
     a. Select a destroy operator (weighted random)
     b. Select a repair operator (weighted random)
     c. Apply destroy → get partial solution + removed customers
     d. Apply repair → get new candidate solution
     e. Evaluate: accept/reject using simulated annealing criterion
     f. Update operator weights based on outcome
  3. Return the best solution found.

Operator weight update (Ropke & Pisinger 2006):
  - score += σ1 if new global best
  - score += σ2 if better than current (accepted)
  - score += σ3 if accepted but not better
  - score += 0 if rejected
  Weights are smoothed: w = (1-r)*w + r*(score/uses)
"""
import random
import math
import time
from typing import List, Callable, Tuple
from models.instance import VRPInstance
from models.solution import Solution, Route
from solver.evaluator import Evaluator
from solver.initial_solution import build_initial_solution
from solver.destroy_operators import (
    random_removal, worst_removal, related_removal, route_elimination
)
from solver.repair_operators import greedy_insertion, regret_insertion
from solver.local_search import local_search
from solver.sweep import solve_sweep


# ALNS scoring constants (Ropke & Pisinger)
SIGMA_1 = 33   # new global best
SIGMA_2 = 9    # better than current, accepted
SIGMA_3 = 3    # accepted but not better (diversification)

REACTION_FACTOR = 0.1        # how fast weights adapt (r)
INITIAL_TEMPERATURE_RATIO = 0.05   # T0 = ratio * initial_cost
COOLING_RATE = 0.999        # geometric cooling


def _weighted_choice(weights: List[float], rng: random.Random) -> int:
    """Select an index according to weights."""
    total = sum(weights)
    r = rng.uniform(0, total)
    cumulative = 0.0
    for i, w in enumerate(weights):
        cumulative += w
        if r <= cumulative:
            return i
    return len(weights) - 1


def _solution_from_lists(
    route_lists: List[List[int]],
    instance: VRPInstance,
    evaluator: Evaluator
) -> Solution:
    """Rebuild a Solution from route node lists."""
    routes = []
    for v_idx, vehicle in enumerate(instance.vehicles):
        route = evaluator.evaluate_route(route_lists[v_idx], vehicle)
        routes.append(route)
    sol = Solution(routes=routes)
    sol.recompute_total_cost()
    return sol


def solve(
    instance: VRPInstance,
    max_iterations: int = 1000,
    time_limit_seconds: float = 10.0,
    seed: int = 42,
    num_starts: int = 5
) -> Tuple[Solution, dict]:
    """
    Run ALNS on the given VRP instance with multiple random starts.
    
    Each start runs for up to max_iterations iterations, and the time limit
    is shared equally across all starts.

    Returns:
      (best_solution, combined_stats_dict)
    """
    time_per_start = time_limit_seconds / num_starts
    global_best_feasible = None
    combined_history = []
    total_iterations = 0
    total_improvements = 0
    
    for start_idx in range(num_starts):
        start_seed = seed + start_idx
        rng = random.Random(start_seed)
        evaluator = Evaluator(instance)

        # ------------------------------------------------------------------ #
        # Destroy and repair operators with initial equal weights              #
        # ------------------------------------------------------------------ #
        destroy_ops = [random_removal, worst_removal, related_removal, route_elimination]
        repair_ops  = [greedy_insertion, regret_insertion]

        destroy_weights = [1.0] * len(destroy_ops)
        repair_weights  = [1.0] * len(repair_ops)
        destroy_scores  = [0.0] * len(destroy_ops)
        repair_scores   = [0.0] * len(repair_ops)
        destroy_uses    = [0]   * len(destroy_ops)
        repair_uses     = [0]   * len(repair_ops)

        # ------------------------------------------------------------------ #
        # Initial solution                                                     #
        # ------------------------------------------------------------------ #
        current = build_initial_solution(instance, evaluator)
        best    = current.copy()

        if current.total_cost == float('inf') or current.total_cost == 0:
            # Fallback: recompute
            current.recompute_total_cost()
            best = current.copy()

        # ------------------------------------------------------------------ #
        # Simulated annealing temperature                                      #
        # ------------------------------------------------------------------ #
        T0 = max(1.0, current.total_cost * INITIAL_TEMPERATURE_RATIO)
        T  = T0

        # ------------------------------------------------------------------ #
        # Stats tracking                                                       #
        # ------------------------------------------------------------------ #
        stats = {
            "iterations": 0,
            "improvements": 0,
            "initial_cost": current.total_cost,
            "best_cost": best.total_cost,
            "history": []      # (iteration, cost) pairs for convergence plot
        }

        start_time = time.time()
        segment_length = 100   # re-normalize weights every N iterations

        # ------------------------------------------------------------------ #
        # Main ALNS loop                                                       #
        # ------------------------------------------------------------------ #
        for iteration in range(max_iterations):

            # Time limit check
            if time.time() - start_time > time_per_start:
                break

            # Select operators
            d_idx = _weighted_choice(destroy_weights, rng)
            r_idx = _weighted_choice(repair_weights, rng)

            destroy_op = destroy_ops[d_idx]
            repair_op  = repair_ops[r_idx]

            # --- Destroy ---
            partial_route_lists, removed = destroy_op(current, instance, evaluator, rng)

            if not removed:
                # Nothing was removed (e.g. empty solution) — skip
                continue

            # --- Repair ---
            # Pass a deep copy of partial route lists to avoid mutation issues
            repaired_lists = [list(r) for r in partial_route_lists]
            repaired_lists = repair_op(repaired_lists, removed, instance, evaluator, rng)

            # Skip iteration if repair failed
            if repaired_lists is None:
                continue

            candidate = _solution_from_lists(repaired_lists, instance, evaluator)

            # --- Score the outcome ---
            # All candidates are now guaranteed feasible
            score = 0

            # Always prefer feasible over infeasible (safety net)
            if not best.feasible and candidate.feasible:
                best = candidate.copy()
                current = candidate
                score = SIGMA_1
                stats["improvements"] += 1
            elif candidate.total_cost < best.total_cost - 1e-9:
                best = candidate.copy()
                current = candidate
                score = SIGMA_1
                stats["improvements"] += 1
            elif candidate.total_cost < current.total_cost - 1e-9:
                current = candidate
                score = SIGMA_2
            else:
                delta = candidate.total_cost - current.total_cost
                accept_prob = math.exp(-delta / T) if T > 1e-10 else 0.0
                if rng.random() < accept_prob:
                    current = candidate
                    score = SIGMA_3

            # Update scores
            destroy_scores[d_idx] += score
            repair_scores[r_idx]  += score
            destroy_uses[d_idx]   += 1
            repair_uses[r_idx]    += 1

            # Cool temperature
            T *= COOLING_RATE

            # Re-normalize weights every segment
            if (iteration + 1) % segment_length == 0:
                for i in range(len(destroy_weights)):
                    if destroy_uses[i] > 0:
                        new_score = destroy_scores[i] / destroy_uses[i]
                        destroy_weights[i] = (
                            (1 - REACTION_FACTOR) * destroy_weights[i] +
                            REACTION_FACTOR * new_score
                        )
                        destroy_weights[i] = max(0.01, destroy_weights[i])
                    destroy_scores[i] = 0.0
                    destroy_uses[i]   = 0

                for i in range(len(repair_weights)):
                    if repair_uses[i] > 0:
                        new_score = repair_scores[i] / repair_uses[i]
                        repair_weights[i] = (
                            (1 - REACTION_FACTOR) * repair_weights[i] +
                            REACTION_FACTOR * new_score
                        )
                        repair_weights[i] = max(0.01, repair_weights[i])
                    repair_scores[i] = 0.0
                    repair_uses[i]   = 0

            stats["iterations"] = iteration + 1
            if iteration % 50 == 0:
                stats["history"].append((iteration, round(best.total_cost, 4)))

        # ------------------------------------------------------------------ #
        # Post-processing: local search to polish the best solution           #
        # ------------------------------------------------------------------ #
        best = local_search(best, instance, evaluator)
        best.recompute_total_cost()

        stats["best_cost"] = best.total_cost
        stats["history"].append((stats["iterations"], round(best.total_cost, 4)))
        
        # Track this start's best
        total_iterations += stats["iterations"]
        total_improvements += stats["improvements"]
        combined_history.extend(stats["history"])
        
        # Update global best (simpler comparison since all solutions are feasible)
        if global_best_feasible is None or best.total_cost < global_best_feasible.total_cost:
            global_best_feasible = best.copy()
    
    # Return global best and combined stats
    final_solution = global_best_feasible
    
    combined_stats = {
        "iterations": total_iterations,
        "improvements": total_improvements,
        "initial_cost": combined_history[0][1] if combined_history else final_solution.total_cost,
        "best_cost": final_solution.total_cost,
        "history": combined_history,
        "num_starts": num_starts
    }
    
    return final_solution, combined_stats
