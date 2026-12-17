import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  Bell,
  BookOpen,
  CalendarDays,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock3,
  CloudDownload,
  Coins,
  Download,
  FileCheck2,
  LayoutDashboard,
  LogOut,
  Menu,
  Plus,
  Radio,
  RefreshCw,
  Search,
  Send,
  Smartphone,
  Timer,
  Users,
  Wallet,
  CalendarClock,
} from "lucide-react";
import {
  api,
  Badge,
  dateKey,
  Empty,
  ErrorText,
  fmt,
  full,
  Logo,
  Modal,
  modes,
  money,
  noon,
  Pager,
  Person,
  phone,
  plus,
  Rules,
  short,
  states,
  time,
  title,
} from "./common";
import { ClientForm, Details, Login, New } from "./forms";
import { AddSession, AccountSessions, ProgramMessage, PersonalMessages } from "./personal";
import "@fontsource-variable/inter/index.css";
import "./style.css";

const tabs = [
  ["Visão geral", LayoutDashboard],
  ["Agendamentos", CalendarDays],
  ["Programadas", CalendarClock],
  ["Clientes", Users],
  ["Sessões", Smartphone],
  ["Financeiro", Wallet],
  ["Regras do serviço", BookOpen],
];
function Spark({ vals, id }) {
  const max = Math.max(...vals, 1),
    min = Math.min(...vals) * 0.85;
  const points = vals.map((v, i) => [
    (i * 100) / (vals.length - 1),
    35 - (30 * (v - min)) / (max - min),
  ]);
  const d = points.reduce((s, [x, y], i) => {
    if (!i) return "M0 " + y;
    const [u, v] = points[i - 1],
      m = (x + u) / 2;
    return s + " C " + m + " " + v + " " + m + " " + y + " " + x + " " + y;
  }, "");
  return (
    <svg
      className="spark"
      viewBox="-2 0 105 44"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".23" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={d + " V44 H0 Z"} fill={"url(#" + id + ")"} />
      <path
        d={d}
        fill="none"
        stroke="currentColor"
        strokeWidth="2.5"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}
function Stats({ data, day, jump, finance }) {
  const stats = finance
    ? [
        ["Recebido", Wallet, "revenue", "blue", "paid"],
        ["A receber", Clock3, "unpaid", "orange", "unpaid"],
        ["A devolver", Coins, "due", "purple", "refund"],
        ["Devolvido", FileCheck2, "returned", "green", "returned"],
      ]
    : [
        ["Agendamentos", CalendarDays, "total", "blue", ""],
        ["Disparos feitos", Send, "sent", "green", "sent"],
        ["Pix pendentes", Clock3, "waiting", "orange", "unpaid"],
        ["Recebido", Wallet, "revenue", "purple", "paid"],
      ];
  return (
    <div className="stats">
      {stats.map(([label, Icon, key, color, status], index) => {
        const v = data.totals[key],
          series = Array.from(
            { length: 9 },
            (_, i) =>
              data.daily.find((d) => d.day === plus(day, i - 8))?.[key] || 0,
          );
        return (
          <button
            key={key}
            className={"card metric " + color}
            onClick={() => jump(finance || index === 3 ? 5 : 1, status)}
            title={label + (finance ? "" : " · Gráfico dos últimos 9 dias")}
          >
            <div>
              <span className="tile">
                <Icon />
              </span>
              {label}
            </div>
            <div>
              <strong>{finance || index === 3 ? money(v, true) : v}</strong>
              {!finance && <Spark vals={series} id={"spark" + key} />}
            </div>
          </button>
        );
      })}
    </div>
  );
}
function AgendaWeek({ data, day, change }) {
  const begin = plus(day, -((noon(day).getUTCDay() + 6) % 7));
  return (
    <div className="week">
      <button
        aria-label="Semana anterior"
        onClick={() => change(plus(day, -7))}
      >
        <ChevronLeft />
      </button>
      {Array.from({ length: 7 }, (_, i) => {
        const k = plus(begin, i),
          d = noon(k);
        return (
          <button
            aria-label={full(d)}
            aria-pressed={k === day}
            key={k}
            className={
              (k === day ? "selected " : "") +
              (data.daily.find((item) => item.day === k)?.total ? "has" : "")
            }
            onClick={() => change(k)}
          >
            <span>{fmt(d, { weekday: "short" }).replace(".", "")}</span>
            <b>{k.slice(-2)}</b>
            <i />
          </button>
        );
      })}
      <button aria-label="Próxima semana" onClick={() => change(plus(day, 7))}>
        <ChevronRight />
      </button>
    </div>
  );
}
function Next({ row, open, serverNow }) {
  const [now, tick] = useState(+new Date(serverNow));
  useEffect(() => {
    const start = Date.now();
    tick(+new Date(serverNow));
    let t = setInterval(
      () => tick(+new Date(serverNow) + (Date.now() - start)),
      1000,
    );
    return () => clearInterval(t);
  }, [serverNow]);
  const seconds = row
    ? Math.max(0, Math.ceil((+new Date(row.scheduled) - now) / 1000))
    : 0;
  const digits = (n) => String(n).padStart(2, "0");
  return (
    <button className="next" disabled={!row} onClick={() => open(row)}>
      <div className="nexttitle">
        <Radio />
        Próximo disparo
      </div>
      {row ? (
        <>
          <div className="nexttime">
            {time(row.scheduled)}
            <span>
              {dateKey(row.scheduled) === dateKey(now)
                ? "BRT"
                : short(row.scheduled)}
            </span>
          </div>
          <strong>{row.name}</strong>
          <div className="nextgroup">{row.group_name}</div>
          <div className="countdown">
            <Timer />{" "}
            {seconds > 0
              ? "Em " +
                [
                  Math.floor(seconds / 3600),
                  Math.floor(seconds / 60) % 60,
                  seconds % 60,
                ]
                  .map(digits)
                  .join(":")
              : "No horário"}
          </div>
        </>
      ) : (
        <div className="no-next">
          Nenhum disparo
          <br />
          programado
        </div>
      )}
    </button>
  );
}
const cases = [
  ["online", "Online", "#19bd90"],
  ["pending", "Pendentes", "#ffae38"],
  ["offline", "Offline", "#d8dfed"],
];
function Sessions({ data, jump }) {
  const total = Object.values(data.counts).reduce((a, b) => a + b, 0);
  let offset = 0;
  return (
    <section className="card sessions">
      <div className="sectionhead">
        <h2>Sessões Telegram</h2>
        <span className="tg">
          <Send />
        </span>
      </div>
      <div className="sessionchart">
        <div className="donut">
          <svg viewBox="0 0 120 120">
            {!total && (
              <circle
                cx="60"
                cy="60"
                r="51"
                stroke="#edf1f7"
                strokeWidth="12"
                fill="none"
              />
            )}
            {cases.map(([id, name, color]) => {
              const count = data.counts[id],
                percentage = total ? (100 * count) / total : 0,
                at = offset;
              offset += percentage;
              return (
                <circle
                  key={id}
                  cx="60"
                  cy="60"
                  r="51"
                  transform="rotate(-90 60 60)"
                  fill="none"
                  stroke={color}
                  strokeWidth="12"
                  pathLength="100"
                  strokeDasharray={
                    Math.max(0, percentage - Math.min(0.9, percentage * 0.16)) +
                    " 100"
                  }
                  strokeDashoffset={-at}
                />
              );
            })}
          </svg>
          <div>
            <b>{total}</b>
            <small>Total</small>
          </div>
        </div>
        <div className="legend">
          {cases.map(([id, name, color]) => (
            <button key={id} onClick={() => jump(4, id, true)}>
              <i style={{ background: color }} />
              {name}
              <b>{data.counts[id]}</b>
            </button>
          ))}
        </div>
      </div>
      <button className="link widebutton" onClick={() => jump(4, "", true)}>
        Gerenciar sessões <ArrowRight />
      </button>
    </section>
  );
}
function Table({ page, rows, open, period }) {
  let client = page === 3,
    financial = page === 5,
    sessions = page === 4,
    programadas = page === 2;
  const heads = client
    ? ["Cliente", "Serviços", "Última visita", ""]
    : [
        "Horário",
        "Cliente",
        financial ? "Valor" : sessions ? "Último sinal" : "Grupo",
        financial ? "Pagamento" : sessions ? "Conexão" : "Status",
        "",
      ];
  return !rows.length ? (
    <Empty
      text={
        client
          ? "Nenhum cliente encontrado."
          : sessions
            ? "Nenhuma sessão neste período."
            : undefined
      }
    />
  ) : (
    <div
      className={
        "listing " +
        (client ? "customers" : "") +
        (page === 0 ? " compact" : "")
      }
    >
      <div className="thead">
        {heads.map((h) => (
          <span key={h}>{h}</span>
        ))}
      </div>
      {rows.map((r) => {
        const status = financial
          ? r.returned
            ? "returned"
            : r.refund
              ? "refund"
              : r.paid
                ? "paid"
                : r.state === "cancelled" || r.state === "expired"
                  ? r.state
                  : "unpaid"
          : sessions
            ? r.state === "linked"
              ? r.online
                ? "online"
                : "offline"
              : "pending"
            : r.delivery === "manual" && r.state === "ready"
              ? "manual"
              : r.state;
        return (
          <button className="trow" key={r.id} onClick={() => open(r)}>
            {!client && (
              <span className="slot">
                <strong>{time(r.scheduled)}</strong>
                {period && <small>{short(r.scheduled)}</small>}
              </span>
            )}
            <Person row={r} />
            {client ? (
              <>
                <span>
                  {r.total} serviço{r.total === 1 ? "" : "s"}
                </span>
                <span>{r.last ? full(r.last) : "Sem visitas"}</span>
              </>
            ) : (
              <>
                <span className="extra">
                  {financial ? (
                    <>
                      <strong>{money(r.price)}</strong>
                      <small>
                        {r.refund
                          ? money(r.refund) + " de devolução"
                          : "Serviço avulso"}
                      </small>
                    </>
                  ) : sessions ? (
                    <>
                      <strong>{r.pulse ? time(r.pulse) : "Sem sinal"}</strong>
                      <small>{r.group_name || "A definir"}</small>
                    </>
                  ) : (
                    <>
                      <strong>{r.group_name || "A definir"}</strong>
                      <small>{modes[r.mode] || "Aguardando dados"}</small>
                    </>
                  )}
                </span>
                <span className="state">
                  <Badge state={status} />
                </span>
              </>
            )}
            <ChevronRight />
          </button>
        );
      })}
    </div>
  );
}
function Filters({
  page,
  start,
  end,
  setStart,
  setEnd,
  q,
  setQ,
  status,
  setStatus,
}) {
  const opts =
    page === 4
      ? ["online", "pending", "offline"]
      : page === 5
        ? ["paid", "unpaid", "refund", "returned"]
        : page === 2
          ? ["ready", "linked", "sending"]
          : [
              "unpaid",
              "form",
              "ready",
              "manual",
              "linked",
              "sending",
              "sent",
              "uncertain",
              "failed",
              "cancelled",
              "expired",
            ];
  return (
    <div className="filters">
      <div className="search">
        <Search />
        <input
          aria-label="Pesquisar"
          value={q}
          placeholder={
            page === 3 ? "Buscar cliente" : "Buscar cliente ou grupo"
          }
          onChange={(e) => setQ(e.target.value)}
        />
      </div>
      {page !== 3 && (
        <>
          <label>
            De
            <input
              aria-label="Data inicial"
              type="date"
              value={start}
              onChange={(e) => {
                const d = e.target.value;
                if (d) {
                  setStart(d);
                  if (d > end) setEnd(d);
                }
              }}
            />
          </label>
          <label>
            Até
            <input
              aria-label="Data final"
              type="date"
              value={end}
              min={start}
              onChange={(e) => {
                if (e.target.value) setEnd(e.target.value);
              }}
            />
          </label>
          <select
            aria-label="Filtrar por status"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="">Todos os status</option>
            {opts.map((s) => (
              <option key={s} value={s}>
                {states[s][0]}
              </option>
            ))}
          </select>
        </>
      )}
    </div>
  );
}
function Dashboard() {
  const [page, setPage] = useState(0),
    [menu, showMenu] = useState(false),
    [modal, dialog] = useState(null);
  const [data, load] = useState(null),
    [customers, people] = useState([]),
    [toast, tell] = useState(""),
    [error, fail] = useState(""),
    [login, auth] = useState(false),
    [version, refresh] = useState(0);
  const [day, setDay] = useState(dateKey()),
    [end, setEnd] = useState(day),
    [q, setQ] = useState(""),
    [status, setStatus] = useState(""),
    [offset, skip] = useState(0);
  const today = data?.today || dateKey(),
    picker = useRef(null);
  const home = page === 0,
    period = day !== end && !home;
  function go(p, s = "", all = false) {
    setPage(p);
    showMenu(false);
    setQ("");
    skip(0);
    setStatus(s);
    dialog(null);
    window.scrollTo(0, 0);
    if (p === 0) {
      setDay(today);
      setEnd(today);
    } else if (p === 2) {
      // Programadas: próximos 30 dias, status programadas
      setDay(today);
      setEnd(plus(today, 30));
      if (!s) setStatus("programadas");
    } else if (p === 4 || all) {
      setDay(today);
      setEnd(plus(today, 365));
    } else if (page !== p || home) setEnd(day);
  }
  useEffect(() => {
    function blocked() {
      auth(true);
      dialog(null);
      load(null);
    }
    window.addEventListener("auth", blocked);
    return () => window.removeEventListener("auth", blocked);
  }, []);
  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => tell(""), 3300);
      return () => clearTimeout(t);
    }
  }, [toast]);
  useEffect(() => {
    skip(0);
  }, [q, status, day, end]);
  useEffect(() => {
    if (login) return;
    let active = true;
    async function get() {
      try {
        const parameters = new URLSearchParams({
          start: day,
          end: home ? day : end,
          q,
          upcoming_first: home && today === day,
          status:
            page === 4 && !status
              ? "sessions"
              : page === 2 && !status
                ? "programadas"
                : status,
          offset: offset * 50,
        });
        const [result, list] = await Promise.all([
          api("panel?" + parameters),
          page === 3 ? api("customers?" + parameters) : Promise.resolve([]),
        ]);
        if (active) {
          load(result);
          people(list);
          fail("");
        }
      } catch (e) {
        if (active) fail(e.message);
      }
    }
    const t = setTimeout(get, q ? 200 : 0),
      interval = setInterval(get, 15000);
    return () => {
      active = false;
      clearTimeout(t);
      clearInterval(interval);
    };
  }, [page, day, end, q, status, offset, login, version]);
  function change(d) {
    setDay(d);
    setEnd(d);
    skip(0);
  }
  function changed(msg) {
    refresh((x) => x + 1);
    tell(msg);
  }
  function open(r) {
    dialog(
      page === 3 ? { type: "person", row: r } : { type: "details", id: r.id },
    );
  }
  function created(r) {
    if (r.person) {
      dialog(null);
      setQ("");
      changed("Cliente cadastrado.");
      return;
    }
    go(1);
    change(r.day);
    dialog({ type: "details", id: r.id, key: r.key });
    changed("Agendamento criado.");
  }
  if (login)
    return (
      <Login
        onSuccess={() => {
          auth(false);
          fail("");
          go(0);
        }}
      />
    );
  if (!data)
    return (
      <div className="loading">
        <Logo />
        {error ? (
          <>
            <ErrorText msg={error} />
            <button className="secondary" onClick={() => refresh((x) => x + 1)}>
              Tentar novamente
            </button>
          </>
        ) : (
          <span />
        )}
      </div>
    );
  const rows = page === 3 ? customers : data.rows;
  const ordered =
    home && day === today
      ? [...rows].sort(
          (a, b) =>
            Number(new Date(a.scheduled) < new Date(data.now)) -
            Number(new Date(b.scheduled) < new Date(data.now)),
        )
      : rows;
  const close = () => dialog(null);
  const alerts = [
    ["Pix para conferir", data.totals.waiting, 5, "unpaid", Wallet],
    ["Sessões pendentes", data.counts.pending, 4, "pending", Clock3],
    ["Sessões offline", data.counts.offline, 4, "offline", Smartphone],
    ["Devoluções em aberto", money(data.totals.due), 5, "refund", Coins],
  ];
  const modalNames = {
    new: "Novo agendamento",
    add: "Novo cliente",
    details: "Dados do agendamento",
    person: "Dados do cliente",
    alerts: "Central de avisos",
    profile: "Administração",
    help: "Como usar o painel",
    telegram: "Adicionar sessão",
    personalProgram: "Programar mensagem",
  };
  return (
    <div className="shell">
      {menu && (
        <button
          aria-label="Fechar menu"
          className="scrim"
          onClick={() => showMenu(false)}
        />
      )}
      <aside className={menu ? "visible" : ""}>
        <button
          className="brand"
          aria-label="Página inicial"
          onClick={() => go(0)}
        >
          <Logo />
        </button>
        <nav>
          <small>Principal</small>
          {tabs.map(([label, Icon], i) => (
            <React.Fragment key={i}>
              {i === 5 && <small>Gestão</small>}
              <button
                className={page === i ? "active" : ""}
                onClick={() => go(i)}
              >
                <Icon />
                {label}
              </button>
            </React.Fragment>
          ))}
        </nav>
        <div className="sidebottom">
          {data.demo && (
            <div className="demobox">
              <span>
                <span className="dot" />
                Demonstração
              </span>
              <small>Dados fictícios • Telegram inativo</small>
              {data.package && (
                <a href="/projeto.zip" download>
                  <Download />
                  Baixar projeto
                </a>
              )}
            </div>
          )}
          <button className="user" onClick={() => dialog({ type: "profile" })}>
            <span className="avatar blue">AD</span>
            <span>
              <strong>Administrador</strong>
              <small>Minha conta</small>
            </span>
            <ChevronDown />
          </button>
        </div>
      </aside>
      <main className="main">
        <header>
          <button
            className="menu icon"
            aria-label="Menu"
            onClick={() => showMenu(true)}
          >
            <Menu />
          </button>
          <div className="headerdate">
            <CalendarDays />
            {title(
              fmt(noon(today), {
                weekday: "long",
                day: "numeric",
                month: "long",
                year: "numeric",
              }),
            )}
          </div>
          <div className="mobilelogo">
            <Logo />
          </div>
          <div className="headeractions">
            {data.demo && (
              <button
                className="mobile-demo"
                onClick={() => dialog({ type: "profile" })}
              >
                Demo
              </button>
            )}
            <span className={"healthy " + (error ? "bad" : "")}>
              <i />
              {error ? "Sem conexão" : "Sistema online"}
            </span>
            <span className="divider" />
            <button
              className="icon bell"
              aria-label="Avisos"
              onClick={() => dialog({ type: "alerts" })}
            >
              <Bell />
              {data.counts.offline + data.counts.pending + data.totals.waiting >
                0 && <i />}
            </button>
          </div>
        </header>
        <div className="content">
          <div className="titlebar">
            <div>
              <h1>{tabs[page][0]}</h1>
              <p>
                {
                  [
                    "Acompanhe os agendamentos e disparos do dia.",
                    "Organize as reservas e acompanhe cada envio.",
                    "Mensagens programadas e prontas para envio.",
                    "Consulte o cadastro e agende novas visitas.",
                    "Acompanhe a conexão das contas do Telegram.",
                    "Confira os pagamentos e as devoluções por data de visita.",
                    "Consulte os valores, garantias e condições de envio.",
                  ][page]
                }
              </p>
            </div>
            <div className="mainbuttons">
              {home && data.demo && (
                <a className="secondary visitLaunch" href="#cadastro/exemplo">
                  <Smartphone />
                  Visão do cliente
                </a>
              )}
              {home && (
                <button
                  className="secondary datepick"
                  onClick={() => picker.current?.showPicker?.()}
                >
                  <CalendarDays />
                  {day === today ? "Hoje" : short(noon(day))}
                  <ChevronDown />
                  <input
                    ref={picker}
                    aria-label="Escolher dia"
                    type="date"
                    value={day}
                    onChange={(e) => e.target.value && change(e.target.value)}
                  />
                </button>
              )}
              {(page < 2 || page === 3) && (
                <button
                  className="primary new"
                  onClick={() => dialog({ type: page === 3 ? "add" : "new" })}
                >
                  <Plus />
                  Novo {page === 3 ? "cliente" : "agendamento"}
                </button>
              )}
              {page === 4 && (
                <button className="primary new" disabled={data.demo} onClick={() => dialog({type:"telegram"})}>
                  <Plus /> Adicionar sessão
                </button>
              )}
            </div>
          </div>
          <ErrorText msg={error} />
          {(home || page === 5) && (
            <Stats data={data} day={day} jump={go} finance={page === 5} />
          )}
          {page === 4 && <AccountSessions version={version} demo={data.demo}
              onAdd={()=>dialog({type:"telegram"})} onProgram={account=>dialog({type:"personalProgram",account})} onChange={changed}/>}
          {(page === 2 || page === 4) && <PersonalMessages version={version} onChange={changed}/>}
          {home ? (
            <div className="overview">
              <section className="card agenda">
                <div className="sectionhead">
                  <h2>
                    {day === today
                      ? "Agenda do dia"
                      : "Agenda de " + short(noon(day))}{" "}
                    <span className="number">{data.totals.total}</span>
                  </h2>
                  <button className="link" onClick={() => go(1)}>
                    Ver todos <ArrowRight />
                  </button>
                </div>
                <AgendaWeek day={day} change={change} data={data} />
                <Table page={0} rows={ordered.slice(0, 7)} open={open} />
                {ordered.length > 7 && (
                  <button className="link widebutton" onClick={() => go(1)}>
                    Ver agenda completa <ArrowRight />
                  </button>
                )}
              </section>
              <div className="siderail">
                <Next row={data.upcoming} open={open} serverNow={data.now} />
                <Sessions data={data} jump={go} />
              </div>
            </div>
          ) : page === 6 ? (
            <Rules />
          ) : (
            <section className="card results">
              {page===4 && <div className="sectionhead"><h2>Sessões de agendamentos de clientes</h2></div>}
              {page===2 && <div className="sectionhead"><h2>Agendamentos de clientes</h2></div>}
              <Filters
                {...{
                  page,
                  start: day,
                  end,
                  setStart: setDay,
                  setEnd,
                  q,
                  setQ,
                  status,
                  setStatus,
                }}
              />
              <Table page={page} rows={rows} open={open} period={period} />
              <Pager n={rows.length} page={offset} setPage={skip} />
            </section>
          )}
        </div>
      </main>
      <div className="mobiletabs">
        {tabs.slice(0, 5).map(([label, Icon], i) => (
          <button
            key={i}
            className={page === i ? "active" : ""}
            onClick={() => go(i)}
          >
            <Icon />
            {["Início", "Agenda", "Program.", "Clientes", "Sessões"][i]}
          </button>
        ))}
      </div>
      {modal && (
        <Modal title={modalNames[modal.type]} onClose={close}>
          {modal.type === "telegram" && <AddSession close={close} done={account=>{
            changed("Conta Telegram conectada.");
            dialog({type:"personalProgram",account});
          }}/>}
          {modal.type === "personalProgram" && <ProgramMessage account={modal.account} close={close} done={()=>{
            close(); changed("Mensagem programada com sucesso.");
          }}/>}
          {["new", "add"].includes(modal.type) && (
            <New
              day={day}
              initial={modal.person}
              stamp={data.now}
              personOnly={modal.type === "add"}
              done={created}
            />
          )}
          {modal.type === "details" && (
            <Details
              id={modal.id}
              formKey={modal.key}
              onChange={changed}
              close={close}
            />
          )}
          {modal.type === "person" && (
            <div className="flow">
              <Person row={modal.row} />
              <p>{modal.row.total} serviço(s) cadastrado(s)</p>
              <button
                className="primary"
                onClick={() => dialog({ type: "new", person: modal.row })}
              >
                <Plus />
                Novo agendamento
              </button>
              <button
                className="secondary"
                onClick={() => {
                  go(1);
                  setDay(plus(today, -180));
                  setEnd(plus(today, 185));
                  setQ(modal.row.phone);
                }}
              >
                Ver agendamentos do ano
              </button>
            </div>
          )}
          {modal.type === "alerts" && (
            <div className="flow">
              <p>Pagamentos do período selecionado e conexões do Telegram.</p>
              {alerts.map(([label, value, p, s, Icon]) => (
                <button key={label} className="alert" onClick={() => go(p, s)}>
                  <Icon />
                  {label}
                  <b>{value}</b>
                  <ChevronRight />
                </button>
              ))}
            </div>
          )}
          {modal.type === "profile" && (
            <div className="flow">
              <p>Perfil de administrador · Horário de Brasília</p>
              {data.demo && (
                <p className="quote">
                  Demonstração com dados fictícios. Não use informações reais.
                </p>
              )}
              <button className="secondary" onClick={() => go(6)}>
                Regras do serviço
              </button>
              {data.package && (
                <a className="primary" href="/projeto.zip" download>
                  <CloudDownload />
                  Baixar código-fonte
                </a>
              )}
              {!data.demo && (
                <button
                  className="secondary"
                  onClick={async () => {
                    await api("logout", {});
                    auth(true);
                    load(null);
                    close();
                  }}
                >
                  <LogOut />
                  Sair do painel
                </button>
              )}
            </div>
          )}
        </Modal>
      )}
      {toast && (
        <div role="status" className="toast">
          <Check />
          {toast}
        </div>
      )}
    </div>
  );
}
window.addEventListener("hashchange", () => location.reload());
const match = location.hash.match(/^#cadastro\/(.+)$/);
createRoot(document.querySelector("#root")).render(
  match ? <ClientForm token={match[1]} /> : <Dashboard />,
);
