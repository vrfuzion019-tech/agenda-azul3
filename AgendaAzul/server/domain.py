import hashlib
import unicodedata
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

BRT = ZoneInfo("America/Sao_Paulo")
WINDOW = timedelta(minutes=10)
GRACE = timedelta(seconds=15)


def now():
    return datetime.now(BRT)


def digest(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


def price_for(requested, scheduled):
    requested, scheduled = requested.astimezone(BRT), scheduled.astimezone(BRT)
    if scheduled <= requested:
        raise ValueError("Selecione um horário futuro em Brasília.")
    if scheduled.date() > requested.date():
        return 6000
    return 7000 if requested.time() <= time(15) else 7500


def refund_for(amount, position):
    if position < 1:
        raise ValueError("Informe a posição no grupo.")
    return 0 if position <= 32 else amount // 2 if position <= 37 else amount


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def matches(rule, chat, sender, text, timestamp, has_media=False):
    """Gatilho do modo 'ok' (Aberto com OK).

    Aceita:
    - texto exatamente igual ao trigger_text configurado, ou
    - figurinha/imagem/mídia enviada pela guia (has_media=True),
    desde que venha do guide, no chat certo e a partir do horário programado.
    """
    if rule.get("mode") != "ok":
        return False
    expected_chat = rule.get("chat_id", rule.get("chat"))
    if chat != expected_chat or sender != rule.get("guide"):
        return False
    if not (rule["scheduled"] <= timestamp < rule["scheduled"] + WINDOW):
        return False
    if has_media:
        return True
    trigger = rule.get("trigger_text") or ""
    return bool(trigger) and normalize(text or "") == normalize(trigger)
