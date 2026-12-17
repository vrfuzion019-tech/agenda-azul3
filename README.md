# Agenda Azul

Painel de agendamento de senhas para visitas pelo Telegram. Cobrança por serviço. O administrador confirma o Pix, faz o login da conta do cliente (código + 2FA via atendimento no WhatsApp), programa o envio e acompanha o resultado. A sessão do cliente é **temporária** e é apagada após o envio.

## Minhas contas Telegram (novo)

1. Abra **Sessões → Adicionar sessão** no painel administrativo.
2. Digite seu telefone completo, com DDI (ex.: +5511999999999).
3. Confirme o código recebido no Telegram/SMS. Se a conta tiver verificação em duas etapas, digite sua senha 2FA (não é o PIN local do aplicativo).
4. A conexão fica salva no PostgreSQL, cifrada com SESSION_KEY. A janela para programar a mensagem aparece automaticamente após o login.
5. Escolha um grupo real listado pela sua conta, data e hora de Brasília, modalidade (Aberto sem OK / Aberto com OK / Fechado) e texto da mensagem. Para Aberto com OK, informe o ID numérico do remetente autorizado e texto de autorização.
6. Clique em **Agendar envio**. A fila pessoal aparece em **Sessões** e **Programadas**, sem afetar clientes, valores ou pagamentos.
7. Para outro envio, entre em **Sessões → Programar mensagem** na conta salva. Atualize os grupos se necessário.
8. Para cancelar um envio pendente, use o botão na lista. Para remover a conta, clique em **Remover** (apaga a sessão local e cancela os pendentes). Para encerrar a autorização também no Telegram, acesse Configurações → Dispositivos no aplicativo Telegram.

A conta pessoal não é apagada após um disparo. O sistema permite várias contas e vários envios futuros, mas não aceita janelas de envio/preparação sobrepostas para a mesma conta. Isso evita o uso simultâneo da mesma autorização Telegram por conexões diferentes. A listagem de grupos usa cache e pode ser atualizada quando o worker não está usando a conta. Use somente contas e grupos em que possui autorização.

### Como atualizar uma implantação existente no Render

- Substitua os arquivos de código no repositório GitHub e faça commit; mantenha suas variáveis de ambiente e banco de dados existentes.
- Faça o deploy da nova versão do Web Service e do Background Worker (ambos precisam usar o código atualizado).
- A migração é automática no startup do Web Service: cria tabelas novas sem apagar reservas existentes. Não apague o banco.
- Confira TG_API_ID, TG_API_HASH e a **mesma** SESSION_KEY no Web Service e no Background Worker. Não troque uma chave válida existente, pois sessões cifradas com ela se tornariam inacessíveis.
- Se ainda não criou a chave, execute localmente `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` e coloque o resultado nas variáveis do Render, nunca no GitHub.
- Mantenha uma única instância do Web Service (login interativo em memória), HTTPS e o Background Worker ativo.
- Em execução demo, login real fica desabilitado.
- O painel não envia mensagens diretamente: o worker é indispensável e deve apontar para o mesmo PostgreSQL. Os envios dependem de conexão, permissões e limites do Telegram; não há garantia de latência exata.

## Fluxo operacional (produção)

1. **Admin** cria o agendamento (cliente + data/hora da visita).
2. Cliente recebe o link do formulário, preenche os dados da visita.
3. Cliente é orientado a falar no WhatsApp **(11) 97646-9685** para efetuar o Pix com o atendimento.
4. Atendimento confirma o pagamento no painel (`Confirmar recebimento`).
5. No detalhe do agendamento, admin clica em **Logar conta Telegram**:
   - Informa o telefone (ou usa o cadastrado)
   - Código chega no dispositivo do cliente → cliente envia no WhatsApp → admin cola
   - Se houver 2FA, o mesmo processo com a senha de verificação em duas etapas
6. Admin seleciona o **grupo** de destino na lista da conta.
7. O **worker** (Background Worker) pré-conecta a sessão minutos antes do horário, aguarda o gatilho (horário / OK / reabertura) e envia **uma única vez**.
8. Após envio (ou falha definitiva) a sessão é **apagada** automaticamente.

