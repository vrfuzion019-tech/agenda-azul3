import React, { useEffect, useRef, useState } from "react";
import {
  X,
  ChevronRight,
  ChevronLeft,
  Copy,
  Check,
  Send,
  Clock3,
  LockKeyhole,
  MessageCircle,
} from "lucide-react";
export const zone = "America/Sao_Paulo";
export function dateKey(d = new Date()) {
  return new Date(new Date(d).getTime() - 10800000).toISOString().slice(0, 10);
}
export const noon = (d) => new Date(d + "T12:00:00-03:00");
export const plus = (d, n) => dateKey(+noon(d) + n * 86400000);
export const fmt = (d, opts) =>
  new Intl.DateTimeFormat("pt-BR", { timeZone: zone, ...opts }).format(
    new Date(d),
  );
export const time = (d) => fmt(d, { hour: "2-digit", minute: "2-digit" });
export const short = (d) => fmt(d, { day: "2-digit", month: "2-digit" });
export const full = (d) =>
  fmt(d, { day: "2-digit", month: "long", year: "numeric" });
export const money = (v, short = false) =>
  (v / 100).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
    minimumFractionDigits: short && v % 100 === 0 ? 0 : 2,
  });
export const phone = (v) =>
  v?.replace(/^\+55(\d\d)(\d{4,5})(\d{4})$/, "($1) $2-$3");
