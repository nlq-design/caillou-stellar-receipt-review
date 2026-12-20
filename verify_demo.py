"""Reproduce the two local decisions and verify the recorded Stellar testnet anchor."""
import base64
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from policy_demo import evaluate, proposal

ROOT = Path(__file__).resolve().parent
TX = "984fee7805412683485b66c3a9129f9fafe473002eb6f5c36a335ebbf48f5f40"
URL = f"https://horizon-testnet.stellar.org/transactions/{TX}/operations"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    raw = (ROOT / "receipt.json").read_bytes()
    receipt = json.loads(raw)
    accepted, rejected = evaluate([
        receipt["request"],
        proposal("receipt-demo-denied", recipient="external"),
    ])
    require(asdict(accepted) == receipt["decision"], "Accepted decision differs from the receipt")
    require(accepted.status == "would_allow" and rejected.code == "RECIPIENT_DENIED",
            "The local decisions did not match expectations")
    digest = hashlib.sha256(raw)
    with urlopen(URL, timeout=15) as response:
        operations = json.load(response)["_embedded"]["records"]
    require(len(operations) == 1, "Expected exactly one operation in the recorded transaction")
    op = operations[0]
    require(op["transaction_successful"] and op["type"] == "manage_data"
            and op["name"] == "caillou.demo.v1", "Unexpected testnet operation")
    anchored = base64.b64decode(op["value"], validate=True)
    require(anchored in (digest.digest(), digest.hexdigest().encode("ascii")),
            "The anchored data does not match the local receipt")
    print("Approved example: simulated locally; receipt fingerprint verified on Stellar Testnet.")
    print("Denied example: RECIPIENT_DENIED locally; no rejected request or payment in this transaction.")
    print(f"SHA-256: {digest.hexdigest()}\nTransaction: {TX}")


if __name__ == "__main__":
    main()
