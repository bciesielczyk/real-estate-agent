import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from scout import api, demo, market

EXAMPLE = Path(__file__).resolve().parents[1] / "profile.example.toml"


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.p = market.Profile.read(EXAMPLE)
        self.rows = demo.examples()
        self.row = self.rows[0]

    def test_strict_profile(self):
        self.assertFalse(self.p.calls.enabled)
        self.assertEqual(self.p.calls.authorized_numbers, [])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config"
            for old, new in (("700000", "-1"), ("enabled = false", "enabled = true"),
                             ("[2, 3]", "[true]"), ("= 40", "= 10000"), ("= 1.0", "= nan"),
                             ("authorized_numbers = []", 'authorized_numbers = ["abc"]')):
                path.write_text(EXAMPLE.read_text().replace(old, new))
                with self.subTest(field=old), self.assertRaises(market.ScoutError):
                    market.Profile.read(path)

    def test_filters_again_locally(self):
        for changes in ({"city": "Gdynia"}, {"transaction": "rent"}, {"rooms": 1},
                        {"price": self.p.max_price + 1}, {"areaSquareMeters": 25},
                        {"priceCurrency": "EUR"}, {"isPriceHidden": True}, {"estate": "HOUSE"},
                        {"price": float("inf")}, {"rooms": True}, {"price": -10},
                        {"status": "sold"}, {"id": "../"}, {"url": "javascript:alert(1)"}):
            with self.subTest(changes=changes):
                self.assertEqual(market.shortlist([{**self.row, **changes}], self.p), [])
        self.assertFalse(market.shortlist(self.rows, replace(self.p, districts=["Centrum"])))

    def test_comparables_exclude_self_duplicates_and_other_rooms(self):
        rows = self.rows + [self.row, dict(self.row, id=9000, rooms=2)]
        flat, comp = market.shortlist(rows, self.p)[0]
        self.assertEqual(flat.unit_price, 8900)
        self.assertEqual(comp, dict(count=4, median=10300, difference_pct=-13.6, scope="dzielnica"))
        self.rows[2]["district"] = self.rows[3]["district"] = "Centrum"
        self.assertEqual(market.shortlist(self.rows, self.p)[0][1]["scope"], "miasto")
        self.assertIsNone(market.shortlist(self.rows[:3], self.p)[0][1])

    def test_conflicting_contact_and_non_listing_response(self):
        self.assertFalse(market.shortlist([self.row, dict(self.row, phone="500000000")], self.p))
        with self.assertRaises(market.ScoutError):
            market.shortlist([{"error": "failed"}], self.p)

    def test_phone_normalization_and_contact_restrictions(self):
        for value in ("+48 500-000-000", "500000000", "0048 500000000", "(48)500000000"):
            self.assertEqual(market.phone(value), "+48500000000")
        for value in ("+49 500000000", "+48 50X00XXXX", "500000000,500000001",
                      "112", "700000000", "+48801000000", "", None, 123):
            self.assertIsNone(market.phone(value))
        no_phone = market.parse_flat(dict(self.row, description="Tu numer 500000000"))
        self.assertIsNone(no_phone.contact)
        self.assertNotIn("500000000", no_phone.description)
        for notice in ("Proszę nie dzwonić", "TYLKO SMS", "Kontakt wyłącznie pisemnie"):
            flat = market.parse_flat(dict(self.row, phones=["500000000"], description=notice))
            self.assertIsNone(flat.contact)

    def test_rent_and_limit(self):
        listing = dict(self.row, price=3000, transaction="rent")
        p = replace(self.p, transaction="rent", max_price=3500, review_limit=1)
        self.assertEqual(market.shortlist([listing], p)[0][0].price, 3000)
        self.assertIn("deposit", api.topics("rent"))
        self.assertNotIn("ownership", api.topics("rent"))
        self.assertNotIn("deposit", api.topics("sale"))

    def test_features_use_explicit_fields_only(self):
        flat = market.parse_flat(dict(self.row, floor=0, hasElevator=False, sellerType="private",
                                      features=["balkon", {"phone": "500000000"}], contactName="Tajny"))
        self.assertEqual(flat.details, {"floor": 0, "hasElevator": False,
                                        "sellerType": "private", "features": ["balkon"]})

    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "testing"})
    @patch("scout.api.request")
    def test_rejects_malformed_or_unsafe_claude_response(self, request):
        ok = dict(score=92, reason="Blisko", risk="Brak opłat", topics=["fees"], recommend=True)
        for patch_data in (dict(score=101), dict(score=True), dict(recommend="yes"),
                           dict(topics=["</script>"]), dict(topics=[]), dict(contact="500000000"),
                           dict(topics=["fees", "fees"]), dict(topics=["deposit"])):
            request.return_value = {"stop_reason": "end_turn", "content": [
                {"type": "text", "text": json.dumps({**ok, **patch_data})}]}
            with self.subTest(data=patch_data), self.assertRaises(market.ScoutError):
                api.review(self.p, market.parse_flat(self.row), None)
        for error in (None, {}, {"stop_reason": "end_turn", "content": []},
                      {"stop_reason": "max_tokens", "content": [{"type": "text", "text": json.dumps(ok)}]}):
            request.return_value = error
            with self.assertRaises(market.ScoutError):
                api.review(self.p, market.parse_flat(self.row), None)
