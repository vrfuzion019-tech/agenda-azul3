"""Confirmação de identidade pelo OpenID Connect oficial do Telegram."""

import base64
import hashlib
import hmac
import os
import re
import secrets
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from fastapi import HTTPException
from fastapi.responses import RedirectResponse

from .domain import digest

ISSUER = "https://oauth.telegram.org"
CALLBACK = "/api/telegram/callback"
FLOW = "__Host-aa-flow"
PROOF = "__Host-aa-visit"
MAX_AGE = 900


def settings():
    client_id = os.getenv("TELEGRAM_CLIENT_ID", "").strip()
    secret = os.getenv("TELEGRAM_CLIENT_SECRET", "").strip()
    origin = os.getenv("PUBLIC_ORIGIN", "").strip().rstrip("/")
    url = urlsplit(origin)
    if (
        not client_id.isdigit()
        or not secret
        or url.scheme != "https"
        or not url.hostname
        or url.username
        or url.password
        or url.path
        or url.query
        or url.fragment
    ):
        return None
    return client_id, secret, origin + CALLBACK


def challenge(verifier):
    return (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )


async def pending(c, link):
    row = await c.fetchrow(
        """select id from bookings where form_hash=$1 and state='form'
        and paid is not null and scheduled>now()""",
        link,
    )
    if not row:
        raise HTTPException(404, "Link inválido, expirado ou já utilizado.")
    return row["id"]


async def start(c, link, response):
    config = settings()
    if not config:
        raise HTTPException(
            503, "O login oficial ainda não foi configurado pela equipe."
        )
    bot, _, redirect = config
    bid = await pending(c, link)
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(32)
    async with c.transaction():
        await c.execute("DELETE FROM visit_login WHERE expires <= now()")
        await c.execute(
            """INSERT INTO visit_login VALUES ($1,'pending',$2,$3,now()+interval '5 minutes')""",
            digest(state + "." + verifier),
            bid,
            link,
        )
    response.set_cookie(
        FLOW,
        verifier,
        max_age=300,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {
        "url": ISSUER
        + "/auth?"
        + urlencode(
            dict(
                client_id=bot,
                redirect_uri=redirect,
                response_type="code",
                scope="openid phone",
                state=state,
                code_challenge=challenge(verifier),
                code_challenge_method="S256",
            )
        )
    }


def verify_identity(token, keys, client_id):
    header = jwt.get_unverified_header(token)
    if header.get("alg") != "RS256" or not header.get("kid"):
        raise ValueError("Assinatura não permitida.")
    key = next(
        (
            k
            for k in keys["keys"]
            if k.get("kid") == header["kid"]
            and k.get("kty") == "RSA"
            and k.get("alg", "RS256") == "RS256"
            and k.get("use", "sig") == "sig"
        ),
        None,
    )
    if key is None:
        raise ValueError("Chave indisponível.")
    claims = jwt.decode(
        token,
        jwt.PyJWK.from_dict(key).key,
        algorithms=["RS256"],
        audience=client_id,
        issuer=ISSUER,
        options={
            "require": ["iss", "aud", "sub", "iat", "exp", "phone_number"],
            "strict_aud": True,
        },
    )
    phone = str(claims["phone_number"]).removeprefix("+")
    if (
        not re.fullmatch(r"[1-9][0-9]{7,14}", phone)
        or claims.get("phone_number_verified") is not True
    ):
        raise ValueError("O telefone não foi confirmado.")
    return "+" + phone


async def registered_phone(config, code, verifier):
    bot, secret, redirect = config
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as http:
        response = await http.post(
            ISSUER + "/token",
            auth=(bot, secret),
            data={
                "grant_type": "authorization_code",
                "client_id": bot,
                "redirect_uri": redirect,
                "code": code,
                "code_verifier": verifier,
            },
        )
        token = response.raise_for_status().json()["id_token"]
        keys = await http.get(ISSUER + "/.well-known/jwks.json")
        return verify_identity(token, keys.raise_for_status().json(), bot)


def finish(result, proof=None):
    response = RedirectResponse("/#cadastro/" + result, status_code=303)
    response.delete_cookie(FLOW, path="/", secure=True, httponly=True, samesite="lax")
    if proof:
        response.set_cookie(
            PROOF,
            proof,
            max_age=MAX_AGE,
            secure=True,
            httponly=True,
            samesite="strict",
            path="/",
        )
    return response


async def complete(pool, request):
    config = settings()
    state = request.query_params.get("state", "")
    code = request.query_params.get("code", "")
    verifier = request.cookies.get(FLOW, "")
    if not config or not state or not verifier or len(state) > 100:
        return finish("invalido")
    row = await pool.fetchrow(
        """delete from visit_login where stage='pending' and proof_hash=$1
        and expires>now() returning link_hash,booking""",
        digest(state + "." + verifier),
    )
    if not row or not code or len(code) > 4096 or request.query_params.get("error"):
        return finish("invalido")
    try:
        phone = await registered_phone(config, code, verifier)
    except (
        httpx.HTTPError,
        jwt.PyJWTError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ):
        return finish("invalido")
    proof = secrets.token_urlsafe(32)
    async with pool.acquire() as c, c.transaction():
        expected = await c.fetchval(
            """select c.phone from bookings b join customers c on b.customer=c.id
            where b.id=$1 and b.form_hash=$2 and b.state='form' and b.paid is not null and
            b.scheduled>now() for update of b""",
            row["booking"],
            row["link_hash"],
        )
        if not expected or not hmac.compare_digest(expected, phone):
            return finish("telefone")
        await c.execute(
            """insert into visit_login values($1,'confirmed',$2,$3, now()+interval '15 minutes')""",
            digest(proof),
            row["booking"],
            row["link_hash"],
        )
        await c.execute(
            "update bookings set identity_at=now() where id=$1", row["booking"]
        )
        await c.execute(
            "insert into events(booking,action) values($1,'verified')", row["booking"]
        )
    return finish("identificado", proof)


async def verified(c, req, link):
    proof = req.cookies.get(PROOF)
    if not proof:
        return False
    return bool(
        await c.fetchval(
            """select 1 from visit_login where stage='confirmed'
        and proof_hash=$1 and link_hash=$2 and expires>now()""",
            digest(proof),
            link,
        )
    )
