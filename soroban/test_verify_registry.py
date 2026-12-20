import copy
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import sys
from unittest import TestCase
from unittest.mock import patch
from stellar_sdk import Address, StrKey, scval, xdr
from verify_registry import (
    INSTANCE, PASSPHRASE, PERSISTENT, PUBLISHER, demo_material, keys_for, main, sha, verify_snapshot
)

CONTRACT = StrKey.encode_contract(bytes([1])*32)
PUBLISHER_ID = StrKey.encode_ed25519_public_key(bytes([2])*32)
OTHER = StrKey.encode_ed25519_public_key(bytes([3])*32)
WASM = b"fixture only, not a deployed executable"
WASM_HASH = sha(WASM)
REF, DIGEST = demo_material()
KEYMAP = keys_for(CONTRACT, WASM_HASH, REF)


def snapshot():
    executable = xdr.ContractExecutable(
        xdr.ContractExecutableType.CONTRACT_EXECUTABLE_WASM, xdr.Hash(WASM_HASH))
    instance = xdr.SCVal(xdr.SCValType.SCV_CONTRACT_INSTANCE, instance=xdr.SCContractInstance(
        executable, xdr.SCMap([xdr.SCMapEntry(PUBLISHER, Address(PUBLISHER_ID).to_xdr_sc_val())])))
    entries = []
    for name,key in KEYMAP.items():
        if name == "wasm":
            body = xdr.LedgerEntryData(key.type,
                contract_code=xdr.ContractCodeEntry(xdr.ContractCodeEntryExt(0),xdr.Hash(WASM_HASH),WASM))
        else:
            cdata = key.contract_data
            value = instance if name == "instance" else scval.to_bytes(DIGEST)
            body = xdr.LedgerEntryData(key.type, contract_data=xdr.ContractDataEntry(
                xdr.ExtensionPoint(0), cdata.contract, cdata.key, PERSISTENT, value))
        entries.append({"key":key.to_xdr(), "xdr":body.to_xdr(), "liveUntilLedgerSeq":1200})
    return {"latestLedger":1000, "entries":entries}


class Verify(TestCase):
    def run_verify(self,r,min_left=200,publisher=PUBLISHER_ID,digest=DIGEST):
        return verify_snapshot(r,KEYMAP,publisher,WASM_HASH,digest,min_left)

    def test_exact_snapshot(self):
        outcome=self.run_verify(snapshot())
        self.assertEqual(outcome["status"],"testnet_registry_entry_verified")
        self.assertEqual(set(outcome["ttl"]),{"instance","wasm","receipt"})
        self.assertIn("no payment",outcome["claim"])

    def test_each_of_three_ttls_independent(self):
        for i in range(3):
            with self.subTest(entry=i):
                r=snapshot()
                r["entries"][i]["liveUntilLedgerSeq"]=1199
                with self.assertRaisesRegex(ValueError,"lifetime"):
                    self.run_verify(r)
        r=snapshot()
        del r["entries"][0]["liveUntilLedgerSeq"]
        with self.assertRaisesRegex(ValueError,"lifetime"):
            self.run_verify(r)

    def test_missing_and_duplicate(self):
        r=snapshot()
        self.assertEqual(r["entries"][0]["key"],KEYMAP["instance"].to_xdr())
        r["entries"].pop()
        with self.assertRaisesRegex(ValueError,"unavailable"):
            self.run_verify(r)
        r=snapshot()
        r["entries"][2]=copy.deepcopy(r["entries"][1])
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.run_verify(r)

    def test_mismatched_hash_and_publisher(self):
        with self.assertRaisesRegex(ValueError,"publisher"):
            self.run_verify(snapshot(),publisher=OTHER)
        with self.assertRaisesRegex(ValueError,"Receipt digest"):
            self.run_verify(snapshot(),digest=bytes(32))
        r=snapshot()
        code=xdr.LedgerEntryData.from_xdr(r["entries"][1]["xdr"])
        code.contract_code.code += b"x"
        r["entries"][1]["xdr"]=code.to_xdr()
        with self.assertRaisesRegex(ValueError,"Wasm payload"):
            self.run_verify(r)

    def test_wrong_decoded_key(self):
        r=snapshot()
        body=xdr.LedgerEntryData.from_xdr(r["entries"][2]["xdr"])
        body.contract_data.key=INSTANCE
        r["entries"][2]["xdr"]=body.to_xdr()
        with self.assertRaisesRegex(ValueError,"decoded key"):
            self.run_verify(r)


    def test_cli_success_and_wrong_network_stop(self):
        args = ["verify_registry.py", "--contract", CONTRACT, "--publisher", PUBLISHER_ID,
                "--wasm-sha256", WASM_HASH.hex(), "--min-ledgers-left", "200"]
        with patch.object(sys, "argv", args), redirect_stdout(StringIO()) as output, patch(
            "verify_registry.rpc", side_effect=[{"passphrase":PASSPHRASE},snapshot()]
        ) as transport:
            self.assertEqual(main(),0)
            self.assertIn("testnet_registry_entry_verified",output.getvalue())
            self.assertEqual([x.args[0] for x in transport.call_args_list],
                             ["getNetwork","getLedgerEntries"])
        with patch.object(sys, "argv", args), redirect_stderr(StringIO()) as error, patch(
            "verify_registry.rpc",return_value={"passphrase":"not Testnet"}
        ) as transport:
            self.assertEqual(main(),1)
            transport.assert_called_once_with("getNetwork")
            self.assertIn("UNVERIFIED",error.getvalue())
