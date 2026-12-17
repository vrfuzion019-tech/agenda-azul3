import React, { useState, useEffect } from "react";
import {
  CalendarDays,
  ShieldCheck,
  Send,
  LockKeyhole,
  MessageCircle,
  Check,
  Share2,
  Smartphone,
  Monitor,
  FileCheck2,
  UserRound,
  Copy,
} from "lucide-react";
import {
  api,
  CopyText,
  ErrorText,
  explain,
  full,
  Logo,
  modes,
  money,
  phone,
  Rules,
  time,
} from "./common";
import "./visit.css";

const returns = ["identificado", "telefone", "invalido"];
const storage = "agenda.reserva";
const fake = () => ({
  demo: true,
  name: "Mariana Alves",
  phone: "+5511900000001",
  group_name: "Grupo Esperança",
  scheduled: new Date(
    new Date(Date.now() + 86400000).toISOString().slice(0, 10) +
      "T17:00:00-03:00",
  ).toISOString(),
  price: 6000,
});
function saved() {
  try {
    return sessionStorage.getItem(storage);
  } catch {
    return null;
  }
}
function warnText(step) {
  return ["Identificação", "Sua visita", "Conclusão"][step];
}
function Progress({ step }) {
  return (
    <ol className="visitSteps">
      {[0, 1, 2].map((i) => (
        <li
          key={i}
          className={i <= step ? "on" : ""}
          aria-current={step === i ? "step" : undefined}
        >
          <span>{i < step ? <Check /> : i + 1}</span>
          {warnText(i)}
        </li>
      ))}
    </ol>
  );
}
function Draft({ text, group, mode }) {
  const [copied, set] = useState(false),
    [message, warn] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      set(true);
    } catch {
      warn("Selecione o rascunho e copie o texto manualmente.");
    }
  }
  async function share() {
    try {
      await navigator.share({ text });
    } catch (e) {
      if (e.name !== "AbortError") warn("Copie o texto e cole no Telegram.");
    }
  }
  return (
    <section className="flow">
      <h3>Seu envio pelo celular</h3>
      <p>
        Guarde o rascunho antes de fechar esta página. No momento certo, abra o
        Telegram na sua conta, selecione <b>{group}</b> e confirme o envio.
      </p>
      <div className="draftText">{text}</div>
      <div className="actions">
        <button className="secondary" onClick={copy}>
          {copied ? <Check /> : <Copy />}
          {copied ? "Copiado" : "Copiar texto"}
        </button>
        {navigator.share && (
          <button className="primary" onClick={share}>
            <Share2 />
            Compartilhar
          </button>
        )}
      </div>
      <p>
        {mode === "ok"
          ? "Espere o sinal de autorização da guia (texto, figurinha ou imagem) após o horário."
          : mode === "closed"
            ? "Espere a reabertura do grupo a partir do horário (não a abertura para rascunhos)."
            : "O disparo ocorre no horário exato de Brasília."}{" "}
        No envio manual você confirma a mensagem no seu Telegram.
      </p>
      <ErrorText msg={message} />
    </section>
  );
}
export function ClientForm({ token }) {
  const preview = token === "exemplo";
  const key = returns.includes(token) ? saved() : token;
  const [data, set] = useState(null),
    [error, fail] = useState(""),
    [sent, finish] = useState(null);
  const [mode, choose] = useState(preview ? "clock" : ""),
    [delivery, method] = useState(preview ? "manual" : "managed"),
    [busy, working] = useState(false);
  const [identified, verify] = useState(false);
  useEffect(() => {
    if (preview) {
      set(fake());
      return;
    }
    if (!key) {
      fail(
        "Reabra o link da reserva no mesmo navegador em que iniciou a identificação.",
      );
      return;
    }
    api("form/info", { key })
      .then((row) => {
        set(row);
        verify(row.identified === true);
        if (!row.identified && token === "telefone")
          fail(
            "O número autorizado não corresponde à reserva. Confira a conta ou fale com a equipe.",
          );
        if (!row.identified && token === "invalido")
          fail(
            "A identificação não foi concluída. Tente novamente e permita a confirmação do telefone.",
          );
      })
      .catch((e) => fail(e.message));
  }, [token]);
  async function login() {
    fail("");
    if (data.demo) {
      verify(true);
      return;
    }
    working(true);
    try {
      sessionStorage.setItem(storage, key);
      const { url } = await api("form/login", { key });
      const target = new URL(url);
      if (
        target.origin !== "https://oauth.telegram.org" ||
        target.pathname !== "/auth"
      )
        throw Error("Endereço de login inválido.");
      location.assign(target.href);
    } catch (e) {
      fail(e.message);
      working(false);
    }
  }
  async function save(e) {
    e.preventDefault();
    fail("");
    working(true);
    const f = new FormData(e.currentTarget);
    const digits = f.get("whatsapp").replace(/\D/g, "");
    const whats = "+" + ([10, 11].includes(digits.length) ? "55" : "") + digits;
    const values = {
      key,
      visitor_name: f.get("visitor").trim(),
      unit_name: f.get("unit").trim(),
      whatsapp: whats,
      delivery,
      group_name: f.get("group").trim(),
      mode,
      guide: f.get("guide") ? Number(f.get("guide")) : null,
      trigger_text: f.get("trigger"),
      body: f.get("body").trim(),
      consent: f.has("consent"),
    };
    try {
      if (
        !/^\+[1-9]\d{7,14}$/.test(whats) ||
        values.visitor_name.length < 2 ||
        values.unit_name.length < 2 ||
        values.group_name.length < 2 ||
        !values.body
      )
        throw Error("Confira o WhatsApp, nome, unidade, grupo e rascunho.");
      const result = preview ? { demo: true } : await api("form", values);
      finish({ ...result, text: values.body, group: values.group_name });
      try {
        if (saved() === key) sessionStorage.removeItem(storage);
      } catch {}
      window.scrollTo(0, 0);
    } catch (e) {
      fail(e.message);
      if (e.message.includes("Identificação expirada")) verify(false);
    } finally {
      working(false);
    }
  }
  return (
    <main className="visit">
      <div className="visitBrand">
        <Logo />
        <span>
          <LockKeyhole />
          Área do cliente
        </span>
      </div>
      {data?.demo && (
        <div className="visitDemo">
          <span>Simulação com dados fictícios</span>
          {preview && (
            <a href={location.href.split("#")[0]}>Voltar ao painel</a>
          )}
        </div>
      )}
      <div className="card visitCard">
        <Progress step={sent ? 2 : identified ? 1 : 0} />
        {!data ? (
          <div className="flow visitInner">
            <h2>{error ? "Cadastro indisponível" : "Verificando reserva…"}</h2>
            <ErrorText msg={error} />
          </div>
        ) : sent ? (
          <div className="flow visitInner">
            <div className="success">
              <FileCheck2 />
            </div>
            <h1>{preview ? "Simulação concluída" : "Cadastro recebido"}</h1>
            {!preview && (
              <p className="whatsapp-cta">
                Agora fale com o atendimento no WhatsApp{" "}
                <a href="https://wa.me/5511976469685" target="_blank" rel="noreferrer">
                  (11) 97646-9685
                </a>{" "}
                para efetuar o Pix e liberar o envio.
              </p>
            )}
            <p>
              {preview
                ? "Este exemplo não altera a agenda."
                : data.demo
                  ? "Este cadastro é fictício."
                  : "A equipe recebeu os dados desta visita."}
            </p>
            <div className="visitReceipt">
              <CalendarDays />
              <div>
                <b>
                  {full(data.scheduled)} às {time(data.scheduled)}
                </b>
                <small>{sent.group} · Brasília</small>
              </div>
            </div>
            {delivery === "managed" || delivery === "manual" ? (
              <Draft text={sent.text} group={sent.group} mode={mode} />
            ) : (
              <>
                <h3>Vincule o agente no seu computador</h3>
                {sent.pair ? (
                  <>
                    <p>
                      Guarde a chave abaixo. No dia da visita, use-a no agente
                      local, antes do horário marcado. Ela só aparece agora.
                    </p>
                    <CopyText value={sent.pair} />
                  </>
                ) : (
                  <p>O vínculo real fica desativado na demonstração.</p>
                )}
                <p>
                  O envio automático depende do seu agente conectado. O login do
                  site apenas confirma sua identidade.
                </p>
              </>
            )}
            {preview && (
              <button className="secondary" onClick={() => location.reload()}>
                Rever exemplo
              </button>
            )}
          </div>
        ) : !identified ? (
          <div className="visitInner flow visitLogin">
            <div className="visitIcon">
              <Send />
            </div>
            <h1>Confirme seu Telegram</h1>
            <p>
              {data.demo
                ? "Veja como o titular confirma o telefone da reserva antes de preencher o cadastro."
                : "Entre pelo Telegram e autorize a confirmação do telefone usado na reserva."}
            </p>
            <div className="visitPrivacy">
              <ShieldCheck />
              <span>
                <b>Sua conta continua com você</b>
                <small>
                  Este site não pede o código do Telegram nem a senha de duas
                  etapas. O login não autoriza o envio de mensagens.
                </small>
              </span>
            </div>
            {data.configured === false ? (
              <p className="error">
                A equipe ainda precisa configurar o login oficial. Entre em
                contato antes de prosseguir.
              </p>
            ) : (
              <button disabled={busy} className="primary big" onClick={login}>
                <Send />
                {busy
                  ? "Abrindo…"
                  : data.demo
                    ? "Simular identificação"
                    : "Entrar com Telegram"}
              </button>
            )}
            <ErrorText msg={error} />
            <small>
              {data.demo
                ? "O teste não abre o Telegram nem solicita credenciais."
                : "A autenticação acontece em oauth.telegram.org."}
            </small>
          </div>
        ) : (
          <form className="visitInner flow" onSubmit={save}>
            <h1>Dados da visita</h1>
            <div className="visitReceipt">
              <CalendarDays />
              <div>
                <b>
                  {full(data.scheduled)} às {time(data.scheduled)}
                </b>
                <small>
                  Horário de Brasília · Pix de {money(data.price)} confirmado
                </small>
              </div>
            </div>
            <p>
              Cada pagamento reserva uma data. Se o horário estiver incorreto,
              fale com a equipe antes de continuar.
            </p>
            <h3>
              <UserRound />
              Seus dados
            </h3>
            <label>
              Nome completo
              <input
                name="visitor"
                defaultValue={data.name}
                required
                minLength="2"
                maxLength="100"
              />
            </label>
            <div className="pair">
              <label>
                Telegram
                <input readOnly value={phone(data.phone)} />
              </label>
              <label>
                WhatsApp
                <input
                  type="tel"
                  inputMode="tel"
                  name="whatsapp"
                  required
                  minLength="10"
                  maxLength="22"
                  defaultValue={phone(data.phone)}
                />
              </label>
            </div>
            <label>
              Unidade da visita
              <input
                name="unit"
                placeholder="Nome da unidade"
                defaultValue={preview ? "Unidade Central" : ""}
                required
                minLength="2"
                maxLength="100"
              />
            </label>
            <h3>
              <MessageCircle />
              Grupo do Telegram
            </h3>
            <label>
              Nome do grupo
              <input
                name="group"
                defaultValue={data.group_name || ""}
                required
                minLength="2"
                maxLength="100"
              />
            </label>
            <label>
              Tipo de grupo
              <select
                value={mode}
                onChange={(e) => choose(e.target.value)}
                required
              >
                <option value="">Selecione o tipo</option>
                {Object.entries(modes).map(([k, v]) => (
                  <option value={k} key={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            {mode && <p className="visitHint">{explain[mode]}</p>}
            <label>
              Rascunho da mensagem
              <textarea
                name="body"
                rows="3"
                placeholder="Texto que vai para o grupo"
                defaultValue={
                  preview ? "Solicito minha senha de visita, por favor." : ""
                }
                maxLength="1000"
                required
              />
            </label>
            <small>
              Não inclua códigos de acesso, senhas ou dados bancários.
            </small>
            <h3>Como deseja enviar?</h3>
            {[
              ["managed", "Envio automático (recomendado)", "O atendimento faz o login da sua conta e o sistema dispara no gatilho da modalidade escolhida."],
              ["manual", "Pelo meu celular", "Você copia ou compartilha o rascunho e confirma o envio no seu Telegram."],
              ["local", "Com meu agente local", "Envio automático no seu computador. Exige o agente instalado e conectado no dia da visita."],
            ].map(([kind, title, hint]) => (
              <label
                className={
                  "choice consent visitChoice " +
                  (delivery === kind ? "selected" : "")
                }
                key={kind}
              >
                <input
                  type="radio"
                  name="delivery"
                  value={kind}
                  checked={delivery === kind}
                  required
                  onChange={() => method(kind)}
                />
                <span>
                  {kind === "manual" ? (
                    <Smartphone />
                  ) : (
                    <Monitor />
                  )}
                  {title}
                  <small>{hint}</small>
                </span>
              </label>
            ))}
            {["local", "managed"].includes(delivery) && mode === "ok" && (
              <>
                <label>
                  ID numérico da guia no Telegram
                  <input
                    name="guide"
                    required
                    type="number"
                    min="1"
                    max="4503599627370495"
                  />
                </label>
                <label>
                  Texto de liberação (ou use figurinha/imagem da guia)
                  <input
                    name="trigger"
                    defaultValue="OK"
                    required
                    maxLength="96"
                  />
                </label>
                <small>
                  Após o horário, o disparo ocorre com o texto exato acima ou com
                  figurinha/imagem enviada pela guia.
                </small>
              </>
            )}
            <details>
              <summary>Preços e regras da garantia</summary>
              <Rules />
            </details>
            <label className="consent">
              <input type="checkbox" name="consent" required />
              <span>
                Conferi meus dados e autorizo o cadastro desta visita.{" "}
                {delivery === "manual"
                  ? "Eu confirmarei a mensagem no meu Telegram."
                  : "Autorizo o disparo automático da mensagem no grupo indicado."}{" "}
                A devolução depende da posição no grupo.
              </span>
            </label>
            <ErrorText msg={error} />
            <button className="primary big" disabled={busy}>
              <Check />
              {busy
                ? "Salvando…"
                : preview
                  ? "Concluir simulação"
                  : "Finalizar cadastro"}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
