# Caillou Crypto: approval receipt review

A read-only demo for reviewing approval evidence from a simulated payment agent. It checks the approval fingerprint against a Soroban registry running on **Stellar Testnet**. The browser demo shows why a match in payment fields alone does not establish settlement.

**No payments were sent.** The policy is evaluated locally. The deployed contract keeps an approval fingerprint; it neither runs the policy nor moves funds.

## Start here

1. Open `review.html` to try the four synthetic discrepancy cases. The page makes no network calls.
2. See [the Stellar Testnet evidence](SOROBAN_TESTNET.md) to inspect the live contract and its synthetic receipt without a wallet.
3. Run the tests from this repository root (Python 3.10+ and Node.js 18+):

```sh
python3 policy_demo.py --self-test
node --test review.test.cjs
python3 -m venv .venv
.venv/bin/python -m pip install -r soroban/requirements.txt
(cd soroban && ../.venv/bin/python -m unittest -q)
(cd soroban/artifacts && sha256sum -c SHA256SUMS)
```

For a separate historical check, `python3 verify_demo.py` reads the earlier Testnet ManageData transaction via Horizon. That transaction is not the deployed contract. Both checks are read-only and use only public demo data. Testnet may reset; an unavailable result is not proof of a failed payment.

Contract source and pinned build inputs are in `soroban/`. To rebuild for inspection, use the Stellar CLI 30.1.0, Rust with the `wasm32v1-none` target, and `stellar contract build --locked` from that directory.
