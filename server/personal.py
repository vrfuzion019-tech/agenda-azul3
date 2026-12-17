"""Sessões pessoais e fila independente. Todos os endpoints exigem admin."""
from datetime import datetime, timedelta
from uuid import UUID
from fastapi import Depends, HTTPException, Request
from pydantic import Field
from typing import Literal

from . import telelogin
from .domain import BRT, GRACE, WINDOW, digest, now
from .api import app, admin, ensure, Input, LoginCode, LoginPassword, LoginCancel, COOKIE
from . import api as base
import os

# A mesma trava é usada pelo worker para evitar conexões simultâneas com a mesma chave.
LOCK_SQL = "hashtextextended($1::text, 78142)"
PRE = timedelta(minutes=int(os.getenv("PRECONNECT_MINUTES", "4")) + 2)


def enabled():
    ensure(not base.DEMO, "Login real indisponível na demonstração.", 403)


def scope(req):
    return "personal:" + digest(req.cookies.get(COOKIE, ""))


class Phone(Input):
    phone: str = Field(pattern=r"^\+[1-9]\d{7,14}$")


class Program(Input):
    chat_id: str = Field(pattern=r"^-\d{1,15}$")
    scheduled: datetime
    body: str = Field(min_length=1, max_length=1000)
    mode: Literal["clock", "ok", "closed"] = "clock"
    guide: int | None = Field(default=None, gt=0, lt=2**52)
    trigger_text: str | None = Field(default=None, min_length=1, max_length=96)


@app.post("/api/telegram-sessions/login/start")
async def start(data: Phone, req: Request, c=Depends(admin)):
    enabled()
    ensure(not await c.fetchval("SELECT 1 FROM telegram_accounts WHERE phone=$1 AND session_enc IS NOT NULL", data.phone),
           "Esta conta já está conectada. Use a sessão existente ou remova-a antes de reconectar.")
    try:
        return await telelogin.start_login(scope(req), data.phone)
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e


async def save_login(c, result):
    if result["stage"] != "done":
        return result
    # The new login belongs to this administrator; never serialize session_enc.
    async with c.transaction():
        row = await c.fetchrow(
            """INSERT INTO telegram_accounts(telegram_id,phone,name,session_enc)
            VALUES($1,$2,$3,$4)
            ON CONFLICT(telegram_id) DO UPDATE SET
              phone=excluded.phone,name=excluded.name,session_enc=excluded.session_enc,connected_at=now()
              WHERE telegram_accounts.session_enc IS NULL
            RETURNING id,phone,name,connected_at""",
            result["user_id"], result["session_phone"], result["first_name"],
            result["session_enc"],
        )
        if not row:
            raise HTTPException(409, "Esta conta já está cadastrada. Use a sessão existente ou remova-a antes de reconectar.")
    return {"stage": "done", "account": dict(row), "message": "Conta conectada."}


@app.post("/api/telegram-sessions/login/code")
async def code(data: LoginCode, req: Request, c=Depends(admin)):
    enabled()
    try:
        result = await telelogin.submit_code(data.token, data.code, scope(req))
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e
    return await save_login(c, result)


@app.post("/api/telegram-sessions/login/password")
async def password(data: LoginPassword, req: Request, c=Depends(admin)):
    enabled()
    try:
        result = await telelogin.submit_password(data.token, data.password, scope(req))
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e
    return await save_login(c, result)


@app.post("/api/telegram-sessions/login/cancel")
async def cancel(data: LoginCancel, req: Request, c=Depends(admin)):
    enabled()
    await telelogin.cancel_login(data.token, scope(req))
    return {"ok": True}


@app.get("/api/telegram-sessions")
async def accounts(c=Depends(admin)):
    rows = await c.fetch(
        """SELECT a.id,a.name,a.phone,a.connected_at,
                  (SELECT count(*) FROM personal_messages p WHERE p.account_id=a.id
                   AND p.state IN ('linked','sending')) AS pending
           FROM telegram_accounts a WHERE a.session_enc IS NOT NULL ORDER BY connected_at DESC"""
    )
    return [dict(r) for r in rows]


async def get_account(c, aid):
    row = await c.fetchrow("SELECT * FROM telegram_accounts WHERE id=$1 AND session_enc IS NOT NULL", aid)
    ensure(row, "Sessão não encontrada. Conecte uma conta.", 404)
    return row


@app.get("/api/telegram-sessions/{aid}/groups")
async def groups(aid: UUID, c=Depends(admin)):
    enabled()
    await get_account(c, aid)
    rows = await c.fetch("SELECT chat_id::text AS id,name FROM telegram_groups WHERE account_id=$1 ORDER BY lower(name)", aid)
    return {"groups": [dict(r) for r in rows]}


