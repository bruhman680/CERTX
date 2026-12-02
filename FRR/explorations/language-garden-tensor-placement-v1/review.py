"""Review answer-label replies that the frozen scorer does not recognize."""
import json
from pathlib import Path
import re
import sys

from placement import summarize

HERE = Path(__file__).resolve().parent
original = json.loads((HERE / "RESULTS.json").read_text())
records, changes = [], []
for item in original["rows"]:
    reply = json.loads((HERE / "traces" / f"{item['id']}.json").read_text())["reply"]["text"]
    result = dict(item)
    labeled = re.fullmatch(r"""answer:\s*["']?([a-z]+)[.!]?["']?[.!]?""", reply.strip().casefold())
    if item["picked"] is None and labeled and labeled[1] in item["case"]["values"]:
        result.update(picked=labeled[1], correct=labeled[1] == item["case"]["gold"])
        changes.append({"id": item["id"], "answer": labeled[1], "reply": reply})
    records.append(result)
data = summarize(records)
del data["rows"]
data.update(changes=changes, rule="Post-run sensitivity check admits only a standalone Answer: <row word> reply.")
out = HERE / "CONTENT_REVIEW.json"
if out.exists():
    assert json.loads(out.read_text()) == data
elif "audit" in sys.argv[1:]:
    raise ValueError("Missing post-run review")
else:
    with out.open("x") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
print(json.dumps(data, indent=2))
