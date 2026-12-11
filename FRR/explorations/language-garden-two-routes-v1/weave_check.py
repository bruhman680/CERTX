"""Check two routes over every orientation and quarter-turn count on a square."""

from itertools import product
import json
from pathlib import Path


COMPASS = ("North", "East", "South", "West")
CLOCKWISE = {"North": "East", "East": "South", "South": "West", "West": "North"}
COUNTERCLOCKWISE = {"North": "West", "West": "South", "South": "East", "East": "North"}
COUNTERCLOCKWISE_REFERENCE = {
    "North": ("North", "West", "South", "East"),
    "East": ("East", "North", "West", "South"),
    "South": ("South", "East", "North", "West"),
    "West": ("West", "South", "East", "North"),
}


def add_z4(left, right):
    return (left + right) % 4


def original_story_wrapper(left, right):
    return COMPASS[add_z4(COMPASS.index(left), COMPASS.index(right))]


def direct_walk(start, steps, next_direction):
    for _ in range(steps):
        start = next_direction[start]
    return start


def compare():
    rows = []
    for start_id, steps in product(range(4), repeat=2):
        start = COMPASS[start_id]
        translated_steps = (-steps) % 4
        rows.append({
            "start": start,
            "steps": steps,
            "route_a_clockwise_target": COMPASS[add_z4(start_id, steps)],
            "original_story_wrapper": original_story_wrapper(start, COMPASS[steps]),
            "direct_clockwise": direct_walk(start, steps, CLOCKWISE),
            "counterclockwise_local_target": COUNTERCLOCKWISE_REFERENCE[start][steps],
            "counterclockwise_copied_steps": direct_walk(start, steps, COUNTERCLOCKWISE),
            "translated_counterclockwise_steps": translated_steps,
            "counterclockwise_translated_steps": direct_walk(start, translated_steps, COUNTERCLOCKWISE),
        })

    target = "route_a_clockwise_target"
    route_fields = ("original_story_wrapper", "direct_clockwise",
                    "counterclockwise_copied_steps", "counterclockwise_translated_steps")
    mismatches = {route: sum(row[route] != row[target] for row in rows) for route in route_fields}
    local_correct = {
        "clockwise": sum(row["direct_clockwise"] == row[target] for row in rows),
        "counterclockwise": sum(row["counterclockwise_copied_steps"] == row["counterclockwise_local_target"] for row in rows),
    }
    by_steps = {str(steps): sum(row["counterclockwise_copied_steps"] != row[target]
                                for row in rows if row["steps"] == steps) for steps in range(4)}
    shared_errors = {"route_a": 0, "counterclockwise_copied_steps": mismatches["counterclockwise_copied_steps"]}
    same_wrong_action_errors = sum(row[target] != "North" for row in rows)
    assert mismatches == dict(zip(route_fields, (0, 0, 8, 0), strict=True))
    assert local_correct == {"clockwise": 16, "counterclockwise": 16}
    assert by_steps == {"0": 0, "1": 4, "2": 0, "3": 4}
    assert mismatches["counterclockwise_copied_steps"] <= sum(shared_errors.values())
    assert same_wrong_action_errors == 12
    return {
        "case_count": len(rows),
        "local_correct": local_correct,
        "mismatches_against_shared_clockwise_target": mismatches,
        "copied_step_mismatches_by_step": by_steps,
        "shared_target_errors": shared_errors,
        "two_always_north_routes": {"disagreements": 0, "errors_each": same_wrong_action_errors},
        "cases": rows,
    }


if __name__ == "__main__":
    destination = Path(__file__).with_name("WEAVE_CHECK.json")
    destination.write_text(json.dumps(compare(), indent=2) + "\n", encoding="utf-8")
    print(destination)
