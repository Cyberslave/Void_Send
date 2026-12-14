"""Deploy contracts/VoidSendRegistry.sol to your testnet.
Needs: pip install py-solc-x   and VOIDSEND_RPC + VOIDSEND_PRIVATE_KEY in .env (a throwaway TESTNET key only)."""
import solcx
from web3 import Web3
from app import core  # also loads .env

solcx.install_solc("0.8.20")
out = solcx.compile_source(open("contracts/VoidSendRegistry.sol").read(), output_values=["abi", "bin"], solc_version="0.8.20")
_, c = out.popitem()
w3 = Web3(Web3.HTTPProvider(core.env("VOIDSEND_RPC"), request_kwargs={"timeout": 30}))
acct = w3.eth.account.from_key(core.env("VOIDSEND_PRIVATE_KEY"))
tx = w3.eth.contract(abi=c["abi"], bytecode=c["bin"]).constructor().build_transaction({
    "from": acct.address, "nonce": w3.eth.get_transaction_count(acct.address),
    "chainId": w3.eth.chain_id, "gasPrice": w3.eth.gas_price})
signed = acct.sign_transaction(tx)
raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
receipt = w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(raw), timeout=300)
print("Contract deployed at:", receipt.contractAddress)
print("Put this in .env as VOIDSEND_CONTRACT=" + receipt.contractAddress)
