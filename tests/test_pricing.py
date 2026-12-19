#!/usr/bin/env python3
"""Unit tests for the deterministic pricing engine (no network needed)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import app  # noqa: E402

PRODUCTS = {p["id"]: p for p in app.DATA["products"]}
IPHONE = PRODUCTS["iphone17-256"]
LG = PRODUCTS["lg-55-4k"]
CTX_NONE = {"bank": "none", "card": "none", "payment": "any", "new_user": False, "exchange": False}
CTX_HDFC_CC = {"bank": "hdfc", "card": "credit", "payment": "card", "new_user": False, "exchange": False}
CTX_UPI = {"bank": "none", "card": "none", "payment": "upi", "new_user": False, "exchange": False}


def offer(**kw):
    base = {"benefit_type": "none", "benefit_value": 0, "benefit_unit": "amount", "max_benefit": 0,
            "min_spend": 0, "bank": "", "card_type": "", "new_user_only": False, "payment_method": "",
            "exclusions": [], "clubbable": False, "valid_until": "", "confidence": "high", "notes": ""}
    base.update(kw)
    return base


def row(price):
    return {"id": "t", "retailer": "Test", "url": "", "listed_price": price, "offer_text": ""}


class TestPricingEngine(unittest.TestCase):
    def test_flat_bank_offer_eligible(self):
        o = offer(benefit_type="bank_offer", benefit_value=4000, min_spend=49999, max_benefit=4000, bank="HDFC", card_type="credit")
        r = app.evaluate_offer(o, row(79900), IPHONE, CTX_HDFC_CC)
        self.assertTrue(r["eligible"])
        self.assertEqual(r["payable_now"], 75900)
        self.assertEqual(r["cashback"], 0)

    def test_wrong_bank_ineligible(self):
        o = offer(benefit_type="bank_offer", benefit_value=10, benefit_unit="percent", max_benefit=2000, min_spend=10000, bank="SBI", card_type="credit")
        r = app.evaluate_offer(o, row(79900), IPHONE, CTX_HDFC_CC)
        self.assertFalse(r["eligible"])
        self.assertEqual(r["payable_now"], 79900)
        self.assertTrue(any("SBI" in x for x in r["reasons_not_applied"]))

    def test_percent_cap(self):
        o = offer(benefit_type="bank_offer", benefit_value=10, benefit_unit="percent", max_benefit=2000, min_spend=10000, bank="SBI", card_type="credit")
        ctx = dict(CTX_HDFC_CC, bank="sbi")
        r = app.evaluate_offer(o, row(79900), IPHONE, ctx)
        self.assertTrue(r["eligible"])
        self.assertEqual(r["instant_discount"], 2000)
        self.assertEqual(r["payable_now"], 77900)

    def test_min_spend_blocks(self):
        o = offer(benefit_type="coupon", benefit_value=2000, min_spend=30000)
        r = app.evaluate_offer(o, row(25000), LG, CTX_NONE)
        self.assertFalse(r["eligible"])

    def test_exclusion_blocks_apple(self):
        o = offer(benefit_type="coupon", benefit_value=10, benefit_unit="percent", max_benefit=1500, min_spend=15000, exclusions=["Apple products"])
        r = app.evaluate_offer(o, row(79500), IPHONE, CTX_NONE)
        self.assertFalse(r["eligible"])

    def test_cashback_not_applied_to_payable(self):
        o = offer(benefit_type="cashback", benefit_value=5, benefit_unit="percent", max_benefit=750, payment_method="upi")
        r = app.evaluate_offer(o, row(79900), IPHONE, CTX_UPI)
        self.assertTrue(r["eligible"])
        self.assertEqual(r["payable_now"], 79900)
        self.assertEqual(r["cashback"], 750)
        self.assertEqual(r["effective_price"], 79150)

    def test_cashback_needs_upi(self):
        o = offer(benefit_type="cashback", benefit_value=5, benefit_unit="percent", max_benefit=750, payment_method="upi")
        r = app.evaluate_offer(o, row(79900), IPHONE, CTX_HDFC_CC)
        self.assertFalse(r["eligible"])

    def test_new_user_only(self):
        o = offer(benefit_type="coupon", benefit_value=10, benefit_unit="percent", max_benefit=2000, min_spend=10000, new_user_only=True)
        r = app.evaluate_offer(o, row(68999), IPHONE, CTX_NONE)
        self.assertFalse(r["eligible"])
        r2 = app.evaluate_offer(o, row(68999), IPHONE, dict(CTX_NONE, new_user=True))
        self.assertTrue(r2["eligible"])

    def test_exchange_bonus_needs_exchange(self):
        o = offer(benefit_type="exchange_bonus", benefit_value=2500)
        r = app.evaluate_offer(o, row(54490), LG, dict(CTX_NONE, exchange=False))
        self.assertFalse(r["eligible"])
        r2 = app.evaluate_offer(o, row(54490), LG, dict(CTX_NONE, exchange=True))
        self.assertTrue(r2["eligible"])
        self.assertEqual(r2["payable_now"], 51990)

    def test_discount_never_exceeds_price(self):
        o = offer(benefit_type="instant_discount", benefit_value=999999, benefit_unit="amount")
        r = app.evaluate_offer(o, row(1000), LG, CTX_NONE)
        self.assertEqual(r["payable_now"], 0)

    def test_debit_card_mismatch(self):
        o = offer(benefit_type="bank_offer", benefit_value=1000, min_spend=8000, bank="HDFC", card_type="debit")
        r = app.evaluate_offer(o, row(26490), IPHONE, CTX_HDFC_CC)
        self.assertFalse(r["eligible"])

    def test_bank_offer_requires_card_context(self):
        o = offer(benefit_type="bank_offer", benefit_value=1000, bank="HDFC", card_type="credit")
        r = app.evaluate_offer(o, row(26490), IPHONE, CTX_NONE)
        self.assertFalse(r["eligible"])


if __name__ == "__main__":
    unittest.main()
