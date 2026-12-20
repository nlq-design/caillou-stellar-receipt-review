#!/usr/bin/env python3
"""Offline Stellar-style policy demo; no wallet or network."""
import argparse
from dataclasses import dataclass, asdict
import json
import re
import sys
import unittest

NETWORK = "stellar-testnet-simulation"
ASSET = "XLM-TEST"
RECIPIENTS = {"demo-vendor", "demo-contributor"}
PER_PAYMENT = 5_000_000
PER_BATCH = 10_000_000
FIELDS = {"id", "network", "asset", "operation", "recipient", "amount_stroops"}

@dataclass(frozen=True)
class Decision:
    id: str
    status: str
    code: str
    detail: str
    approved_total_stroops: int

def evaluate(proposals):
    if type(proposals) is not list:
        raise ValueError("input must be a JSON array")
    total, seen, out = 0, set(), []
    for index, p in enumerate(proposals, 1):
        id_ = f"row-{index}"
        if (type(p) is not dict or set(p) != FIELDS
                or any(type(p[k]) is not str for k in FIELDS - {"amount_stroops"})
                or not re.fullmatch(r"[a-z0-9-]{1,40}", p["id"])
                or type(p["amount_stroops"]) is not int or p["amount_stroops"] <= 0):
            code, detail = "BAD_INPUT", "Require exact fields, a safe ID and positive integer stroops."
        else:
            id_, amount = p["id"], p["amount_stroops"]
            if id_ in seen:
                code, detail = "DUPLICATE_ID", "The proposal ID already appeared in this batch."
            elif p["network"] != NETWORK:
                code, detail = "NETWORK_DENIED", "Only the fictional Stellar dataset is supported."
            elif p["operation"] != "payment" or p["asset"] != ASSET:
                code, detail = "SCOPE_DENIED", "Only fictional XLM payments are in scope."
            elif p["recipient"] not in RECIPIENTS:
                code, detail = "RECIPIENT_DENIED", "Recipient is not on the demo allowlist."
            elif amount > PER_PAYMENT:
                code, detail = "PAYMENT_CAP", "Amount exceeds the fictional per-payment cap."
            elif total + amount > PER_BATCH:
                code, detail = "BATCH_CAP", "Amount would exceed the fictional cumulative cap."
            else:
                code, detail = "SIMULATION_ONLY", "No transaction built, signed or sent."
                total += amount
            seen.add(id_)
        out.append(Decision(id_, "would_allow" if code == "SIMULATION_ONLY" else "blocked",
                            code, detail, total))
    return out

def proposal(id_, **updates):
    return {"id": id_, "network": NETWORK, "asset": ASSET, "operation": "payment",
            "recipient": "demo-vendor", "amount_stroops": 1_000_000} | updates

def sample():
    return [proposal("payment-one", amount_stroops=PER_PAYMENT),
            proposal("payment-two", amount_stroops=PER_PAYMENT),
            proposal("would-go-over"), proposal("payment-one"),
            proposal("mainnet-note", network="stellar-mainnet"),
            proposal("unlisted", recipient="external"),
            proposal("too-large", amount_stroops=PER_PAYMENT + 1),
            proposal("change-scope", operation="set-options")]

def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result

def _reject_constant(_):
    raise ValueError("nonfinite JSON value")

def load_input(stream):
    return json.load(stream, object_pairs_hook=_strict_object, parse_constant=_reject_constant)

class Tests(unittest.TestCase):
    def reason(self, **kw):
        return evaluate([proposal("a", **kw)])[0].code

    def test_limit_exact(self):
        ds = evaluate(sample())
        self.assertEqual([x.status for x in ds[:3]], ["would_allow", "would_allow", "blocked"])
        self.assertEqual(ds[2].approved_total_stroops, PER_BATCH)
        self.assertEqual(ds[2].code, "BATCH_CAP")

    def test_other_network(self):
        self.assertEqual(self.reason(network="stellar-mainnet"), "NETWORK_DENIED")

    def test_other_operation_or_asset(self):
        self.assertEqual(self.reason(operation="set-options"), "SCOPE_DENIED")
        self.assertEqual(self.reason(asset="USDC"), "SCOPE_DENIED")

    def test_recipient(self):
        self.assertEqual(self.reason(recipient="unknown"), "RECIPIENT_DENIED")

    def test_amount_exact_integer(self):
        for amount in (True, 1.0, -1, 0, "1"):
            with self.subTest(amount=amount):
                self.assertEqual(self.reason(amount_stroops=amount), "BAD_INPUT")

    def test_amount_over_limit(self):
        self.assertEqual(self.reason(amount_stroops=PER_PAYMENT + 1), "PAYMENT_CAP")

    def test_duplicate_after_rejection(self):
        ds = evaluate([proposal("p", recipient="unknown"), proposal("p")])
        self.assertEqual(ds[1].code, "DUPLICATE_ID")
        self.assertEqual(ds[1].approved_total_stroops, 0)

    def test_extra_fields_and_top_level(self):
        self.assertEqual(self.reason(unreviewed="write"), "BAD_INPUT")
        with self.assertRaises(ValueError):
            evaluate({})

    def test_bad_json(self):
        from io import StringIO
        for raw in ('[{"id":"a","id":"b"}]', '[NaN]'):
            with self.assertRaises(ValueError):
                load_input(StringIO(raw))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--input", type=argparse.FileType("r"),
                      help="JSON array file, or - for stdin; default is the demo")
    args = parser.parse_args()
    if args.self_test:
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        values = load_input(args.input) if args.input else sample()
        results = evaluate(values)
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"mode": NETWORK, "real_transactions": 0,
                      "decisions": [asdict(x) for x in results]}, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
