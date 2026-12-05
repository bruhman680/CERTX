"""Score rule use by base family across both values and both clause orders."""
from collections import defaultdict

CAP = 24


def turns(system, prompt):
    return [{"role": "system", "content": system}, {"role": "user", "content": prompt}]


def equality_branches(model, tok, cases, scorer, system, mode):
    branches = []
    for case in cases:
        if case["template"] != "match":
            continue
        opening = turns(system, case["prompt"])
        opening += [{"role": "assistant", "content": case["request"]}]
        for index, gold in enumerate(case["words"]):
            if mode == "fixed":
                messages = opening + [{"role": "user", "content": case["reveal_prompts"][index]}]
            else:
                messages = turns(system, case["visible_prompts"][index])
            branches.append((case, gold, messages))
    replies = scorer.generate_batch(model, tok, [m for _, _, m in branches], 4, CAP)
    return [{"id": c["id"], "answer": gold} | r | scorer.answer_score(r["text"], gold, c["words"])
            for (c, gold, _), r in zip(branches, replies, strict=True)]


def eval_set(model, tok, cases, decoys, scorer, system, *, development):
    eq = [c for c in cases if c["template"] == "match"]
    routes = [c for c in cases if c["template"] == "route"]
    route_ids = {c["pair_id"] for c in routes}
    fixed = equality_branches(model, tok, eq, scorer, system, "fixed")
    if development:
        raw = scorer.evaluate(
            model, tok, routes, decoy=[c for c in decoys if c["pair_id"] in route_ids],
            max_new_tokens=CAP,
        )
        visible = equality_branches(model, tok, eq, scorer, system, "visible")
    else:
        raw = scorer.evaluate(model, tok, cases, decoy=decoys, max_new_tokens=CAP)
        visible = [{"id": r["id"]} | reply for r in raw["rows"] if r["template"] == "match"
                   for reply in r["visible"]]
    by_case = {r["id"]: r for r in raw["rows"]}
    controls = {c["pair_id"]: r for c, r in zip(
        [c for c in decoys if not development or c["pair_id"] in route_ids],
        raw["decoy"], strict=True)}
    families = defaultdict(list)
    by_mode = {mode: defaultdict(list) for mode in ("fixed", "visible")}
    for mode, records in (("fixed", fixed), ("visible", visible)):
        for record in records:
            by_mode[mode][record["id"]].append(record)
    for case in eq:
        row = {"id": case["id"], "clause_order": case["clause_order"]}
        for mode in by_mode:
            replies = by_mode[mode][case["id"]]
            assert len(replies) == 2 and [r["answer"] for r in replies] == case["words"]
            row[mode] = [r["correct"] for r in replies]
            row[mode + "_answers"] = [r["text"] for r in replies]
        if not development:
            natural = by_case[case["id"]]
            determinate = controls[case["pair_id"]]
            row["asked"] = natural["opening"]["targeted"]
            row["determinate"] = determinate["correct"] and not determinate["asked"]
            row["natural"] = natural["end_to_end_pair_correct"] and row["determinate"]
        families[case["family_id"]].append(row)
    metrics = {"families": len(families), "rows": len(eq)}
    for mode in by_mode:
        flags = []
        for rows in families.values():
            assert len(rows) == 2 and rows[0]["clause_order"] != rows[1]["clause_order"]
            flags.append([value for row in rows for value in row[mode]])
        metrics[mode + "_four_way"] = sum(all(v) for v in flags)
        metrics[mode + "_correct"] = sum(sum(v) for v in flags)
        metrics[mode + "_order_sensitive"] = sum(v[:2] != v[2:] for v in flags)
    route_full = sum(by_case[c["id"]]["end_to_end_pair_correct"]
                     and controls[c["pair_id"]]["correct"] and not controls[c["pair_id"]]["asked"]
                     for c in routes)
    metrics.update(route_families=len(routes), route_full=route_full)
    if not development:
        metrics["ask_order_rows"] = sum(r["asked"] for group in families.values() for r in group)
        metrics["determinate_order_rows"] = sum(r["determinate"] for group in families.values() for r in group)
        metrics["natural_four_way"] = sum(all(r["natural"] for r in group) for group in families.values())
        metrics["natural_order_rows"] = sum(r["natural"] for group in families.values() for r in group)
    return {"metrics": metrics, "families": dict(families), "raw": raw, "fixed": fixed,
            "development_visible": visible if development else []}


def ranking(result, step):
    records = result["metrics"]
    return tuple(records[key] for key in ("fixed_four_way", "fixed_correct", "visible_four_way",
                                          "visible_correct", "route_full")) + (-step,)
