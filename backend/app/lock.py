"""An optional PIN for the portal. Anyone who can open this computer's browser could otherwise read
your mail summaries and money, so with a PIN set every /api call needs the unlock cookie."""
import hashlib
import hmac
import secrets
import time

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .db import AppLock

COOKIE = "friday_unlock"
OPEN_PATHS = ("/api/auth",)
MAX_TRIES, WINDOW = 5, 60.0
_failures: list[float] = []


def _hash(pin: str, salt: str) -> str:
    return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


def _token(row: AppLock) -> str:
    return hmac.new(bytes.fromhex(row.hash), b"friday-unlock", hashlib.sha256).hexdigest()


def current(sessions) -> AppLock | None:
    with sessions() as session:
        return session.get(AppLock, 1)


def unlocked(row: AppLock | None, request: Request) -> bool:
    return row is None or hmac.compare_digest(request.cookies.get(COOKIE, ""), _token(row))


def guard(sessions):
    async def middleware(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api") and not path.startswith(OPEN_PATHS) and not unlocked(current(sessions), request):
            return JSONResponse({"detail": "locked"}, status_code=401)
        return await call_next(request)
    return middleware


class Pin(BaseModel):
    pin: str = Field(pattern=r"^\d{4,12}$", description="4 to 12 digits")


class NewPin(BaseModel):
    pin: str = Field("", pattern=r"^(\d{4,12})?$", description="4 to 12 digits; empty removes the PIN")
    current: str = ""


def router(sessions) -> APIRouter:
    api = APIRouter(prefix="/api/auth")

    def check(row: AppLock, pin: str) -> bool:
        now = time.monotonic()
        _failures[:] = [t for t in _failures if now - t < WINDOW]
        if len(_failures) >= MAX_TRIES:
            raise HTTPException(429, "Too many wrong PINs. Wait a minute.")
        if hmac.compare_digest(_hash(pin, row.salt), row.hash):
            return True
        _failures.append(now)
        return False

    @api.get("")
    def state(request: Request):
        row = current(sessions)
        return {"pin_set": row is not None, "unlocked": unlocked(row, request)}

    @api.post("/unlock")
    def unlock(body: Pin, response: Response):
        row = current(sessions)
        if row is None:
            return {"unlocked": True}
        if not check(row, body.pin):
            raise HTTPException(403, "Wrong PIN.")
        response.set_cookie(COOKIE, _token(row), httponly=True, samesite="strict")
        return {"unlocked": True}

    @api.post("/lock")
    def lock(response: Response):
        response.delete_cookie(COOKIE)
        return {"unlocked": False}

    @api.put("/pin")
    def set_pin(body: NewPin, request: Request, response: Response):
        with sessions() as session:
            row = session.get(AppLock, 1)
            if row and not check(row, body.current):
                raise HTTPException(403, "Wrong current PIN.")
            if not body.pin:
                if row:
                    session.delete(row)
                    session.commit()
                response.delete_cookie(COOKIE)
                return {"pin_set": False}
            salt = secrets.token_hex(16)
            new = AppLock(id=1, salt=salt, hash=_hash(body.pin, salt))
            if row:
                row.salt, row.hash = new.salt, new.hash
                new = row
            else:
                session.add(new)
            session.commit()
            response.set_cookie(COOKIE, _token(new), httponly=True, samesite="strict")
            return {"pin_set": True}

    return api
