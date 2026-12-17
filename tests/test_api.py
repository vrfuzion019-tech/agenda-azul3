import asyncio
import hashlib
import os
import secrets
from datetime import timedelta

import httpx
import pytest

from server import api
from server.domain import now


@pytest.fixture
async def service(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Defina TEST_DATABASE_URL para PostgreSQL de teste.")
    assert url.endswith("_test")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("LOCAL_HTTP", "1")
    monkeypatch.setattr(api, "DEMO", False)
    monkeypatch.setenv("PUBLIC_ORIGIN", "https://local")
    monkeypatch.setenv("TELEGRAM_CLIENT_ID", "9911")
    monkeypatch.setenv("TELEGRAM_CLIENT_SECRET", "synthetic-secret")
    salt = secrets.token_bytes(16)
    password = secrets.token_urlsafe(24)
    hashed = hashlib.scrypt(
        password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2
    ).hex()
    monkeypatch.setattr(api, "HASH", salt.hex() + "." + hashed)
    async with (
        api.lifespan(api.app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app),
            base_url="https://local",
            headers={"X-Azul": "1"},
        ) as client,
    ):
        assert (await client.get("/api/customers")).status_code == 401
        assert (
            await client.post("/api/login", json={"password": password})
        ).status_code == 200
        yield client


async def test_scheduling_and_settlement(service, monkeypatch):
    client = service
    phone = "+5511" + str(secrets.randbelow(10**9)).zfill(9)
    stamp = now() + timedelta(days=1)
    data = {"new": {"name": "Fictício", "phone": phone}, "scheduled": stamp.isoformat()}
    r = await client.post("/api/bookings", json=data)
    assert r.status_code == 200, r.text
    assert r.json()["key"] is None and r.json()["price"] == 6000
    bid = r.json()["id"]
    route = "/api/bookings/" + bid

    async def act(action, **kw):
        return await client.post(route, json=dict(action=action, **kw))

    assert (await act("link")).status_code == 409
    keys = await asyncio.gather(act("pay"), act("pay"))
    assert sorted(k.status_code for k in keys) == [200, 409]
    first = next(k.json()["key"] for k in keys if k.status_code == 200)
    rotated = (await act("link")).json()["key"]
    assert (await client.post("/api/form/info", json={"key": first})).status_code == 404
    form = {
        "key": rotated,
        "visitor_name": "Teste",
        "unit_name": "Ala 1",
        "whatsapp": phone,
        "delivery": "local",
        "group_name": "Grupo de teste",
        "mode": "ok",
        "guide": 789,
        "trigger_text": "OK",
        "body": "Olá",
        "consent": False,
    }
    assert (await client.post("/api/form", json=form)).status_code == 422
    form["consent"] = True
    assert (await client.post("/api/form", json=form)).status_code == 403
    await identity_login(client, monkeypatch, rotated, phone)
    r = await client.post("/api/form", json=form)
    pair = r.json()["pair"]
    assert (await client.post("/api/form", json=form)).status_code == 404
    assert (
        await client.post("/api/agent/prepare", json={"key": pair})
    ).status_code == 404
    pool = api.app.state.db
    await pool.execute(
        "update bookings set scheduled=now()+interval '3 seconds' where id=$1", bid
    )
    agent = secrets.token_urlsafe(32)
    bind = dict(key=pair, agent=agent, phone="+5500000000")
    assert (await client.post("/api/agent/bind", json=bind)).status_code == 403
    bind["phone"] = phone
    r = await client.post("/api/agent/bind", json=bind)
    assert r.status_code == 200, r.text
    assert (await client.post("/api/agent/bind", json=bind)).status_code == 403
    r = await client.post(
        "/api/agent/pulse", json={"keys": [secrets.token_urlsafe(32), agent]}
    )
    assert r.json() == {"live": [1]}
    row = await client.get(route)
    assert row.json()["online"] is True
    assert all(
        v not in row.text
        for v in (agent, first, pair, rotated, "agent_hash", "form_hash")
    )

    async def claim():
        return await client.post("/api/agent/claim", json={"key": agent})

    assert (await claim()).status_code == 409
    await pool.execute(
        "update bookings set scheduled=now()-interval '2 seconds' where id=$1", bid
    )
    claims = await asyncio.gather(*(claim() for i in range(24)))
    assert [r.status_code for r in claims].count(200) == 1
    assert (await act("cancel")).status_code == 409
    assert (
        await client.post("/api/agent/result", json={"key": agent, "outcome": "sent"})
    ).status_code == 200
    assert (await claim()).status_code == 409
    assert (await act("position", position=35)).status_code == 200
    assert (await client.get(route)).json()["refund"] == 3000
    assert (await act("refund")).status_code == 200
    assert (await act("position", position=39)).status_code == 409
    assert (await act("refund")).status_code == 409
    assert (await client.post("/api/logout", json={})).status_code == 200
    assert (await client.get(route)).status_code == 401


