"""Wallet address validation (format + checksum) for the supported coins. Works offline, no network needed.
This catches typos; it cannot prove who owns an address. Add a coin by adding a validator and a COINS entry."""
import hashlib, re

BTC58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
XRP58 = "rpshnaf39wBUDNEGHJKLM4PQRST7VWXYZ2bcdeCg65jkm8oFqi1tuvAxyz"
B32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def b58decode(s, alpha=BTC58):
    n = 0
    for ch in s:
        i = alpha.find(ch)
        if i < 0:
            return None
        n = n * 58 + i
    return b"\x00" * (len(s) - len(s.lstrip(alpha[0]))) + n.to_bytes((n.bit_length() + 7) // 8, "big")


def b58check(s, alpha=BTC58):
    raw = b58decode(s, alpha)
    if not raw or len(raw) < 5:
        return None
    body, chk = raw[:-4], raw[-4:]
    return body if hashlib.sha256(hashlib.sha256(body).digest()).digest()[:4] == chk else None


def _bech_poly(values):
    gen, chk = (0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3), 1
    for v in values:
        b = chk >> 25
        chk = ((chk & 0x1ffffff) << 5) ^ v
        for i in range(5):
            if (b >> i) & 1:
                chk ^= gen[i]
    return chk


def bech32_ok(a, hrp):
    if a != a.lower() and a != a.upper():
        return False
    a = a.lower(); p = a.rfind("1")
    if p < 1 or a[:p] != hrp or len(a) > 90 or len(a) - p - 1 < 7 or any(c not in B32 for c in a[p + 1:]):
        return False
    d = [B32.index(c) for c in a[p + 1:]]
    const = 1 if d[0] == 0 else 0x2bc830a3  # bech32 for witness v0, bech32m for v1+ (taproot)
    return d[0] <= 16 and _bech_poly([ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp] + d) == const


def _cash_poly(values):
    c = 1
    for d in values:
        c0 = c >> 35
        c = ((c & 0x07ffffffff) << 5) ^ d
        for bit, g in ((1, 0x98f2bc8e61), (2, 0x79b76d99e2), (4, 0xf33e5fb3c4), (8, 0xae2eabe2a8), (16, 0x1e4f43e470)):
            if c0 & bit:
                c ^= g
    return c ^ 1


def cashaddr_ok(a):
    if a != a.lower() and a != a.upper():
        return False
    a = a.lower(); pre, body = a.split(":", 1) if ":" in a else ("bitcoincash", a)
    if pre != "bitcoincash" or len(body) < 20 or any(c not in B32 for c in body):
        return False
    return _cash_poly([ord(x) & 31 for x in pre] + [0] + [B32.index(c) for c in body]) == 0


def _legacy(a, versions, alpha=BTC58):
    b = b58check(a, alpha)
    return a if b and len(b) == 21 and b[0] in versions else None


def _btc(a): return a.lower() if bech32_ok(a, "bc") else _legacy(a, (0x00, 0x05))
def _ltc(a): return a.lower() if bech32_ok(a, "ltc") else _legacy(a, (0x30, 0x32, 0x05))
def _doge(a): return _legacy(a, (0x1e, 0x16))
def _trx(a): return _legacy(a, (0x41,))
def _xrp(a): return _legacy(a, (0x00,), XRP58)


def _bch(a):
    if cashaddr_ok(a):
        a = a.lower()
        return a if ":" in a else "bitcoincash:" + a
    return _legacy(a, (0x00, 0x05))


def _sol(a):
    b = b58decode(a) if 32 <= len(a) <= 44 else None
    return a if b is not None and len(b) == 32 else None


def _evm(a):
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", a):
        return None
    from eth_utils import is_checksum_address, to_checksum_address
    body = a[2:]
    if body != body.lower() and body != body.upper() and not is_checksum_address(a):
        return None  # mixed case means a checksum was intended and it does not match: likely a typo
    return to_checksum_address(a)


# code: (display name, network note, example, validator)
COINS = {
    "BTC": ("Bitcoin", "Bitcoin network", "bc1q... or 1... or 3...", _btc),
    "ETH": ("Ethereum", "Ethereum network", "0x... (42 characters)", _evm),
    "LTC": ("Litecoin", "Litecoin network", "ltc1... or L... or M...", _ltc),
    "BCH": ("Bitcoin Cash", "Bitcoin Cash network", "bitcoincash:q... or 1...", _bch),
    "DOGE": ("Dogecoin", "Dogecoin network", "D...", _doge),
    "XRP": ("XRP", "XRP Ledger (no destination tag support yet)", "r...", _xrp),
    "SOL": ("Solana", "Solana network", "32 to 44 letters and digits", _sol),
    "TRX": ("TRON", "TRON network", "T...", _trx),
    "BNB": ("BNB", "BNB Smart Chain", "0x... (42 characters)", _evm),
    "USDT-ERC20": ("Tether USDT", "on Ethereum (ERC-20)", "0x... (42 characters)", _evm),
    "USDT-TRC20": ("Tether USDT", "on TRON (TRC-20)", "T...", _trx),
    "USDC-ERC20": ("USD Coin USDC", "on Ethereum (ERC-20)", "0x... (42 characters)", _evm),
}


def validate(coin, address):
    """Returns the cleaned address, or None if it is not valid for that coin."""
    c = COINS.get(coin.upper())
    return c[3](address.strip()) if c else None


def catalog():
    return [{"code": k, "name": v[0], "network": v[1], "example": v[2]} for k, v in COINS.items()]
