"""Enumerate the two routes in the folded-letter story."""
from itertools import product
import json

LETTERS = (
    {"name": "Neri's bookmark", "mark": "V", "purpose": "find a passage"},
    {"name": "Child's receipt", "mark": "V", "purpose": "show it was read"},
)
ACTIONS = {"find a passage": "reopen at the marked passage",
           "show it was read": "record the letter as read"}


def enumerate_routes(include_purpose):
    """Score every deterministic destination policy on the two letters."""
    fields = ("mark", "purpose") if include_purpose else ("mark",)
    summaries = [tuple(letter[field] for field in fields) for letter in LETTERS]
    views = list(dict.fromkeys(summaries))
    reference = [ACTIONS[letter["purpose"]] for letter in LETTERS]
    policies = []
    for choices in product(ACTIONS.values(), repeat=len(views)):
        policy = dict(zip(views, choices, strict=True))
        destination = [policy[summary] for summary in summaries]
        errors = sum(expected != actual for expected, actual in zip(reference, destination, strict=True))
        policies.append({
            "policy": [{"summary": list(view), "action": action} for view, action in policy.items()],
            "solve_then_translate": reference, "translate_then_solve": destination,
            "disagreements": errors,
        })
    return {"carried_fields": list(fields), "histories": len(LETTERS),
            "least_disagreement": min(row["disagreements"] for row in policies),
            "all_policies": policies}


results = {"letters": LETTERS,
           "fold_only": enumerate_routes(include_purpose=False),
           "fold_and_purpose": enumerate_routes(include_purpose=True)}
assert results["fold_only"]["least_disagreement"] == 1
assert results["fold_and_purpose"]["least_disagreement"] == 0
if __name__ == "__main__":
    print(json.dumps(results, ensure_ascii=False, indent=2))