async def test_cancel_stops_claim(service):
    data = {
        "new": {
            "name": "Cancelamento",
            "phone": "+5548" + str(secrets.randbelow(10**9)).zfill(9),
        },
        "paid": True,
        "scheduled": (now() + timedelta(hours=4)).isoformat(),
    }
    obj = (await service.post("/api/bookings", json=data)).json()
    route = "/api/bookings/" + obj["id"]
    assert (await service.post(route, json={"action": "cancel"})).status_code == 200
    assert (
        await service.post("/api/form/info", json={"key": obj["key"]})
    ).status_code == 404
    assert (
        await service.post(route, json={"action": "full_refund"})
    ).status_code == 200
    detail = (await service.get(route)).json()
    assert detail["refund"] == detail["price"]


async def identity_login(client, monkeypatch, link, phone, expected="identificado"):
    from urllib.parse import parse_qs, urlparse

    from server import identity

    async def provider(config, code, verifier):
        assert code == "test"
        assert identity.challenge(verifier) == params["code_challenge"][0]
        return phone

    monkeypatch.setattr(identity, "registered_phone", provider)
    response = await client.post("/api/form/login", json={"key": link})
    assert response.status_code == 200
    url = urlparse(response.json()["url"])
    assert url.netloc == "oauth.telegram.org"
    params = parse_qs(url.query)
    assert params["scope"] == ["openid phone"]
    assert link not in url.query
    assert params["redirect_uri"] == ["https://local/api/telegram/callback"]
    assert (
        "HttpOnly" in response.headers["set-cookie"]
        and "Secure" in response.headers["set-cookie"]
    )
    path = identity.CALLBACK + "?state=" + params["state"][0] + "&code=test"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app), base_url="https://local"
    ) as stranger:
        assert (await stranger.get(path)).headers["location"].endswith("invalido")
    old_cookie = client.cookies.get(identity.FLOW)
    cb = await client.get(path)
    assert cb.status_code == 303 and cb.headers["location"] == "/#cadastro/" + expected
    again = await client.get(path, headers={"cookie": identity.FLOW + "=" + old_cookie})
    assert again.headers["location"].endswith("invalido")


async def test_link_bound_to_one_phone_only(service, monkeypatch):
    phone = "+5531" + str(secrets.randbelow(10**9)).zfill(9)
    next_day = now() + timedelta(days=1)
    result = (
        await service.post(
            "/api/bookings",
            json={
                "new": {"name": "Pessoa teste", "phone": phone},
                "scheduled": next_day.isoformat(),
                "paid": True,
            },
        )
    ).json()
    key = result["key"]
    path = "/api/bookings/" + result["id"]
    await service.post("/api/logout", json={})
    info = await service.post("/api/form/info", json={"key": key})
    assert info.json() == dict(identified=False, configured=True, demo=False)
    await identity_login(service, monkeypatch, key, "+5500000000000", "telefone")
    assert not (await service.post("/api/form/info", json={"key": key})).json()[
        "identified"
    ]
    await identity_login(service, monkeypatch, key, phone)
    assert (await service.post("/api/form/info", json={"key": key})).json()[
        "identified"
    ]
    assert (await service.get(path)).status_code == 401
    assert (await service.get("/api/customers")).status_code == 401
    assert (
        await service.post(
            "/api/form/login", json={"key": key, "password": "not-accepted"}
        )
    ).status_code == 422
    data = dict(
        key=key,
        visitor_name="Pessoa teste",
        unit_name="Unidade A",
        whatsapp=phone,
        group_name="Teste",
        mode="ok",
        delivery="manual",
        body="Pedido",
        consent=True,
    )
    assert (
        await service.post("/api/form", json={**data, "otp": "not-accepted"})
    ).status_code == 422
    posted = await service.post("/api/form", json=data)
    assert posted.status_code == 200 and posted.json()["pair"] is None
    assert (await service.post("/api/form", json=data)).status_code == 404
    pool = api.app.state.db
    row = await pool.fetchrow("select * from bookings where id=$1", result["id"])
    assert (
        row["identity_at"]
        and row["consent"]
        and row["pair_hash"] is None
        and row["agent_hash"] is None
    )
    assert not await pool.fetchval(
        "select 1 from visit_login where booking=$1", result["id"]
    )


