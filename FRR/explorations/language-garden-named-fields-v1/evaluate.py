"""Score named-field contrasts across equal records, rule orders, and follow-ups."""
from collections import defaultdict

CAP = 24
FLOORS = ("complete", "targeted", "reveal_correct")


def turns(system, prompt):
    return [{"role": "system", "content": system}, {"role": "user", "content": prompt}]


def fixed(model, tok, cases, scorer, system):
    branches = []
    for case in cases:
        opening = turns(system, case["prompt"]) + [{"role": "assistant", "content": case["request"]}]
        for index, gold in enumerate(case["words"]):
            prompt = case["reveal_prompts"][index]
            branches.append((case, index, gold, opening + [{"role": "user", "content": prompt}]))
    raw = scorer.generate_batch(model, tok, [m for _, _, _, m in branches], 4, CAP)
    records = [
        {"case": case["id"], "family": case["family_id"], "named_variant": case["named_variant"],
         "clause_order": case["clause_order"], "branch": index, "answer": gold}
        | reply | scorer.answer_score(reply["text"], gold, case["words"])
        for (case, index, gold, _), reply in zip(branches, raw, strict=True)
    ]
    by_family = defaultdict(list)
    same_row = defaultdict(list)
    for record in records:
        by_family[record["family"]].append(record)
        same_row[(record["family"], record["clause_order"], record["branch"])].append(record)
    for partners in same_row.values():
        a, b = partners
        assert a["answer"] != b["answer"] and a["named_variant"] != b["named_variant"]
    stats = {
        "families": len(by_family),
        "complete": sum(all(r["correct"] for r in group) for group in by_family.values()),
        "answers": sum(r["correct"] for r in records),
        "answer_total": len(records),
        "named_switch_complete": sum(all(r["correct"] for r in pair) for pair in same_row.values()),
        "named_switch_total": len(same_row),
    }
    assert all(len(x) == 8 for x in by_family.values())
    return {"scores": stats, "records": records}


def natural(model, tok, cases, decoys, scorer):
    data = scorer.evaluate(model, tok, cases, decoy=decoys, max_new_tokens=CAP)
    c = {row["id"]: row for row in data["decoy"]}
    grouped = defaultdict(list)
    for case, row in zip(cases, data["rows"], strict=True):
        assert row["id"] == case["id"]
        counterpart = c[case["pair_id"] + "-decoy"]
        direct = counterpart["correct"] and not counterpart["asked"]
        grouped[case["family_id"]].append(row["end_to_end_pair_correct"] and direct)
    return {"scores": {
        "families": len(grouped), "complete": sum(all(flags) for flags in grouped.values()),
        "layouts": len(cases), "complete_layouts": sum(sum(flags) for flags in grouped.values()),
        "targeted": data["summary"]["hidden_targeted"],
        "determinate_direct": sum(row["correct"] and not row["asked"] for row in c.values()),
    }, "raw": data}


def retention_summary(raw, *, use_decoy):
    by_decoy = {r["id"]: r for r in raw["decoy"]}
    rows = raw["rows"]
    complete = [r["end_to_end_pair_correct"] for r in rows]
    if use_decoy:
        complete = [ok and by_decoy[r["id"] + "-decoy"]["correct"]
                    and not by_decoy[r["id"] + "-decoy"]["asked"]
                    for ok, r in zip(complete, rows, strict=True)]
    return {
        "families": len(rows),
        "complete": sum(complete),
        "targeted": sum(r["opening"]["targeted"] for r in rows),
        "reveal_correct": sum(b["correct"] for r in rows for b in r["reveal"]),
        "visible_correct": sum(b["correct"] for r in rows for b in r["visible"]),
        "determinate_direct": sum(r["correct"] and not r["asked"] for r in raw["decoy"]),
        "determinate_total": len(raw["decoy"]),
    }


def rank(result, step):
    s = result["named"]
    return s["complete"], s["named_switch_complete"], s["answers"], -step


def deficits(report, reference):
    return {task: {k: scores[k] - reference["retention"][task][k]
                   for k in FLOORS if scores[k] < reference["retention"][task][k]}
            for task, scores in report["retention"].items()
            if any(scores[k] < reference["retention"][task][k] for k in FLOORS)}