@app.post("/api/telegram-sessions/{aid}/groups/refresh")
async def refresh_groups(aid: UUID, c=Depends(admin)):
    enabled()
    async with c.transaction():
        ensure(await c.fetchval(f"SELECT pg_try_advisory_xact_lock({LOCK_SQL})", str(aid)),
               "Sessão em uso pelo worker. Aguarde o envio terminar para atualizar os grupos.")
        account = await get_account(c, aid)
        try:
            groups = await telelogin.list_groups(account["session_enc"])
        except RuntimeError as e:
            raise HTTPException(400, str(e)) from e
        except Exception as e:
            raise HTTPException(400, "Não foi possível consultar os grupos. Verifique a sessão e tente novamente.") from e
        await c.execute("DELETE FROM telegram_groups WHERE account_id=$1", aid)
        await c.executemany("INSERT INTO telegram_groups(account_id,chat_id,name,access_hash) VALUES($1,$2,$3,$4)",
                            [(aid, int(g["id"]), g["name"], int(g["access_hash"]) if g["access_hash"] is not None else None) for g in groups])
    return {"groups": [{"id": g["id"], "name": g["name"]} for g in groups]}


@app.post("/api/telegram-sessions/{aid}/remove")
async def remove(aid: UUID, c=Depends(admin)):
    enabled()
    async with c.transaction():
        ensure(await c.fetchval(f"SELECT pg_try_advisory_xact_lock({LOCK_SQL})", str(aid)),
               "Há um envio em preparação. Cancele o agendamento ou aguarde.")
        account = await c.fetchrow("SELECT session_enc FROM telegram_accounts WHERE id=$1 FOR UPDATE", aid)
        ensure(account and account["session_enc"], "Sessão não encontrada.", 404)
        ensure(not await c.fetchval("SELECT 1 FROM personal_messages WHERE account_id=$1 AND state='sending' LIMIT 1", aid),
               "Aguarde o envio em andamento.")
        await c.execute("UPDATE personal_messages SET state='cancelled',finished=now() WHERE account_id=$1 AND state='linked'", aid)
        await c.execute("DELETE FROM telegram_groups WHERE account_id=$1", aid)
        await c.execute("UPDATE telegram_accounts SET session_enc=NULL WHERE id=$1", aid)
    return {"ok": True}


@app.post("/api/telegram-sessions/{aid}/messages")
async def program(aid: UUID, data: Program, c=Depends(admin)):
    enabled()
    when = data.scheduled if data.scheduled.tzinfo else data.scheduled.replace(tzinfo=BRT)
    ensure(now() < when <= now() + timedelta(days=365), "Selecione um horário futuro nos próximos 365 dias.", 422)
    ensure(data.mode != "ok" or (data.guide and data.trigger_text), "Informe o ID numérico da guia e o texto de autorização.", 422)
    async with c.transaction():
        account = await c.fetchrow("SELECT session_enc FROM telegram_accounts WHERE id=$1 FOR UPDATE", aid)
        ensure(account and account["session_enc"], "Sessão não encontrada.", 404)
        group = await c.fetchrow("SELECT * FROM telegram_groups WHERE account_id=$1 AND chat_id=$2", aid, int(data.chat_id))
        ensure(group, "Selecione um grupo da lista desta conta.", 422)
        # One connection at a time per Telegram authorization. Reserve preconnect + trigger window.
        duration = GRACE if data.mode == "clock" else WINDOW
        clash = await c.fetchval(
            """SELECT EXISTS(SELECT 1 FROM personal_messages
            WHERE account_id=$1 AND state IN ('linked','sending')
            AND scheduled-$2::interval < $3
            AND scheduled+CASE WHEN mode='clock' THEN $4::interval ELSE $5::interval END > $6)""",
            aid, PRE, when + duration, GRACE, WINDOW, when - PRE)
        ensure(not clash, "Esta conta já possui um envio com janela de preparação sobreposta. Escolha outro horário ou outra conta.")
        mid = await c.fetchval(
            """INSERT INTO personal_messages(account_id,scheduled,chat_id,access_hash,group_name,body,mode,guide,trigger_text)
            VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING id""",
            aid, when, group["chat_id"], group["access_hash"], group["name"], data.body, data.mode,
            data.guide if data.mode == "ok" else None, data.trigger_text if data.mode == "ok" else None)
    return {"id": mid}


@app.get("/api/personal-messages")
async def messages(c=Depends(admin)):
    rows = await c.fetch(
        """SELECT p.id, p.account_id,p.scheduled,p.group_name,p.body,p.mode,p.state,p.reason,p.finished,
                  a.name,a.phone
           FROM personal_messages p JOIN telegram_accounts a ON a.id=p.account_id
           ORDER BY (p.state IN ('linked','sending')) DESC,
                    CASE WHEN p.state IN ('linked','sending') THEN p.scheduled END ASC,
                    p.scheduled DESC LIMIT 100"""
    )
    return [dict(r) for r in rows]


@app.post("/api/personal-messages/{mid}/cancel")
async def cancel_message(mid: UUID, c=Depends(admin)):
    enabled()
    row = await c.fetchval("UPDATE personal_messages SET state='cancelled',finished=now() WHERE id=$1 AND state='linked' RETURNING id", mid)
    ensure(row, "Só é possível cancelar uma mensagem ainda não enviada.")
    return {"ok": True}