async def test_revoke_after_login(service, monkeypatch):
    phone = "+5521" + str(secrets.randbelow(10**9)).zfill(9)
    result = (
        await service.post(
            "/api/bookings",
            json={
                "new": {"name": "Cliente teste", "phone": phone},
                "scheduled": (now() + timedelta(days=1)).isoformat(),
                "paid": True,
            },
        )
    ).json()
    key = result["key"]
    await identity_login(service, monkeypatch, key, phone)
    new = (
        await service.post("/api/bookings/" + result["id"], json={"action": "link"})
    ).json()
    assert (await service.post("/api/form/info", json={"key": key})).status_code == 404
    assert not (await service.post("/api/form/info", json={"key": new["key"]})).json()[
        "identified"
    ]
    monkeypatch.delenv("TELEGRAM_CLIENT_SECRET")
    assert (
        await service.post("/api/form/login", json={"key": new["key"]})
    ).status_code == 503


async def test_personal_sessions_programming(service, monkeypatch):
    from server import telelogin
    from cryptography.fernet import Fernet
    from uuid import UUID
    monkeypatch.setenv("SESSION_KEY", Fernet.generate_key().decode())
    uid = secrets.randbelow(10**12)
    phone = "+5511" + str(secrets.randbelow(10**9)).zfill(9)
    token = "fake-login-token-000000000"
    flow = {}

    async def fake_start(scope, input_phone):
        assert input_phone == phone
        assert scope.startswith("personal:")
        flow["scope"] = scope
        return {"stage":"code","token":token}

    async def fake_code(t, code, scope):
        assert (t,code,scope) == (token,"12345",flow["scope"])
        return {"stage":"password","token":token}

    async def fake_password(t,password,scope):
        assert (t,password,scope) == (token," secret ",flow["scope"])
        return {"stage":"done", "user_id":uid, "session_phone":phone,
                "first_name":"Teste Pessoal", "session_enc":telelogin.encrypt_session("fake-session")}

    async def fake_groups(session):
        assert telelogin.decrypt_session(session) == "fake-session"
        return [{"id":"-1001234567890","name":"Grupo teste","access_hash":"9223372036854770000"}]

    monkeypatch.setattr(telelogin,"start_login",fake_start)
    monkeypatch.setattr(telelogin,"submit_code",fake_code)
    monkeypatch.setattr(telelogin,"submit_password",fake_password)
    monkeypatch.setattr(telelogin,"list_groups",fake_groups)

    client = service
    route = "/api/telegram-sessions"
    assert (await client.post(route+"/login/start",json={"phone":phone})).json()["stage"] == "code"
    assert (await client.post(route+"/login/code",json={"token":token,"code":"12345"})).json()["stage"] == "password"
    result = await client.post(route+"/login/password",json={"token":token,"password":" secret "})
    assert result.status_code == 200, result.text
    assert "session_enc" not in result.text and "fake-session" not in result.text
    account = result.json()["account"]
    aid = account["id"]
    ar = route+"/"+aid
    assert any(a["id"]==aid for a in (await client.get(route)).json())
    r = await client.post(ar+"/groups/refresh",json={})
    assert r.status_code==200,r.text
    assert r.json()["groups"] == [{"id":"-1001234567890","name":"Grupo teste"}]
    assert "access_hash" not in r.text
    future = now()+timedelta(hours=1)
    job = {"chat_id":"-1001234567890","scheduled":future.isoformat(),"body":"Teste de mensagem","mode":"clock"}
    assert (await client.post(ar+"/messages",json={**job,"chat_id":"-10099"})).status_code==422
    assert (await client.post(ar+"/messages",json={**job,"mode":"ok"})).status_code==422
    r=await client.post(ar+"/messages",json=job)
    assert r.status_code==200,r.text
    mid=r.json()["id"]
    assert (await client.post(ar+"/messages",json=job)).status_code==409
    row=await api.app.state.db.fetchrow("SELECT * FROM personal_messages WHERE id=$1",UUID(mid))
    assert row["access_hash"] == 9223372036854770000
    assert row["body"] == job["body"]
    assert any(m["id"]==mid for m in (await client.get("/api/personal-messages")).json())
    assert (await client.post("/api/personal-messages/"+mid+"/cancel",json={})).status_code==200
    row=await api.app.state.db.fetchrow("SELECT state FROM personal_messages WHERE id=$1",UUID(mid))
    assert row["state"]=="cancelled"
    assert (await client.post(ar+"/remove",json={})).status_code==200
    assert not any(a["id"]==aid for a in (await client.get(route)).json())
    assert await api.app.state.db.fetchval("SELECT session_enc FROM telegram_accounts WHERE id=$1",UUID(aid)) is None
    assert (await client.post("/api/logout",json={})).status_code==200
    assert (await client.get(route)).status_code==401
