# Soroban testnet evidence

This is a Testnet approval fingerprint, not a payment, settlement, or Mainnet deployment.

- Contract: `CDRYZAMFTEXHKQORHFNUNKNJ2VGJJC7AIWVEVOAJUHTLROLVKFTQ4WPL`
- Demo publisher (public, Testnet-only): `GBWS63UUCN5P2ECLXEQ5SE3MCWFWQBS5VT5IUKBSNAW7VPAL5YWK6KW7`
- Wasm SHA-256: `668c06474d34540b282f2ea04514696165e38e30013942d04fe6b315eee7fd51`
- Synthetic reference: `b3150f26342157006665de91b6b2dbc7e43ee11e905f45f9564d26223782801b`
- Approval digest: `dc4d55cd33d8a2e7b40e016dd6cb6028ee4f7b4a1bdbea3187b1d6ab6daefee1`
- Contract creation: [transaction](https://stellar.expert/explorer/testnet/tx/cb10743ac8193776d7067d16dabdca4f552855b20af0a7063743884c6bf29a6d)
- One recorded receipt: [transaction](https://stellar.expert/explorer/testnet/tx/71ba7c5aff889b5ccae6bf89c7269ed824d795371dbaee25dd4a4517bdb9e179)

An anonymous Stellar RPC snapshot confirmed the exact Wasm, instance publisher, receipt digest and all three lifetimes at ledger 6347474. Each was live through ledger 6697474 when checked. This evidence does not set a wall-clock expiry or rule out network resets. The local demo and the earlier ManageData audit remain separate. No submission is implied.

## Verify the live ledger state

After installing the requirements as described in the README, run from the repository root:

```sh
.venv/bin/python soroban/verify_registry.py --contract CDRYZAMFTEXHKQORHFNUNKNJ2VGJJC7AIWVEVOAJUHTLROLVKFTQ4WPL --publisher GBWS63UUCN5P2ECLXEQ5SE3MCWFWQBS5VT5IUKBSNAW7VPAL5YWK6KW7 --wasm-sha256 668c06474d34540b282f2ea04514696165e38e30013942d04fe6b315eee7fd51 --min-ledgers-left 1
```

A successful run verifies the exact Wasm, contract publisher, receipt digest and each lifetime in a single Testnet ledger snapshot. No signing key is needed. A historical transaction link and a live registry lookup are separate forms of evidence.