export const title = (t) => t[0].toUpperCase() + t.slice(1);
export const modes = {
  clock: "Aberto sem OK",
  ok: "Aberto com OK",
  closed: "Fechado",
};
export const explain = {
  clock:
    "O grupo fica aberto para rascunhos e permanece aberto. O disparo ocorre no horário exato programado, sem precisar de autorização.",
  ok: "O grupo fica aberto para rascunhos. Após o horário, o disparo só ocorre quando a guia enviar o sinal de autorização (texto configurado, figurinha ou imagem).",
  closed:
    "O grupo abre para rascunhos, fecha antes do horário e reabre no momento do envio. O disparo ocorre na reabertura da permissão — não na abertura inicial nem em mensagens de OK com o grupo fechado.",
};
export const modeIcons = {
  closed: LockKeyhole,
  ok: MessageCircle,
  clock: Clock3,
};
export const states = {
  unpaid: ["Aguardando Pix", "orange"],
  form: ["Cadastro", "orange"],
  ready: ["Vínculo pendente", "orange"],
  manual: ["Pelo cliente", "purple"],
  linked: ["Agendado", "blue"],
  sending: ["Enviando", "blue"],
  sent: ["Enviado", "green"],
  expired: ["Expirado", "gray"],
  cancelled: ["Cancelado", "gray"],
  uncertain: ["Conferir", "orange"],
  failed: ["Falha", "red"],
  online: ["Online", "green"],
  offline: ["Offline", "gray"],
  pending: ["Pendente", "orange"],
  refund: ["A devolver", "orange"],
  paid: ["Pago", "green"],
  returned: ["Devolvido", "purple"],
  programadas: ["Programadas", "blue"],
};
export async function api(route, payload) {
  const r = await fetch("/api/" + route, {
    method: payload ? "POST" : "GET",
    headers: { "Content-Type": "application/json", "X-Azul": "1" },
    body: payload ? JSON.stringify(payload) : undefined,
  });
  const data = await r
    .json()
    .catch(() => ({ detail: "Serviço indisponível." }));
  if (!r.ok) {
    if (r.status === 401) window.dispatchEvent(new Event("auth"));
    throw Error(data.detail || "Falha de conexão.");
  }
  return data;
}
export function Logo() {
  return (
    <div className="logo">
      <img src="/marca.svg" alt="" />
      Agenda<span>Azul</span>
    </div>
  );
}
export function Avatar({ name }) {
  let words = name.trim().split(/\s+/);
  const color = ["blue", "purple", "orange", "teal", "pink", "indigo"][
    [...name].reduce((n, c) => n + c.charCodeAt(0), 0) % 6
  ];
  return (
    <span className={"avatar " + color}>
      {(words[0][0] + (words.length > 1 ? words.at(-1)[0] : "")).toUpperCase()}
    </span>
  );
}
export function Person({ row }) {
  return (
    <span className="person">
      <Avatar name={row.name} />
      <span>
        <strong>{row.name}</strong>
        <small>{phone(row.phone)}</small>
      </span>
    </span>
  );
}
export function Badge({ state }) {
  const [label, color] = states[state];
  return (
    <span className={"badge " + color}>
      <i />
      {label}
    </span>
  );
}
export function Pager({ page, setPage, n }) {
  return n < 50 && !page ? null : (
    <div className="pager">
      <button
        className="icon"
        aria-label="Anterior"
        disabled={!page}
        onClick={() => setPage(page - 1)}
      >
        <ChevronLeft />
      </button>
      Página {page + 1}
      <button
        className="icon"
        aria-label="Próxima"
        disabled={n < 50}
        onClick={() => setPage(page + 1)}
      >
        <ChevronRight />
      </button>
    </div>
  );
}
export function Modal({ children, title, onClose }) {
  const ref = useRef();
  useEffect(() => {
    const d = ref.current;
    d.showModal();
    document.body.classList.add("locked");
    return () => {
      d.close();
      document.body.classList.remove("locked");
    };
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={onClose}
      onMouseDown={(e) => {
        if (
          e.target === ref.current &&
          e.clientX < ref.current.getBoundingClientRect().left
        )
          onClose();
      }}
    >
      <div className="modalhead">
        <h2>{title}</h2>
        <button
          type="button"
          aria-label="Fechar"
          className="icon"
          onClick={onClose}
        >
          <X />
        </button>
      </div>
      <div className="modalbody">{children}</div>
    </dialog>
  );
}
export function CopyText({ value }) {
  const [copied, set] = useState(false);
  const ref = useRef();
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
    } catch {
      ref.current.select();
      if (!document.execCommand("copy")) return;
    }
    set(true);
    setTimeout(() => set(false), 2200);
  }
  return (
    <div className="copy">
      <input
        readOnly
        ref={ref}
        onClick={(e) => e.target.select()}
        value={value}
      />
      <button type="button" className="primary" onClick={copy}>
        {copied ? <Check /> : <Copy />}
        {copied ? "Copiado" : "Copiar"}
      </button>
    </div>
  );
}
export function Empty({ text = "Nenhum agendamento encontrado." }) {
  return (
    <div className="empty">
      <Send size={24} />
      <p>{text}</p>
    </div>
  );
}
export function ErrorText({ msg }) {
  return msg ? (
    <p className="error" role="alert">
      {msg}
    </p>
  ) : null;
}
export function Rules() {
  return (
    <div className="flow rules">
      <section className="card">
        <h2>Valor por serviço</h2>
        <p>
          Pagamento único via Pix. A reserva é confirmada após a conferência do
          pagamento.
        </p>
        {[
          "Antes do dia da visita",
          "No dia, até as 15h",
          "No dia, após as 15h",
        ].map((s, i) => (
          <div className="line" key={s}>
            <span>{s}</span>
            <b>{money([6000, 7000, 7500][i])}</b>
          </div>
        ))}
        <small>
          O preço é definido na solicitação, pelo horário de Brasília.
        </small>
      </section>
      <section className="card">
        <h2>Garantia de devolução</h2>
        <p>
          Vale a posição no grupo do Telegram. A posição no caderno da guia não
          entra no cálculo. Não há garantia de uma posição específica.
        </p>
        {["1ª a 32ª", "33ª a 37ª", "38ª em diante"].map((s, i) => (
          <div className="line" key={s}>
            <span>{s}</span>
            <b>{["Sem devolução", "50% do valor", "100% do valor"][i]}</b>
          </div>
        ))}
      </section>
      <section className="card wide">
        <h2>Tipos de grupo</h2>
        {Object.entries(modes).map(([m, label]) => {
          const Icon = modeIcons[m];
          return (
            <div className="mode" key={m}>
              <Icon />
              <div>
                <strong>{label}</strong>
                <p>{explain[m]}</p>
              </div>
            </div>
          );
        })}
        <small>
          Para abertura ou OK, o agente aguarda até 10 minutos. Cada serviço
          permite um envio.
        </small>
      </section>
    </div>
  );
}
