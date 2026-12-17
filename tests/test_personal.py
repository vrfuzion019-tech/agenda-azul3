"""Testes diretos das novas regras sem PostgreSQL nem Telegram externo."""
import pytest
from types import SimpleNamespace
from uuid import uuid4
from datetime import timedelta

from server import telelogin, personal
from server.domain import now
from fastapi import HTTPException


async def test_login_scope_is_bound(monkeypatch):
    pending = telelogin.PendingLogin("personal:owner", "+5511999999999", SimpleNamespace())
    monkeypatch.setattr(telelogin, "_PENDING", {"token":pending})
    with pytest.raises(RuntimeError,match="expirado"):
        await telelogin.submit_code("token","12345","personal:other")
    await telelogin.cancel_login("token","personal:other")
    assert telelogin._PENDING["token"] is pending
    pending.stage="password"
    with pytest.raises(RuntimeError,match="expirado"):
        await telelogin.submit_password("token","secret","personal:other")


class Transaction:
    async def __aenter__(self): return self
    async def __aexit__(self,*exc): return False


class FakeDatabase:
    def __init__(self, *, clash=False, group=True):
        self.aid=uuid4()
        self.clash=clash
        self.group=group
        self.saved=None
    def transaction(self): return Transaction()
    async def fetchrow(self, query, *args):
        if "FROM telegram_accounts" in query:
            return {"session_enc":"encrypted"}
        if "FROM telegram_groups" in query:
            return {"chat_id":-1001234567890,"access_hash":9223372036854770000,"name":"Grupo"} if self.group else None
        if "INSERT INTO telegram_accounts" in query:
            return {"id":self.aid,"name":"Teste","phone":"+5511999999999","connected_at":now()}
        raise AssertionError(query)
    async def fetchval(self,query,*args):
        if "SELECT EXISTS" in query: return self.clash
        if "INSERT INTO personal_messages" in query:
            self.saved=args
            return uuid4()
        raise AssertionError(query)


async def test_save_login_does_not_expose_credentials():
    c=FakeDatabase()
    result=await personal.save_login(c,{"stage":"done","user_id":123,"session_phone":"+5511999999999","first_name":"Teste","session_enc":"secret"})
    assert result["stage"]=="done"
    assert result["account"]["id"]==c.aid
    assert "session_enc" not in str(result) and "secret" not in str(result)


async def test_only_listed_group_can_be_scheduled():
    data=personal.Program(chat_id="-1001234567890", scheduled=now()+timedelta(hours=1),body="Teste")
    c=FakeDatabase()
    r=await personal.program(c.aid,data,c)
    assert r["id"] and c.saved[2:6]==(-1001234567890,9223372036854770000,"Grupo","Teste")
    with pytest.raises(HTTPException) as err:
        await personal.program(c.aid,data,FakeDatabase(group=False))
    assert err.value.status_code==422
    with pytest.raises(HTTPException) as err:
        await personal.program(c.aid,data,FakeDatabase(clash=True))
    assert err.value.status_code==409
    with pytest.raises(HTTPException) as err:
        await personal.program(c.aid,data.model_copy(update={"mode":"ok"}),c)
    assert err.value.status_code==422
