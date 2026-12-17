"""Gerador local de .env. Nunca versionar ou transmitir os arquivos de ambiente."""

import base64
import getpass
import hashlib
import os
import secrets
import sys

os.umask(0o077)

if os.path.exists(".env"):
    sys.exit(".env já existe. Remova manualmente se quiser recriar.")

pw = getpass.getpass("Defina a senha administrativa (mínimo 14 caracteres): ")
if len(pw) < 14 or pw != getpass.getpass("Repita a senha: "):
    sys.exit("Senhas diferentes ou curtas.")

salt = secrets.token_bytes(16)
hashed = hashlib.scrypt(
    pw.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2
).hex()

session_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()

print("\nCredenciais da API Telegram (my.telegram.org) – obrigatórias para login e envio:")
aid = input("TG_API_ID: ").strip()
ahash = getpass.getpass("TG_API_HASH: ").strip()
try:
    int(aid)
    if len(bytes.fromhex(ahash)) != 16:
        raise ValueError
except Exception:
    sys.exit("API ID/hash inválidos.")

with open(".env", "x") as out:
    out.write(
        f"POSTGRES_PASSWORD={secrets.token_urlsafe(32)}\n"
        f"ADMIN_HASH={salt.hex()}.{hashed}\n"
        f"SESSION_KEY={session_key}\n"
        f"TG_API_ID={aid}\n"
        f"TG_API_HASH={ahash}\n"
        "LOCAL_HTTP=0\n"
        "PUBLIC_ORIGIN=\n"
        "TELEGRAM_CLIENT_ID=\n"
        "TELEGRAM_CLIENT_SECRET=\n"
        "WORKER_POLL=3\n"
        "PRECONNECT_MINUTES=4\n"
        "WORKER_MAX=40\n"
    )

print(
    "\n.env criado. Preencha PUBLIC_ORIGIN (HTTPS) e, se usar, TELEGRAM_CLIENT_ID/SECRET.\n"
    "Proteja o arquivo. SESSION_KEY cifra as sessões dos clientes no banco.\n"
    "Para Docker: docker compose up -d --build\n"
    "Para Render: use render.yaml e configure as mesmas variáveis no dashboard."
)
