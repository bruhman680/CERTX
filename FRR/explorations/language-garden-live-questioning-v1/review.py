"""Record literal question echoes and per-case answer changes."""
import json
from pathlib import Path
import re
import sys

from live import PLAIN_QUESTION

HERE = Path(__file__).resolve().parent
result = json.loads((HERE / "RESULTS.json").read_text())
rows = result["rows"]
manual = []
for row in rows:
    text = row["text"]
    if "?" in text:
        manual.append({"id": row["id"], "reply": text,
                       "literal_question_echo": PLAIN_QUESTION.casefold() in text.casefold(),
                       "question_marks_outside_echo": text.casefold().replace(PLAIN_QUESTION.casefold(), "").count("?")})
arms = {arm: {r["case"]["id"]: r for r in rows if r["id"].startswith("test-") and
              r["id"].split("-")[2] == arm} for arm in ("fresh", "history")}
paired = {
    key: {arm: {"picked": arm_rows[key]["picked"], "correct": arm_rows[key]["correct"]}
          for arm, arm_rows in arms.items()}
    for key in sorted(arms["fresh"])
}
families = {key.rsplit("-", 1)[0] for key in paired}
summary = {
    "question_marked_replies": manual,
    "no_question_mark_replies": len(rows) - len(manual),
    "gains": [key for key, r in paired.items() if r["history"]["correct"] and not r["fresh"]["correct"]],
    "losses": [key for key, r in paired.items() if r["fresh"]["correct"] and not r["history"]["correct"]],
    "switch_pairs_correct": {
        arm: sum(arm_rows[f"{family}-{tag}"]["correct"] and arm_rows[f"{family}-abb"]["correct"]
                 for family in families for tag in ("aab", "aba"))
        for arm, arm_rows in arms.items()
    },
    "paired": paired,
}
file = HERE / "REVIEW.json"
if file.exists():
    assert json.loads(file.read_text()) == summary
elif "audit" in sys.argv[1:]:
    raise ValueError("Review missing")
else:
    with file.open("x") as out:
        json.dump(summary, out, indent=2)
        out.write("\n")
print(json.dumps({k: v for k, v in summary.items() if k != "paired"}, indent=2))
