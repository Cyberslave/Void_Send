"""Registry backends. LocalChain = simulation inside SQLite (default). EthChain = real smart contract on a testnet.
Every network call has a timeout and writes happen in a background thread, so a request can never hang."""
import threading
from . import core

ABI = [
    {"type": "function", "name": "setWallet", "stateMutability": "nonpayable", "outputs": [],
     "inputs": [{"name": "key", "type": "bytes32"}, {"name": "wallet", "type": "string"}]},
    {"type": "function", "name": "resolve", "stateMutability": "view",
     "inputs": [{"name": "key", "type": "bytes32"}], "outputs": [{"name": "", "type": "string"}]},
]


def key_of(h, coin):  # on-chain key = keyed hash of (email hash, coin): reveals neither
    return core.mac(f"{h}:{coin}")


class LocalChain:
    name = "local"

    def publish(self, h, coin, addr):
        return "local"

    def lookup(self, h, coin):
        r = core.q("select address from wallets where email_hash=? and coin=?", (h, coin), one=True)
        return r["address"] if r else None


class EthChain:
    name = "ethereum"

    def __init__(self):
        from web3 import Web3
        self.w3 = Web3(Web3.HTTPProvider(core.env("VOIDSEND_RPC"), request_kwargs={"timeout": 15}))
        self.acct = self.w3.eth.account.from_key(core.env("VOIDSEND_PRIVATE_KEY"))
        self.c = self.w3.eth.contract(address=Web3.to_checksum_address(core.env("VOIDSEND_CONTRACT")), abi=ABI)
        self.lock = threading.Lock()

    def publish(self, h, coin, addr):
        core.q("update wallets set chain_status='pending', tx_hash=null where email_hash=? and coin=?", (h, coin))
        threading.Thread(target=self._send, args=(h, coin, addr), daemon=True).start()
        return "pending"

    def _send(self, h, coin, addr):
        try:
            with self.lock:  # one transaction at a time keeps nonces in order
                tx = self.c.functions.setWallet(bytes.fromhex(key_of(h, coin)), addr).build_transaction({
                    "from": self.acct.address, "chainId": self.w3.eth.chain_id, "gasPrice": self.w3.eth.gas_price,
                    "nonce": self.w3.eth.get_transaction_count(self.acct.address, "pending")})
                signed = self.acct.sign_transaction(tx)
                raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
                txh = self.w3.eth.send_raw_transaction(raw).hex()
            core.q("update wallets set tx_hash=? where email_hash=? and coin=?", (txh, h, coin))
            r = self.w3.eth.wait_for_transaction_receipt(txh, timeout=180)
            core.q("update wallets set chain_status=? where email_hash=? and coin=?", ("confirmed" if r.status == 1 else "failed", h, coin))
        except Exception as e:
            print("[chain error]", repr(e))
            core.q("update wallets set chain_status='failed' where email_hash=? and coin=?", (h, coin))

    def lookup(self, h, coin):
        try:
            return self.c.functions.resolve(bytes.fromhex(key_of(h, coin))).call() or None
        except Exception:
            return None


def make():
    if all(core.env(k) for k in ("VOIDSEND_RPC", "VOIDSEND_CONTRACT", "VOIDSEND_PRIVATE_KEY")):
        try:
            return EthChain()
        except Exception as e:
            print("[chain] could not start Ethereum mode, using local simulation:", repr(e))
    return LocalChain()


chain = make()
