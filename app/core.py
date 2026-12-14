"""VoidSend core: settings, database, hashing, rate limits and email. A creation of Nux of the Void."""
import hashlib, hmac, os, re, secrets, smtplib, sqlite3, time
from email.message import EmailMessage

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_envfile = os.path.join(BASE, ".env")
if os.path.exists(_envfile):  # tiny .env loader, no extra package needed
    for _ln in open(_envfile, encoding="utf-8"):
        _ln = _ln.strip()
        if _ln and not _ln.startswith("#") and "=" in _ln:
            _k, _v = _ln.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())


def env(k, d=""):
    return os.environ.get(k, d)


DB_PATH = env("VOIDSEND_DB", os.path.join(BASE, "voidsend_v2.db"))
CODE_TTL, CODE_COOLDOWN, MAX_ATTEMPTS = 600, 60, 5


def _secret() -> bytes:
    s = env("VOIDSEND_SECRET")
    if s:
        return s.encode()
    p = os.path.join(BASE, ".secret")  # generated once; BACK THIS UP, every email hash depends on it
    if not os.path.exists(p):
        with open(p, "w") as f:
            f.write(secrets.token_hex(32))
    return open(p).read().strip().encode()


SECRET = _secret()
_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def norm_email(e: str):
    e = (e or "").strip().lower()
    return e if len(e) <= 254 and _EMAIL.match(e) else None


def mac(s: str) -> str:
    return hmac.new(SECRET, s.encode(), hashlib.sha256).hexdigest()


def email_hash(email: str) -> str:
    """64 hex chars = bytes32. Only this hash is stored or put on-chain, never the email."""
    return mac("email:" + email)


def q(sql, args=(), one=False):
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        cur = c.execute(sql, args)
        rows = cur.fetchone() if one else cur.fetchall()
        c.commit()
        return rows
    finally:
        c.close()


def init():
    c = sqlite3.connect(DB_PATH)
    c.executescript("""
    create table if not exists codes(email_hash text primary key, code_hash text, expires real, attempts int, sent real);
    create table if not exists wallets(email_hash text, coin text, address text, updated real, tx_hash text, chain_status text, primary key(email_hash, coin));
    """)
    c.commit(); c.close()


_hits = {}


def limit(ip: str, key: str, n: int, per: int) -> bool:
    now = time.time(); k = (ip, key)
    hits = [t for t in _hits.get(k, []) if now - t < per]
    if len(hits) >= n:
        _hits[k] = hits
        return False
    hits.append(now); _hits[k] = hits
    return True


def mail_mode() -> str:
    return "smtp" if env("SMTP_HOST") else "console"


def send_code(email: str, code: str):
    body = f"Your VoidSend code is {code}. It expires in 10 minutes."
    if not env("SMTP_HOST"):
        print(f"\n--- EMAIL to {email} ---\n{body}\n")
        return
    try:
        m = EmailMessage()
        m["From"] = env("SMTP_FROM") or env("SMTP_USER"); m["To"] = email; m["Subject"] = "Your VoidSend code"
        m.set_content(body)
        port = int(env("SMTP_PORT", "587"))
        s = smtplib.SMTP_SSL(env("SMTP_HOST"), port, timeout=15) if port == 465 else smtplib.SMTP(env("SMTP_HOST"), port, timeout=15)
        with s:
            if port != 465:
                s.starttls()
            if env("SMTP_USER"):
                s.login(env("SMTP_USER"), env("SMTP_PASS"))
            s.send_message(m)
    except Exception as e:  # never block or crash a request because mail failed
        print(f"[mail error] could not email {email}: {e!r}\nDev fallback, code is: {code}")
