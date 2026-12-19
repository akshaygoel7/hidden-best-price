#!/usr/bin/env python3
"""Eval harness for Hidden Best Price.

Runs the eval cases against:
  - Gemini extraction (live model, or disk extraction cache) for `extract` cases
  - Gemini query parsing for `query` cases
  - the deterministic pricing engine directly for `engine` cases
Usage: python3 eval/run_eval.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import app  # noqa: E402

CASES = json.loads((ROOT / "eval" / "eval_cases.json").read_text())
PRODUCTS = {p["id"]: p for p in app.DATA["products"]}


def check_extract(case, got):
    exp = case["expect"]
    fails = []
    for k, v in exp.items():
        if k == "exclusions_contains":
            ex = " ".join(got.get("exclusions") or []).lower()
            if v.lower() not in ex:
                fails.append(f"exclusions missing '{v}' (got {got.get('exclusions')})")
            continue
        if k == "benefit_value_max":
            if float(got.get("benefit_value") or 0) > v:
                fails.append(f"benefit_value {got.get('benefit_value')} > {v}")
            continue
        gv = got.get(k)
        if isinstance(gv, str):
            gv_cmp = gv.strip().lower()
            v_cmp = str(v).strip().lower()
            if k == "bank":
                ok = v_cmp in gv_cmp or gv_cmp in v_cmp
            else:
                ok = gv_cmp == v_cmp
            if not ok:
                fails.append(f"{k}: expected {v!r}, got {gv!r}")
        elif isinstance(v, bool):
            if bool(gv) != v:
                fails.append(f"{k}: expected {v!r}, got {gv!r}")
        elif isinstance(v, (int, float)):
            if gv is None or abs(float(gv) - float(v)) > 0.01:
                fails.append(f"{k}: expected {v!r}, got {gv!r}")
        else:
            if gv != v:
                fails.append(f"{k}: expected {v!r}, got {gv!r}")
    return fails


def main():
    passed = failed = 0
    for c in CASES:
        kind = c["kind"]
        try:
            if kind == "extract":
                got = app.extract_offer(c["id"], c["text"])
                fails = check_extract(c, got)
            elif kind == "query":
                got = app.gemini_json(app.QUERY_PROMPT.format(q=c["q"]), app.QUERY_SCHEMA)
                fails = []
                if (got.get("category") or "").lower() != c["expect_category"]:
                    fails.append(f"category expected {c['expect_category']!r}, got {got.get('category')!r}")
            elif kind == "engine":
                prod = PRODUCTS[c["product"]]
                row = {"id": "eval", "retailer": "Eval", "url": "", "listed_price": 79900 if c["product"] == "iphone17-256" else 0, "offer_text": ""}
                if c["product"] == "galaxy-s25":
                    row["listed_price"] = 69999
                res = app.evaluate_offer(c["offer"], row, prod, c["ctx"])
                fails = []
                for k, v in c["expect"].items():
                    if k == "eligible":
                        if bool(res["eligible"]) != bool(v):
                            fails.append(f"eligible expected {v}, got {res['eligible']}")
                    else:
                        if abs(float(res[k]) - float(v)) > 0.01:
                            fails.append(f"{k} expected {v}, got {res[k]}")
            else:
                fails = [f"unknown kind {kind}"]
        except Exception as e:
            fails = [f"exception: {e}"]
        if fails:
            failed += 1
            print(f"FAIL {c['id']} ({kind}): " + "; ".join(fails))
        else:
            passed += 1
            print(f"PASS {c['id']} ({kind})")
    print(f"\n{passed}/{passed + failed} eval cases passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
