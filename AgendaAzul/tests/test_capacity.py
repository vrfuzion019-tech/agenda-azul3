"""Benchmark opcional e local. Não abre conexões com o Telegram."""

import asyncio
import os
import secrets
import time
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pytest

from server import api
from server.domain import digest


async def test_capacity(monkeypatch):
    url = os.getenv("LOAD_DATABASE_URL", "")
    if not url:
        pytest.skip("Defina LOAD_DATABASE_URL para o teste de capacidade isolado.")
    assert url.endswith("_test") and urlsplit(url).hostname in (
        "localhost",
        "127.0.0.1",
    )
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(api, "DEMO", False)
    monkeypatch.setattr(api, "HASH", "disabled.disabled")
    n = 2000
    keys = [secrets.token_urlsafe(32) for i in range(n)]
    ids = [uuid4() for key in keys]
    async with (
        api.lifespan(api.app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app),
            base_url="http://local",
            headers={"X-Azul": "1"},
        ) as client,
    ):
        pool = api.app.state.db
        async with pool.acquire() as c, c.transaction():
            await c.executemany(
                "insert into customers(id,name,phone) values($1,'SIMULADO',$2)",
                [(uid, str(uid)) for uid in ids],
            )
            await c.executemany(
                """insert into bookings(customer,state,mode,scheduled,price,paid,consent,agent_hash)
            values($1,'linked','ok',now()-interval '2 seconds',6000,now(),now(),$2)""",
                [(uid, digest(key)) for uid, key in zip(ids, keys)],
            )
        try:
            t = time.perf_counter()
            pulses = await asyncio.gather(
                *(
                    client.post("/api/agent/pulse", json={"keys": keys[i : i + 80]})
                    for i in range(0, n, 80)
                )
            )
            assert sum(len(r.json()["live"]) for r in pulses) == n
            p = time.perf_counter()

            async def request(i):
                return await client.post("/api/agent/claim", json={"key": keys[i]})

            for i in range(0, n, 100):
                batch = await asyncio.gather(*(request(j) for j in range(i, i + 100)))
                assert all(r.status_code == 200 for r in batch)
            t2 = time.perf_counter()
            print(
                f"ASGI local, n={n}: presença {p - t:.3f}s, autorizações {t2 - p:.3f}s"
            )
            assert (await request(1)).status_code == 409
        finally:
            async with pool.acquire() as c, c.transaction():
                await c.execute(
                    "delete from events using bookings b where events.booking=b.id and b.customer=any($1::uuid[])",
                    ids,
                )
                await c.execute(
                    "delete from bookings where customer=any($1::uuid[])", ids
                )
                await c.execute("delete from customers where id=any($1::uuid[])", ids)
