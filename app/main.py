"""VoidSend API: send crypto to an email address instead of a long wallet address. A creation of Nux of the Void.
Flow: /request-code (email a code) -> /register (code + wallets) -> anyone can /resolve."""
import hmac, os, secrets, time

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import coins, core
from .chain import chain

core.init()
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
app = FastAPI(title="VoidSend", version="2.0.0", description="Send crypto to an email address. A creation of Nux of the Void.")

app.mount("/static", StaticFiles(directory=STATIC), name="static")  # logo, theme.css, favicon


class EmailIn(BaseModel):
    email: str


class WalletIn(BaseModel):
    coin: str
    address: str


class RegisterIn(BaseModel):
    email: str
    code: str
    wallets: list[WalletIn]


def ip(req: Request) -> str:
    return req.client.host if req.client else "?"


def fail(code: int, msg: str):
    raise HTTPException(code, msg)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(os.path.join(STATIC, "index.html"))


@app.get("/coins")
def list_coins():
    return coins.catalog()


@app.get("/health")
def health():
    return {"status": "ok", "chain": chain.name, "mail": core.mail_mode()}


@app.post("/request-code")
def request_code(body: EmailIn, bg: BackgroundTasks, req: Request):
    email = core.norm_email(body.email)
    if not email:
        fail(400, "Please enter a valid email address")
    if not core.limit(ip(req), "code", 5, 600):
        fail(429, "Too many requests, please try again later")
    h = core.email_hash(email)
    row = core.q("select sent from codes where email_hash=?", (h,), one=True)
    if row and time.time() - row["sent"] < core.CODE_COOLDOWN:
        fail(429, "Please wait a minute before asking for another code")
    code, now = f"{secrets.randbelow(10 ** 6):06d}", time.time()
    core.q("insert or replace into codes values(?,?,?,?,?)", (h, core.mac(code + h), now + core.CODE_TTL, 0, now))
    bg.add_task(core.send_code, email, code)  # sent after the response, so mail problems can never hang this call
    return {"sent": True, "expires_in": core.CODE_TTL, "mail": core.mail_mode()}


def check_code(h: str, code: str):
    c = core.q("select * from codes where email_hash=?", (h,), one=True)
    if not c or c["expires"] < time.time():
        fail(400, "That code has expired or was never requested. Please request a new one.")
    if c["attempts"] >= core.MAX_ATTEMPTS:
        fail(429, "Too many wrong codes. Please request a new one.")
    if not hmac.compare_digest(c["code_hash"], core.mac(code.strip() + h)):
        core.q("update codes set attempts=attempts+1 where email_hash=?", (h,))
        fail(400, "Wrong code")


@app.post("/register")
def register(body: RegisterIn, req: Request):
    email = core.norm_email(body.email)
    if not email:
        fail(400, "Please enter a valid email address")
    if not core.limit(ip(req), "reg", 10, 600):
        fail(429, "Too many attempts, please try again later")
    if not 1 <= len(body.wallets) <= 12:
        fail(400, "Add between 1 and 12 wallets")
    clean = {}
    for w in body.wallets:  # check every address first, so a typo never uses up a code attempt
        coin = w.coin.strip().upper()
        if coin not in coins.COINS:
            fail(400, f"Unsupported cryptocurrency: {w.coin}")
        addr = coins.validate(coin, w.address)
        if not addr:
            fail(400, f"{coins.COINS[coin][0]} ({coin}): that is not a valid address. Please check it for typos.")
        clean[coin] = addr
    h = core.email_hash(email)
    check_code(h, body.code)
    now, out = time.time(), []
    for coin, addr in clean.items():
        core.q("insert or replace into wallets values(?,?,?,?,?,?)", (h, coin, addr, now, None, "local"))
        out.append({"coin": coin, "name": coins.COINS[coin][0], "address": addr, "chain_status": chain.publish(h, coin, addr)})
    core.q("delete from codes where email_hash=?", (h,))
    return {"registered": True, "email": email, "wallets": out}


@app.get("/resolve")
def resolve(email: str, req: Request, coin: str = "", verify: bool = False):
    e = core.norm_email(email)
    if not e:
        fail(400, "Please enter a valid email address")
    if not core.limit(ip(req), "res", 60, 60):
        fail(429, "Too many lookups, slow down")
    h, c = core.email_hash(e), coin.strip().upper()
    rows = [r for r in core.q("select * from wallets where email_hash=? order by coin", (h,)) if not c or r["coin"] == c]
    if not rows:
        fail(404, "No wallet is registered for this email" + (f" and coin {c}" if c else ""))
    wallets = []
    for r in rows:
        w = {"coin": r["coin"], "name": coins.COINS.get(r["coin"], (r["coin"],))[0], "address": r["address"],
             "chain_status": r["chain_status"], "tx_hash": r["tx_hash"]}
        if verify:
            w["on_chain_address"] = chain.lookup(h, r["coin"])
            w["on_chain_match"] = w["on_chain_address"] == r["address"]
        wallets.append(w)
    return {"email": e, "chain": chain.name, "wallets": wallets}