### Edição de mensagens programadas

- Aba **Programadas**: lista os envios futuros (`ready` / `linked` / `sending`).
- No detalhe de qualquer agendamento ainda não enviado, use **Editar horário / mensagem** para alterar data/hora, grupo, tipo de envio e texto da mensagem.

## Demonstração local

```sh
docker compose -f compose.demo.yaml up --build -d
```

Abra http://localhost:3000. Dados fictícios, sem Telegram real.

## Produção com Docker (VPS ou máquina própria)

```sh
python3 setup_env.py
# Preencha PUBLIC_ORIGIN=https://seu-dominio.com.br no .env
docker compose up -d --build --wait
```

Serviços:
- `api` – painel + API (porta 3000 no host)
- `worker` – envio programado
- `db` – PostgreSQL

Coloque um proxy reverso HTTPS (Caddy/Nginx) na frente da porta 3000.

## Produção no Render (recomendado se você já usa a plataforma)

1. Suba o repositório no GitHub.
2. No Render, use o arquivo `render.yaml` (Blueprint) ou crie manualmente:
   - **PostgreSQL** (pago)
   - **Web Service** (Docker, comando: `uvicorn server.api:app --host 0.0.0.0 --port $PORT`)
   - **Background Worker** (Docker, comando: `python -m server.agent`)
3. Variáveis de ambiente obrigatórias (Web + Worker):
   - `DATABASE_URL` (do Postgres do Render)
   - `ADMIN_HASH` (gerado por `setup_env.py`)
   - `SESSION_KEY` (Fernet key – 32 bytes url-safe base64)
   - `TG_API_ID` e `TG_API_HASH` (my.telegram.org)
   - `PUBLIC_ORIGIN` = URL HTTPS do Web Service
4. Opcional: `TELEGRAM_CLIENT_ID` / `TELEGRAM_CLIENT_SECRET` se usar login oficial OIDC do Telegram no formulário do cliente.

O worker fica sempre ligado no plano pago e pré-conecta a sessão antes do horário, mantendo o envio o mais próximo possível do instante programado.

## Segurança

- Sessões StringSession são cifradas com Fernet (`SESSION_KEY`) e guardadas no PostgreSQL.
- Após `sent` / `failed` / `uncertain` definitivo a sessão temporária de cliente é apagada. Sessões pessoais são mantidas até remoção manual.
- Código e senha de 2FA nunca são logados nem armazenados.
- Login interativo usa estado em memória com TTL de 10 minutos.
- O painel admin usa cookie HttpOnly + senha scrypt.

## Formas de envio (gatilhos)

| Modalidade | Código | Gatilho de disparo |
|------------|--------|--------------------|
| Aberto sem OK | `clock` | Horário exato em Brasília (tolerância 15 s). Grupo permanece aberto. |
| Aberto com OK | `ok` | Autorização da guia após o horário: texto configurado **ou** figurinha/imagem. |
| Fechado | `closed` | Primeira **reabertura** da permissão de envio a partir do horário (ignora abertura para rascunhos e OK com grupo fechado). |

## Estrutura

```
AgendaAzul/
  server/
    api.py          # FastAPI – painel e endpoints de login
    agent.py        # Worker de envio (managed)
    telelogin.py    # Fluxo telefone → código → 2FA
    personal.py     # Contas pessoais e fila de mensagens
    identity.py     # OIDC Telegram (formulário do cliente)
    domain.py       # Regras de preço, janela, normalização
    schema.sql
  web/              # Interface React
  Dockerfile
  compose.yaml
  render.yaml
  setup_env.py
```

## Testes

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export TEST_DATABASE_URL=postgresql://...
pytest -q
```

## Notas importantes

- Contas com 2FA exigem que o cliente forneça a senha de verificação em duas etapas ao atendimento.
- O envio é feito **pelo perfil do cliente** (userbot). Respeite os Termos de Serviço do Telegram.
- Não compartilhe `SESSION_KEY`, `ADMIN_HASH` nem dumps do banco contendo `session_enc`.
