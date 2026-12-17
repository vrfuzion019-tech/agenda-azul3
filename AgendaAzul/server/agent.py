"""Agente de envio programado (worker).

Roda continuamente (Background Worker no Render ou serviço Docker).
- Carrega sessões cifradas do banco (delivery=managed).
- Pré-conecta alguns minutos antes do horário.
- Aguarda o gatilho (clock / ok / closed).
- Envia a mensagem uma única vez.
- Apaga sessões temporárias de clientes após conclusão; mantém as pessoais.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
import sys
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import asyncpg
from telethon import TelegramClient, errors, events, types, utils
from telethon.sessions import StringSession

from .domain import BRT, GRACE, WINDOW, matches, now
from .telelogin import decrypt_session, telegram_client

POLL = float(os.getenv("WORKER_POLL", "3"))
PRECONNECT = timedelta(minutes=int(os.getenv("PRECONNECT_MINUTES", "4")))
MAX_CONCURRENT = int(os.getenv("WORKER_MAX", "40"))


async def get_pool() -> asyncpg.Pool:
    return await asyncpg.create_pool(
        os.environ["DATABASE_URL"],
        min_size=1,
        max_size=8,
        command_timeout=20,
        server_settings={"timezone": "UTC"},
    )


async def clear_session(pool: asyncpg.Pool, bid: UUID) -> None:
    async with pool.acquire() as c:
        await c.execute(
            """UPDATE bookings SET session_enc=null, session_phone=null, session_at=null,
               chat_id=null, access_hash=null, agent_hash=null
             WHERE id=$1""",
            bid,
        )


async def report(
    pool: asyncpg.Pool,
    bid: UUID,
    outcome: str,
    reason: str | None = None,
) -> None:
    async with pool.acquire() as c:
        async with c.transaction():
            row = await c.fetchrow(
                """UPDATE bookings SET state=$2, reason=$3, finished=now(),
                   session_enc=null, session_phone=null, session_at=null,
                   chat_id=null, access_hash=null, agent_hash=null
                 WHERE id=$1 AND state IN ('linked','sending')
                 RETURNING id""",
                bid,
                outcome,
                reason,
            )
            if row:
                await c.execute(
                    "INSERT INTO events(booking, action) VALUES ($1, $2)",
                    bid,
                    f"result_{outcome}" + (f":{reason}" if reason else ""),
                )


async def claim(pool: asyncpg.Pool, bid: UUID) -> bool:
    async with pool.acquire() as c:
        row = await c.fetchrow(
            """UPDATE bookings SET state='sending', claimed=now()
             WHERE id=$1 AND state='linked' AND session_enc IS NOT NULL
               AND paid IS NOT NULL AND consent IS NOT NULL
             RETURNING id""",
            bid,
        )
        return bool(row)


def resolve_target(rule: dict) -> Any:
    raw, kind = utils.resolve_id(rule["chat_id"])
    if kind is types.PeerChannel and rule.get("access_hash") is not None:
        return types.InputPeerChannel(raw, rule["access_hash"])
    if kind is types.PeerChat:
        return types.InputPeerChat(raw)
    raise ValueError("Somente grupos são suportados.")


def opened(rights) -> bool:
    """Retorna True se membros comuns podem enviar mensagens.

    Aceita:
    - ChatBannedRights (True = proibido) → UpdateChatDefaultBannedRights
    - ParticipantPermissions (True = permitido) → client.get_permissions
    """
    if rights is None:
        return False
    if isinstance(rights, types.ChatBannedRights):
        banned = bool(
            getattr(rights, "send_messages", False)
            or getattr(rights, "send_plain", False)
        )
        return not banned
    if getattr(rights, "is_banned", False):
        return False
    send = getattr(rights, "send_messages", None)
    if send is None:
        send = getattr(rights, "send_plain", None)
    if send is None:
        return False
    return bool(send)


class Opening:
    def __init__(self, at: datetime):
        self.at = at
        self.before: bool | None = None
        self.signal = asyncio.Event()

    def observe(self, is_open: bool, when: datetime, explicit: bool = False) -> None:
        if (
            is_open
            and when >= self.at
            and (self.before is False or (self.before is None and explicit))
        ):
            self.signal.set()
        if not is_open:
            self.signal.clear()
        self.before = is_open


def _message_has_media(message) -> bool:
    """Figurinha, imagem, vídeo ou documento contam como sinal de autorização."""
    if getattr(message, "sticker", None):
        return True
    if getattr(message, "photo", None):
        return True
    doc = getattr(message, "document", None)
    if doc is not None:
        return True
    return False


async def wait_trigger(client: TelegramClient, target, rule: dict) -> None:
    """Aguarda o gatilho da modalidade configurada.

    - clock (Aberto sem OK): horário exato programado
    - ok (Aberto com OK): autorização da guia (texto exato, figurinha ou imagem)
      somente a partir do horário programado
    - closed (Fechado): primeira reabertura da permissão de envio a partir do horário
      (ignora abertura inicial para rascunhos)
    """
    when = rule["scheduled"]
    mode = rule["mode"]
    if mode == "clock":
        await asyncio.sleep(max(0, (when - now()).total_seconds()))
        return
    if mode == "ok":
        ok = asyncio.Event()

        @client.on(events.NewMessage(chats=target, incoming=True))
        async def on_text(event):
            if event.message.fwd_from:
                return
            media = _message_has_media(event.message)
            if matches(
                rule,
                event.chat_id,
                event.sender_id,
                event.raw_text,
                event.date,
                has_media=media,
            ):
                ok.set()

        await ok.wait()
        return

    # closed: aguarda reabertura (não a abertura inicial para rascunhos)
    door = Opening(when)

    @client.on(events.Raw(types.UpdateChatDefaultBannedRights))
    async def on_rights(update):
        if utils.get_peer_id(update.peer) == rule["chat_id"]:
            door.observe(opened(update.default_banned_rights), now(), True)

    # Também escuta atualizações de canal (supergrupos usam Channel, não Chat)
    @client.on(events.Raw(types.UpdateChannel))
    async def on_channel(_update):
        # Reconsulta permissões — UpdateChannel não carrega banned_rights
        try:
            rights = await client.get_permissions(target)
            door.observe(opened(rights), now(), True)
        except Exception:
            pass

    await asyncio.sleep(max(0, (when - now()).total_seconds() - 5))
    while not door.signal.is_set():
        before = door.before
        rights = await client.get_permissions(target)
        if before == door.before:
            door.observe(opened(rights), now())
        delay = (when - now()).total_seconds()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(door.signal.wait(), delay if delay > 0 else 12)


async def run_one(pool: asyncpg.Pool, rule: dict, claim_fn=claim, report_fn=report) -> None:
    bid = rule["id"]
    deadline = rule["scheduled"] + (GRACE if rule["mode"] == "clock" else WINDOW)
    client: TelegramClient | None = None
    claimed = False
    try:
        raw = decrypt_session(rule["session_enc"])
        client = telegram_client(raw)
        async with asyncio.timeout(90):
            await client.connect()
            if not await client.is_user_authorized():
                await report_fn(pool, bid, "failed", "session")
                return
            target = resolve_target(rule)
            entity = await client.get_entity(target)
            if not (
                isinstance(entity, types.Chat)
                or (
                    isinstance(entity, types.Channel)
                    and entity.megagroup
                    and not entity.broadcast
                )
            ):
                await report_fn(pool, bid, "failed", "permission")
                return

        async with asyncio.timeout(max(0.1, (deadline - now()).total_seconds())):
            await wait_trigger(client, target, rule)
            if not client.is_connected():
                raise ConnectionError("desconectado")
            if not await claim_fn(pool, bid):
                return
            claimed = True
            if now() >= deadline:
                await report_fn(pool, bid, "failed", "late")
                return
            await client.send_message(
                target, rule["body"], parse_mode=None, link_preview=False
            )
        await report_fn(pool, bid, "sent")
    except asyncio.CancelledError:
        raise
    except errors.FloodWaitError:
        await report_fn(pool, bid, "failed", "flood_wait")
    except (errors.ServerError, errors.TimedOutError, errors.RpcCallFailError):
        await report_fn(pool, bid, "uncertain" if claimed else "failed", "network")
    except errors.RPCError:
        await report_fn(pool, bid, "failed", "telegram_denied")
    except TimeoutError:
        await report_fn(
            pool,
            bid,
            "uncertain" if claimed else "failed",
            "network" if claimed else "no_trigger",
        )
    except Exception as e:
        print(f"Erro no envio {bid}: {type(e).__name__}", flush=True)
        await report_fn(pool, bid, "uncertain" if claimed else "failed", "network")
    finally:
        if client:
            try:
                await client.disconnect()
            except Exception:
                pass


async def fetch_due(pool: asyncpg.Pool) -> list[dict]:
    """Busca bookings managed com sessão, próximos do horário."""
    horizon = now() + PRECONNECT + timedelta(minutes=2)
    async with pool.acquire() as c:
        rows = await c.fetch(
            """SELECT id, scheduled, mode, guide, trigger_text, body,
                      session_enc, chat_id, access_hash, group_name
               FROM bookings
               WHERE delivery = 'managed'
                 AND state = 'linked'
                 AND session_enc IS NOT NULL
                 AND chat_id IS NOT NULL
                 AND paid IS NOT NULL
                 AND consent IS NOT NULL
                 AND scheduled <= $1
                 AND scheduled > now() - interval '30 minutes'
               ORDER BY scheduled
               LIMIT $2""",
            horizon,
            MAX_CONCURRENT,
        )
    out = []
    for r in rows:
        d = dict(r)
        d["scheduled"] = r["scheduled"].astimezone(BRT)
        out.append(d)
    return out


async def personal_due(pool):
    horizon = now() + PRECONNECT + timedelta(minutes=2)
    async with pool.acquire() as c:
        await c.execute("""UPDATE personal_messages SET state='failed',reason='late',finished=now()
            WHERE state='linked' AND scheduled + CASE WHEN mode='clock' THEN $1::interval ELSE $2::interval END <= now()""", GRACE, WINDOW)
        await c.execute("""UPDATE personal_messages SET state='uncertain',reason='network',finished=now()
            WHERE state='sending' AND claimed < now()-interval '90 seconds'""")
        return await c.fetch("""SELECT p.id,p.account_id FROM personal_messages p
            JOIN telegram_accounts a ON a.id=p.account_id
            WHERE p.state='linked' AND p.scheduled<=$1 AND a.session_enc IS NOT NULL
            ORDER BY p.scheduled LIMIT 40""", horizon)


async def run_personal(pool, mid, aid):
    async with pool.acquire() as c:
        key = str(aid)
        if not await c.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1::text,78142))", key):
            return
        try:
            row = await c.fetchrow("""SELECT p.*,a.session_enc FROM personal_messages p
                JOIN telegram_accounts a ON a.id=p.account_id
                WHERE p.id=$1 AND p.state='linked' AND a.session_enc IS NOT NULL""", mid)
            if not row:
                return

            async def personal_claim(_pool, bid):
                return bool(await c.fetchval("""UPDATE personal_messages SET state='sending',claimed=now()
                    WHERE id=$1 AND state='linked' RETURNING id""", bid))

            async def personal_report(_pool, bid, outcome, reason=None):
                await c.execute("""UPDATE personal_messages SET state=$2,reason=$3,finished=now()
                    WHERE id=$1 AND state IN ('linked','sending')""", bid, outcome, reason)

            rule = dict(row)
            rule["scheduled"] = row["scheduled"].astimezone(BRT)
            await run_one(pool, rule, claim_fn=personal_claim, report_fn=personal_report)
        finally:
            await c.execute("SELECT pg_advisory_unlock(hashtextextended($1::text,78142))", key)


async def worker() -> None:
    if not os.environ.get("TG_API_ID") or not os.environ.get("TG_API_HASH"):
        raise RuntimeError("TG_API_ID e TG_API_HASH são obrigatórios no worker.")
    if not (os.environ.get("SESSION_KEY") or os.environ.get("VAULT_KEY")):
        raise RuntimeError("SESSION_KEY ou VAULT_KEY obrigatória.")

    pool = await get_pool()
    tasks: dict[UUID, asyncio.Task] = {}
    personal_tasks: dict[UUID, tuple[UUID, asyncio.Task]] = {}
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop.set)

    print("Worker de envio iniciado.", flush=True)
    try:
        while not stop.is_set():
            # limpa tarefas terminadas
            for bid, t in list(tasks.items()):
                if t.done():
                    if not t.cancelled() and t.exception():
                        print(f"Falha isolada {bid}: {t.exception()}", flush=True)
                    tasks.pop(bid, None)

            if len(tasks) < MAX_CONCURRENT:
                try:
                    due = await fetch_due(pool)
                except Exception as e:
                    print(f"Erro ao buscar fila: {e}", flush=True)
                    due = []
                for rule in due:
                    bid = rule["id"]
                    if bid not in tasks:
                        tasks[bid] = asyncio.create_task(run_one(pool, rule))

            # Personal accounts share the worker, but do not affect paid bookings.
            try:
                for mid, (aid, task) in list(personal_tasks.items()):
                    if task.done():
                        if not task.cancelled() and task.exception():
                            print(f"Falha na tarefa pessoal {mid}: {type(task.exception()).__name__}", flush=True)
                        personal_tasks.pop(mid, None)
                # Release preconnected clients promptly when a pending message is cancelled.
                if personal_tasks:
                    async with pool.acquire() as c:
                        cancelled = await c.fetch("SELECT id FROM personal_messages WHERE id=ANY($1::uuid[]) AND state='cancelled'", list(personal_tasks))
                    for row in cancelled:
                        personal_tasks[row["id"]][1].cancel()
                if len(personal_tasks) < min(MAX_CONCURRENT, 4):
                    due_personal = await personal_due(pool)
                    active_accounts = {x[0] for x in personal_tasks.values()}
                    for row in due_personal:
                        if len(personal_tasks) >= min(MAX_CONCURRENT, 4):
                            break
                        mid, aid = row["id"], row["account_id"]
                        if mid not in personal_tasks and aid not in active_accounts:
                            personal_tasks[mid] = (aid, asyncio.create_task(run_personal(pool, mid, aid)))
                            active_accounts.add(aid)
            except Exception as e:
                print(f"Erro ao buscar fila pessoal: {type(e).__name__}", flush=True)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), POLL)
    finally:
        all_tasks = list(tasks.values()) + [t for _, t in personal_tasks.values()]
        for t in all_tasks:
            t.cancel()
        await asyncio.gather(*all_tasks, return_exceptions=True)
        await pool.close()
        print("Worker encerrado.", flush=True)


def main() -> None:
    os.umask(0o077)
    try:
        asyncio.run(worker())
    except Exception as e:
        sys.exit(f"Falha no worker ({type(e).__name__}): {e}")


if __name__ == "__main__":
    main()
