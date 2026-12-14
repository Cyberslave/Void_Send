# VoidSend (a creation of Nux of the Void)

Send crypto to an email address instead of a long wallet address.

## Run (Windows)
    pip install -r requirements.txt
    python -m uvicorn app.main:app
Open http://127.0.0.1:8000 : that is the homepage. Docs for developers: http://127.0.0.1:8000/docs
Until email is set up in `.env`, the verification code is printed in the server window.

## The homepage
1. Enter your email and press "Send me a code".
2. Enter the code, pick a cryptocurrency, paste your wallet address, add more coins if you like, tick the box, and save.
3. Anyone can use "Look up an email" to find where to pay you.
Supported: Bitcoin, Ethereum, Litecoin, Bitcoin Cash, Dogecoin, XRP, Solana, TRON, BNB, USDT (ERC-20 and TRC-20), USDC (ERC-20).
Add a coin in `app/coins.py` (a validator plus one line in COINS).

## What is and is not checked
- The email is proven by the code (10 min, 5 tries, one request per minute per email).
- Each address is checked for the right format and checksum for its coin, which catches typos and wrong-coin addresses.
- Ownership of the wallet itself is NOT proven. Only the email owner can set the addresses, so funds go where they chose.
- Only an HMAC hash of the email (using your server secret) is stored, never the email itself.

## Command line (optional)
    python client.py register you@example.com BTC bc1q... ETH 0x...
    python client.py resolve you@example.com
    python client.py send you@example.com 0.01     (testnet ETH; set VOIDSEND_RPC and VOIDSEND_SEND_KEY)

## Modes
- Local (default): the registry lives in SQLite. Works offline, instant.
- Ethereum testnet mirror: `pip install py-solc-x`, fill RPC and PRIVATE_KEY in `.env` (throwaway testnet key, faucet ETH),
  run `python deploy_contract.py`, put the printed address in `.env` as VOIDSEND_CONTRACT, restart. Each (email, coin) is
  written to the contract in the background (pending -> confirmed).

## Important
- Back up `.secret` (or VOIDSEND_SECRET). Lose it and every email hash changes.
- Anyone can look up an email's wallet by design; lookups are rate limited.
- `send` refuses if the email has no ETH wallet registered. Holding funds for unregistered emails (escrow) is a later feature.
- This is a prototype: add HTTPS, a real database and proper key storage before real money.

## Look and feel
`app/static/theme.css` holds the black theme (black body, neon green and purple accents taken from the logo). Link it from any new page with
`<link rel="stylesheet" href="/static/theme.css">` and use `<img class="logo" src="/static/logo.jpg">` for the logo.
The /docs page is FastAPI's built-in developer page and keeps its own default look.
