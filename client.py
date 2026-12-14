"""VoidSend command-line client.
  python client.py register EMAIL COIN ADDRESS [COIN ADDRESS ...]   e.g. register me@x.com BTC bc1q... ETH 0x...
  python client.py resolve  EMAIL [COIN]                            look up wallets for an email
  python client.py send     EMAIL AMOUNT                            send testnet ETH (needs VOIDSEND_RPC and VOIDSEND_SEND_KEY)
  python client.py coins                                            list supported cryptocurrencies"""
import json, os, sys
from decimal import Decimal

import httpx

API = os.environ.get("VOIDSEND_API", "http://127.0.0.1:8000")


def call(method, path, **kw):
    try:
        r = httpx.request(method, API + path, timeout=30, **kw)
    except httpx.HTTPError as e:
        sys.exit(f"Cannot reach the server at {API}: {e!r}")
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail", r.text)
        except Exception:
            detail = r.text
        sys.exit(f"Error {r.status_code}: {detail}")
    return r.json()


def register(email, pairs):
    if not pairs or len(pairs) % 2:
        sys.exit("Give pairs of COIN ADDRESS after the email.")
    call("POST", "/request-code", json={"email": email})
    print("A code was sent. Check your email (or the server window if mail is not set up).")
    code = input("Enter the 6-digit code: ").strip()
    wallets = [{"coin": pairs[i], "address": pairs[i + 1]} for i in range(0, len(pairs), 2)]
    print(json.dumps(call("POST", "/register", json={"email": email, "code": code, "wallets": wallets}), indent=2))


def send(email, amount):
    r = call("GET", "/resolve", params={"email": email, "coin": "ETH", "verify": "true"})
    w = r["wallets"][0]
    to = w["address"]
    print(f"{email} -> {to}")
    if r["chain"] == "ethereum" and not w.get("on_chain_match"):
        sys.exit("Refusing to send: the server registry and the blockchain disagree.")
    rpc, key = os.environ.get("VOIDSEND_RPC"), os.environ.get("VOIDSEND_SEND_KEY")
    if not rpc or not key:
        sys.exit("Dry run only. Set VOIDSEND_RPC and VOIDSEND_SEND_KEY (a throwaway TESTNET key) to really send.")
    from web3 import Web3
    w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 30}))
    acct = w3.eth.account.from_key(key)
    if input(f"Send {amount} ETH from {acct.address} to {to}? [y/N] ").strip().lower() != "y":
        return
    tx = {"to": to, "value": Web3.to_wei(Decimal(amount), "ether"), "gas": 21000, "gasPrice": w3.eth.gas_price,
          "nonce": w3.eth.get_transaction_count(acct.address), "chainId": w3.eth.chain_id}
    signed = acct.sign_transaction(tx)
    raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
    print("Sent. Transaction hash:", w3.eth.send_raw_transaction(raw).hex())


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["register"] and len(a) >= 4:
        register(a[1], a[2:])
    elif a[:1] == ["resolve"] and len(a) in (2, 3):
        print(json.dumps(call("GET", "/resolve", params={"email": a[1], "coin": a[2] if len(a) == 3 else "", "verify": "true"}), indent=2))
    elif a[:1] == ["send"] and len(a) == 3:
        send(a[1], a[2])
    elif a[:1] == ["coins"]:
        for c in call("GET", "/coins"): print(f"{c['code']:<11} {c['name']} ({c['network']})")
    else:
        print(__doc__)
