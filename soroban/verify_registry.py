#!/usr/bin/env python3
"""Read only: verify three pinned Soroban Testnet ledger entries in one RPC snapshot."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import requests

from stellar_sdk import Address, StrKey, scval, xdr

RPC = "https://soroban-testnet.stellar.org"
PASSPHRASE = "Test SDF Network ; September 2015"
DOMAIN = b"caillou.soroban.receipt.v1\0"
ROOT = Path(__file__).resolve().parents[1]
PERSISTENT = xdr.ContractDataDurability.PERSISTENT
INSTANCE = xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE)
PUBLISHER = scval.to_vec([scval.to_symbol("Publisher")])


def sha(data):
    return hashlib.sha256(data).digest()


def demo_material():
    blob = (ROOT / "receipt.json").read_bytes()
    receipt = json.loads(blob)
    archive = json.loads((ROOT / "verification.json").read_bytes())
    digest = sha(blob)
    if (digest.hex() != archive["sha256"]
            or archive["network"] != "Stellar Testnet"
            or archive["operation"] != "manage_data"
            or archive["payment_operations"] != 0
            or receipt["decision"]["id"] != "receipt-demo-accepted"):
        raise ValueError("Archived local receipt and anchor do not match")
    return sha(DOMAIN + receipt["decision"]["id"].encode("ascii")), digest


def rpc(method, params=None):
    if method not in {"getNetwork", "getLedgerEntries"}:
        raise ValueError("RPC method is not read-only")
    payload = {"jsonrpc":"2.0", "id":1, "method":method, "params":params or {}}
    with requests.post(RPC, json=payload, timeout=15, allow_redirects=False, stream=True) as result:
        if result.status_code != 200:
            raise ValueError(f"Stellar RPC returned HTTP {result.status_code}")
        data = bytearray()
        for chunk in result.iter_content(chunk_size=65536):
            data.extend(chunk)
            if len(data) > 4_000_000:
                raise ValueError("RPC result too large")
        response = json.loads(data)
    if response.get("id") != 1 or "result" not in response:
        raise ValueError("RPC result unavailable")
    return response["result"]


def keys_for(contract_id, wasm_digest, reference_id):
    addr = Address(contract_id).to_xdr_sc_address()
    def data_key(key):
        return xdr.LedgerKey(xdr.LedgerEntryType.CONTRACT_DATA,
            contract_data=xdr.LedgerKeyContractData(addr, key, PERSISTENT))
    receipt_key = scval.to_vec([scval.to_symbol("Receipt"), scval.to_bytes(reference_id)])
    return {
        "instance":data_key(INSTANCE),
        "wasm":xdr.LedgerKey(xdr.LedgerEntryType.CONTRACT_CODE,
                             contract_code=xdr.LedgerKeyContractCode(xdr.Hash(wasm_digest))),
        "receipt":data_key(receipt_key),
    }


def verify_snapshot(result, keymap, publisher, wasm_digest, receipt_digest, min_left):
    latest = result["latestLedger"]
    if type(latest) is not int or latest < 1:
        raise ValueError("Invalid snapshot ledger")
    by_key = {key.to_xdr(): name for name, key in keymap.items()}
    rows = result["entries"]
    if not isinstance(rows, list) or len(rows) != len(by_key):
        raise ValueError("Missing or unavailable instance, Wasm, or receipt ledger entry")
    expected = {}
    decoded = {}
    ttl = {}
    for row in rows:
        key_text = row.get("key")
        if key_text not in by_key or key_text in expected:
            raise ValueError("Unknown or duplicate ledger entry")
        expected[key_text] = True
        name = by_key[key_text]
        live = row.get("liveUntilLedgerSeq")
        if type(live) is not int or live <= latest or live - latest < min_left:
            raise ValueError(f"{name} lifetime missing, expired, or below requested margin")
        ttl[name] = {"live_until_ledger":live, "ledgers_left":live-latest}
        entry = xdr.LedgerEntryData.from_xdr(row["xdr"])
        requested = keymap[name]
        if entry.type != requested.type:
            raise ValueError(f"{name} ledger type mismatch")
        if name == "wasm":
            code = entry.contract_code
            if code.hash.hash != wasm_digest or sha(code.code) != wasm_digest:
                raise ValueError("Wasm payload/hash mismatch")
            continue
        data = entry.contract_data
        want = requested.contract_data
        if data.contract != want.contract or data.key != want.key or data.durability != PERSISTENT:
            raise ValueError(f"{name} decoded key mismatch")
        decoded[name] = data.val
    instance = decoded["instance"]
    if instance.type != xdr.SCValType.SCV_CONTRACT_INSTANCE:
        raise ValueError("Invalid instance value")
    executable = instance.instance.executable
    if executable.type != xdr.ContractExecutableType.CONTRACT_EXECUTABLE_WASM or executable.wasm_hash.hash != wasm_digest:
        raise ValueError("Instance references a different Wasm")
    storage = instance.instance.storage
    owners = [] if storage is None else [e.val for e in storage.sc_map if e.key == PUBLISHER]
    if len(owners) != 1 or owners[0] != Address(publisher).to_xdr_sc_val():
        raise ValueError("Instance publisher does not match pinned demo account")
    if scval.from_bytes(decoded["receipt"]) != receipt_digest:
        raise ValueError("Receipt digest does not match the archived approval")
    return {"status":"testnet_registry_entry_verified", "snapshot_ledger":latest,
            "ttl":ttl,"claim":"Registry stores an approval fingerprint; no payment or settlement verified."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", action="store_true", help="print identifiers from local evidence only")
    parser.add_argument("--contract", help="expected public C... contract")
    parser.add_argument("--publisher", help="expected public G... demo publisher")
    parser.add_argument("--wasm-sha256", help="expected local Wasm SHA-256")
    parser.add_argument("--min-ledgers-left", type=int, help="required margin for each of the three entries")
    args = parser.parse_args()
    try:
        ref, digest = demo_material()
        if args.payload:
            if any(x is not None for x in (args.contract,args.publisher,args.wasm_sha256,args.min_ledgers_left)):
                parser.error("--payload cannot be combined with registry lookup options")
            print(json.dumps({"reference_id":ref.hex(), "approval_digest":digest.hex(),
                              "network":"Stellar Testnet", "local_only":True}, indent=2))
            return 0
        if (not args.contract or not StrKey.is_valid_contract(args.contract)
                or not args.publisher or not StrKey.is_valid_ed25519_public_key(args.publisher)
                or not args.wasm_sha256 or not re.fullmatch(r"[a-fA-F0-9]{64}", args.wasm_sha256)
                or args.min_ledgers_left is None or args.min_ledgers_left < 1):
            parser.error("Provide valid public --contract, --publisher, --wasm-sha256 and --min-ledgers-left")
        code_hash = bytes.fromhex(args.wasm_sha256)
        if rpc("getNetwork").get("passphrase") != PASSPHRASE:
            raise ValueError("RPC did not identify itself as Stellar Testnet")
        keymap = keys_for(args.contract,code_hash,ref)
        snapshot = rpc("getLedgerEntries", {"keys":[key.to_xdr() for key in keymap.values()]})
        verified = verify_snapshot(snapshot,keymap,args.publisher,code_hash,digest,args.min_ledgers_left)
        print(json.dumps({"network":"Stellar Testnet", "contract":args.contract,
            "publisher":args.publisher, "wasm_sha256":code_hash.hex(),
            "approval_digest":digest.hex(), **verified}, indent=2))
        return 0
    except Exception as exc:
        print(f"UNVERIFIED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
