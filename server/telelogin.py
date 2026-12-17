"""Login interativo de contas Telegram (userbot) pelo painel admin.

Fluxo: start(phone) → code → password (se 2FA) → StringSession cifrada.
Sessões ficam apenas em memória durante o login e depois são salvas cifradas no banco.
Sessões de clientes são temporárias; sessões pessoais persistem até remoção.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import time
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from telethon import TelegramClient, errors
from telethon.sessions import StringSession

# Estado em memória (TTL curto). Em multi-worker use Redis; para Render single-instance ok.
_PENDING: dict[str, "PendingLogin"] = {}
_LOCK = asyncio.Lock()
TTL = 600  # 10 minutos


def _fernet() -> Fernet:
    key = os.environ.get("SESSION_KEY") or os.environ.get("VAULT_KEY")
    if not key:
        raise RuntimeError("SESSION_KEY ou VAULT_KEY não configurada.")
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_session(raw: str) -> str:
    return _fernet().encrypt(raw.encode()).decode()


def decrypt_session(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as e:
        raise ValueError("Sessão inválida ou chave incorreta.") from e


def telegram_client(session: str = "") -> TelegramClient:
    api_id = int(os.environ["TG_API_ID"])
    api_hash = os.environ["TG_API_HASH"]
    if api_id <= 0 or len(bytes.fromhex(api_hash)) != 16:
        raise ValueError("Credenciais Telegram inválidas.")
    return TelegramClient(
        StringSession(session),
        api_id,
        api_hash,
        device_model="Agenda Azul • Painel",
        system_version="1.0",
        app_version="1.0",
        lang_code="pt",
        system_lang_code="pt-BR",
        request_retries=1,
        connection_retries=2,
        flood_sleep_threshold=0,
        raise_last_call_error=True,
    )


@dataclass
class PendingLogin:
    booking_id: UUID | str
    phone: str
    client: TelegramClient
    phone_code_hash: str | None = None
    created: float = field(default_factory=time.monotonic)
    stage: str = "code"  # code | password | done

    def expired(self) -> bool:
        return time.monotonic() - self.created > TTL


async def _cleanup_expired() -> None:
    async with _LOCK:
        dead = [k for k, v in _PENDING.items() if v.expired()]
        for k in dead:
            p = _PENDING.pop(k, None)
            if p:
                try:
                    await p.client.disconnect()
                except Exception:
                    pass


async def start_login(booking_id: UUID | str, phone: str) -> dict[str, Any]:
    """Inicia o envio do código. Retorna token de fluxo para os próximos passos."""
    await _cleanup_expired()
    phone = phone.strip()
    if not phone.startswith("+"):
        phone = "+" + phone.lstrip("+")

    token = secrets.token_urlsafe(24)
    try:
        _fernet()
        client = telegram_client()
    except (KeyError, ValueError, RuntimeError) as e:
        raise RuntimeError("Configure TG_API_ID, TG_API_HASH e SESSION_KEY corretamente no servidor.") from e

    try:
        await client.connect()
        result = await client.send_code_request(phone)
    except errors.FloodWaitError as e:
        await client.disconnect()
        raise RuntimeError(f"Telegram pediu espera de {e.seconds}s. Tente mais tarde.") from e
    except errors.PhoneNumberInvalidError as e:
        await client.disconnect()
        raise RuntimeError("Número de telefone inválido.") from e
    except errors.PhoneNumberBannedError as e:
        await client.disconnect()
        raise RuntimeError("Este número está banido no Telegram.") from e
    except Exception as e:
        await client.disconnect()
        raise RuntimeError(f"Falha ao solicitar código: {type(e).__name__}") from e

    async with _LOCK:
        # Remove qualquer login anterior do mesmo booking
        for k, v in list(_PENDING.items()):
            if v.booking_id == booking_id:
                try:
                    await v.client.disconnect()
                except Exception:
                    pass
                _PENDING.pop(k, None)
        _PENDING[token] = PendingLogin(
            booking_id=booking_id,
            phone=phone,
            client=client,
            phone_code_hash=result.phone_code_hash,
            stage="code",
        )

    return {
        "token": token,
        "stage": "code",
        "message": "Código enviado. Digite o código recebido no Telegram ou SMS.",
        "ttl": TTL,
    }


async def submit_code(token: str, code: str, scope: UUID | str | None = None) -> dict[str, Any]:
    """Envia o código. Pode concluir o login ou pedir a senha de 2FA."""
    await _cleanup_expired()
    code = code.strip().replace(" ", "")

    async with _LOCK:
        pending = _PENDING.get(token)
        if not pending or pending.expired() or (scope is not None and pending.booking_id != scope):
            raise RuntimeError("Fluxo expirado. Inicie o login novamente.")
        if pending.stage != "code":
            raise RuntimeError("Estado inválido. Espere a senha de 2FA ou reinicie.")

    client = pending.client
    try:
        await client.sign_in(
            phone=pending.phone,
            code=code,
            phone_code_hash=pending.phone_code_hash,
        )
    except errors.SessionPasswordNeededError:
        pending.stage = "password"
        return {
            "token": token,
            "stage": "password",
            "message": "Digite sua senha de verificação em duas etapas (2FA).",
        }
    except errors.PhoneCodeInvalidError as e:
        raise RuntimeError("Código inválido. Confira e tente novamente.") from e
    except errors.PhoneCodeExpiredError as e:
        async with _LOCK:
            _PENDING.pop(token, None)
        try:
            await client.disconnect()
        except Exception:
            pass
        raise RuntimeError("Código expirado. Inicie o login novamente.") from e
    except errors.FloodWaitError as e:
        raise RuntimeError(f"Telegram pediu espera de {e.seconds}s.") from e
    except Exception as e:
        raise RuntimeError(f"Falha no código: {type(e).__name__}") from e

    return await _finish(token, pending)


async def submit_password(token: str, password: str, scope: UUID | str | None = None) -> dict[str, Any]:
    """Conclui o login com a senha de verificação em duas etapas."""
    await _cleanup_expired()

    async with _LOCK:
        pending = _PENDING.get(token)
        if not pending or pending.expired() or (scope is not None and pending.booking_id != scope):
            raise RuntimeError("Fluxo expirado. Inicie o login novamente.")
        if pending.stage != "password":
            raise RuntimeError("Estado inválido. Reinicie o login.")

    client = pending.client
    try:
        await client.sign_in(password=password)
    except errors.PasswordHashInvalidError as e:
        raise RuntimeError("Senha de 2FA incorreta.") from e
    except errors.FloodWaitError as e:
        raise RuntimeError(f"Telegram pediu espera de {e.seconds}s.") from e
    except Exception as e:
        raise RuntimeError(f"Falha na senha 2FA: {type(e).__name__}") from e

    return await _finish(token, pending)


async def _finish(token: str, pending: PendingLogin) -> dict[str, Any]:
    client = pending.client
    try:
        me = await client.get_me()
    except Exception as e:
        await cancel_login(token, pending.booking_id)
        raise RuntimeError("Não foi possível confirmar a conta. Inicie o login novamente.") from e
    if not me or me.bot:
        await client.disconnect()
        async with _LOCK:
            _PENDING.pop(token, None)
        raise RuntimeError("Conta inválida (bot ou sem usuário).")

    phone = ("+" + me.phone) if me.phone else pending.phone
    session_str = client.session.save()
    await client.disconnect()

    async with _LOCK:
        _PENDING.pop(token, None)

    enc = encrypt_session(session_str)
    return {
        "stage": "done",
        "session_enc": enc,
        "session_phone": phone,
        "user_id": me.id,
        "first_name": me.first_name or "",
        "message": "Login concluído. Sessão salva e pronta para o envio programado.",
    }


async def cancel_login(token: str, scope: UUID | str | None = None) -> None:
    async with _LOCK:
        pending = _PENDING.get(token)
        if pending and (scope is None or pending.booking_id == scope):
            _PENDING.pop(token, None)
        else:
            pending = None
    if pending:
        try:
            await pending.client.disconnect()
        except Exception:
            pass


async def list_groups(session_enc: str) -> list[dict]:
    """Lista grupos do usuário (para o admin escolher o destino)."""
    raw = decrypt_session(session_enc)
    client = telegram_client(raw)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            raise RuntimeError("Sessão não autorizada. Conecte a conta novamente.")
        groups = []
        async for dialog in client.iter_dialogs():
            if dialog.is_group and not getattr(dialog.entity, "broadcast", False):
                groups.append(
                    {
                        "id": str(dialog.id),
                        "name": dialog.name or str(dialog.id),
                        "access_hash": str(dialog.entity.access_hash)
                            if getattr(dialog.entity, "access_hash", None) is not None else None,
                    }
                )
        return groups
    finally:
        await client.disconnect()
