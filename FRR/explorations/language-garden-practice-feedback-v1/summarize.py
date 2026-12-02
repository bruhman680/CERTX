"""Break down the wording and feedback scores and review simple Markdown wrappers."""
import json
from pathlib import Path
import re

from study import read, score, write, HERE

records = read(HERE / "RESULTS.json")["rows"]
review = []
for row in records:
    cleaned = re.sub(r"\*\*([^*\n]+)\*\*", r"\1", row["text"])
    cleaned = re.sub(r"""(?im)^the (?:word|symbol|item) (?=["'])""", "", cleaned)
    assessed = score(row["case"], cleaned)
    review.append({**row, "review_picked": assessed["picked"], "review_correct": assessed["correct"]})
arms = {}
for arm in sorted({r["arm"] for r in review}):
    group = [r for r in review if r["arm"] == arm]
    arms[arm] = {
        "correct": sum(r["correct"] for r in group),
        "review_correct": sum(r["review_correct"] for r in group),
        "total": len(group),
        "first_copy": sum(r["case"]["values"][0] == r["case"]["gold"] for r in group),
        "middle_copy": sum(r["case"]["values"][1] == r["case"]["gold"] for r in group),
        "last_copy": sum(r["case"]["values"][2] == r["case"]["gold"] for r in group),
    }
result = {
    "review": "Post-run sensitivity check strips Markdown bold wrappers and accepts direct subject sentences such as The word 'flute' appears twice. Incidental mentions remain excluded. The original scores remain primary.",
    "arms": arms,
    "direct_answer_review_changes": [row["name"] for row in review if row["picked"] != row["review_picked"]],
    "by_case": [
        {key: r[key] for key in ("arm", "case", "picked", "correct", "review_picked", "review_correct",
                                 "input_tokens", "stop")}
        for r in review
    ],
}
path = HERE / "SUMMARY.json"
if path.exists():
    assert read(path) == result
else:
    write(path, result)
print(json.dumps({k: v for k, v in result.items() if k != "by_case"}, indent=2))
