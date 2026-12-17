import React, { useEffect, useState, useRef } from "react";
import { Smartphone, Plus, RefreshCw, Send, Trash2, Users } from "lucide-react";
import { api, Badge, ErrorText, dateKey, time, full, modes, explain } from "./common";

export function AddSession({ done, close }) {
  const [stage, setStage] = useState("phone");
  const [phone, setPhone] = useState("+55");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  const token = useRef("");
  const ended = useRef(false);
  useEffect(() => () => {
    ended.current = true;
    if (token.current) api("telegram-sessions/login/cancel", { token: token.current }).catch(() => {});
  }, []);
  async function submit(e) {
    e.preventDefault();
    fail(""); setBusy(true);
    try {
      const path = stage === "phone" ? "start" : stage;
      const payload = stage === "phone"
        ? {phone: phone.replace(/[\s()-]/g, "")}
        : {token: token.current, [stage === "code" ? "code" : "password"]: value};
      const result = await api("telegram-sessions/login/" + path, payload);
      if (ended.current) {
        if (result.token) api("telegram-sessions/login/cancel", {token: result.token}).catch(() => {});
        return;
      }
      if (result.token) token.current = result.token;
      setValue("");
      if (result.stage === "done") {
        token.current = "";
        done(result.account);
      } else setStage(result.stage);
    } catch (e) { if (!ended.current) fail(e.message); }
    finally { if (!ended.current) setBusy(false); }
  }
  async function restart() {
    setBusy(true); fail("");
    try {
      if (token.current) await api("telegram-sessions/login/cancel", {token: token.current});
      token.current = ""; setValue(""); setStage("phone");
    } catch (e) { fail(e.message); }
    finally { setBusy(false); }
  }
  return <form className="flow" onSubmit={submit}>
    <div className="personal-login-head">
      <span className="personal-icon"><Smartphone /></span>
      <div><b>Conectar minha conta Telegram</b><p>Use apenas uma conta que você controla.</p></div>
    </div>
    <div className="login-steps" aria-label="Etapa de login">
      {["Telefone", "Código", "2FA"].map((label,i) => <span key={label} className={i === ["phone","code","password"].indexOf(stage) ? "current" : ""}>{label}</span>)}
    </div>
    <ErrorText msg={error} />
    {stage === "phone" ? <>
      <label>Número de telefone com DDI
        <input type="tel" autoComplete="tel" required placeholder="+5511999999999" value={phone} onChange={e=>setPhone(e.target.value)} disabled={busy} />
      </label>
      <p className="hint">O Telegram enviará um código de acesso para confirmar sua identidade. Se a conta tiver 2FA, a senha será solicitada depois.</p>
    </> : <>
      <label>{stage === "code" ? "Código de confirmação" : "Senha de verificação em duas etapas (2FA)"}
        <input key={stage} autoFocus required disabled={busy} type={stage === "password" ? "password" : "text"} autoComplete={stage === "code" ? "one-time-code" : "off"} inputMode={stage === "code" ? "numeric" : "text"} maxLength={stage === "code" ? 12 : 128} value={value} onChange={e=>setValue(e.target.value)} />
      </label>
      <p className="hint">{stage === "code" ? "Confira o código recebido no seu Telegram ou por SMS. O fluxo expira em 10 minutos." : "Digite a senha 2FA configurada no Telegram. Não é o código de desbloqueio do aplicativo."}</p>
    </>}
    <button className="primary" disabled={busy} type="submit">{busy ? "Aguarde…" : stage === "phone" ? "Enviar código" : stage === "code" ? "Confirmar código" : "Conectar conta"}</button>
    {stage !== "phone" && <button type="button" className="secondary" disabled={busy} onClick={restart}>Recomeçar login</button>}
    <button type="button" className="ghost" disabled={busy} onClick={close}>Cancelar</button>
  </form>;
}

export function AccountSessions({ version, demo, onAdd, onProgram, onChange }) {
  const [accounts, setAccounts] = useState(null);
  const [error, fail] = useState("");
  const [busy, setBusy] = useState("");
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let live = true;
    api("telegram-sessions").then(r=>{ if(live){setAccounts(r);fail("");} }).catch(e=>live&&fail(e.message));
    return ()=>{live=false;};
  }, [version,reload]);
  async function remove(account) {
    if (!window.confirm("Remover esta sessão do painel e cancelar todas as mensagens pendentes desta conta? Para encerrar a autorização no Telegram, use Configurações > Dispositivos no aplicativo.")) return;
    setBusy(account.id); fail("");
    try {
      await api("telegram-sessions/"+account.id+"/remove", {});
      setReload(x=>x+1); onChange("Sessão removida do painel.");
    } catch(e){fail(e.message);} finally{setBusy("");}
  }
  return <section className="card personal-panel">
    <div className="sectionhead">
      <div><h2>Minhas contas Telegram</h2><p className="hint">Conecte seu número e programe mensagens nos seus grupos.</p></div>
      <button className="secondary" disabled={!!busy} onClick={()=>setReload(x=>x+1)}><RefreshCw/> Atualizar</button>
    </div>
    <ErrorText msg={error} />
    {demo && <p className="quote">A demonstração não permite conectar contas reais.</p>}
    {accounts === null ? <p className="hint">Carregando contas…</p> : accounts.length === 0 ? <div className="personal-empty">
      <span className="personal-icon"><Smartphone /></span>
      <b>Nenhuma conta conectada</b>
      <button className="primary" disabled={demo} onClick={onAdd}><Plus /> Adicionar sessão</button>
    </div> : <div className="personal-accounts">
      {accounts.map(a=><div className="personal-account" key={a.id}>
        <span className="personal-icon"><Smartphone/></span>
        <div className="personal-account-name"><b>{a.name||"Conta Telegram"}</b><small>{a.phone}</small><small>{a.pending} mensagem(ns) pendente(s)</small></div>
        <span className="personal-saved">Sessão salva</span>
        <div className="personal-account-actions">
          <button className="primary" disabled={!!busy} onClick={()=>onProgram(a)}><Send/> Programar mensagem</button>
          <button className="secondary" disabled={!!busy} onClick={()=>remove(a)}><Trash2/> Remover</button>
        </div>
      </div>)}
    </div>}
  </section>;
}

export function ProgramMessage({account, done, close}) {
  const [groups, setGroups] = useState([]);
  const [query, setQuery] = useState("");
  const [selected, select] = useState("");
  const [day, setDay] = useState(dateKey(new Date(Date.now()+5*60000)));
  const [hour, setHour] = useState(time(new Date(Date.now()+5*60000)));
  const [body, setBody] = useState("");
  const [mode, setMode] = useState("clock");
  const [guide, setGuide] = useState("");
  const [trigger, setTrigger] = useState("OK");
  const [busy, setBusy] = useState(true);
  const [error, fail] = useState("");
  const live = useRef(true);
  const route = "telegram-sessions/"+account.id;
  async function load(refresh=false) {
    setBusy(true); fail("");
    try {
      let r = await api(route+"/groups", undefined);
      if (live.current) setGroups(r.groups);
      if (refresh || !r.groups.length) {
        r = await api(route+"/groups/refresh", {});
        if (live.current) setGroups(r.groups);
      }
      if (live.current) select(s=>r.groups.some(g=>g.id===s)?s:"");
    } catch(e){if(live.current)fail(e.message);}
    finally{if(live.current)setBusy(false);}
  }
  useEffect(()=>{live.current=true;load();return()=>{live.current=false;};},[account.id]);
  async function submit(e) {
    e.preventDefault(); fail(""); setBusy(true);
    try {
      await api(route+"/messages", {chat_id:selected,scheduled:day+"T"+hour+":00-03:00",body,mode,
        ...(mode==="ok"?{guide:Number(guide),trigger_text:trigger}:{})});
      done();
    }catch(e){fail(e.message);}finally{setBusy(false);}
  }
  const visible=groups.filter(g=>g.name.toLowerCase().includes(query.toLowerCase()) || g.id===selected);
  return <form className="flow" onSubmit={submit}>
    <div className="personal-login-head"><span className="personal-icon"><Smartphone/></span><div><b>{account.name||"Conta Telegram"}</b><p>{account.phone}</p></div></div>
    <ErrorText msg={error}/>
    <div className="personal-groups-head"><b>Grupo de destino</b><button type="button" className="secondary" disabled={busy} onClick={()=>load(true)}><RefreshCw/> Atualizar grupos</button></div>
    <label>Buscar grupo<input placeholder="Digite o nome do grupo" value={query} onChange={e=>setQuery(e.target.value)}/></label>
    <label>Selecione o grupo
      <select required value={selected} onChange={e=>select(e.target.value)} disabled={busy}>
        <option value="">{busy ? "Consultando Telegram…" : "Escolha um grupo"}</option>
        {visible.map(g=><option key={g.id} value={g.id}>{g.name} ({g.id})</option>)}
      </select>
    </label>
    {!busy&&!groups.length && <p className="hint">Nenhum grupo disponível. Confira sua conta e atualize a lista.</p>}
    <div className="row2">
      <label>Data<input type="date" min={dateKey()} required value={day} onChange={e=>setDay(e.target.value)}/></label>
      <label>Horário (Brasília)<input type="time" required value={hour} onChange={e=>setHour(e.target.value)}/></label>
    </div>
    <label>Modalidade de envio<select value={mode} onChange={e=>setMode(e.target.value)}>{Object.entries(modes).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
    <p className="hint">{explain[mode]}</p>
    {mode==="ok" && <div className="row2">
      <label>ID numérico da guia<input type="text" inputMode="numeric" pattern="[0-9]+" required value={guide} onChange={e=>setGuide(e.target.value)}/></label>
      <label>Texto de autorização<input required maxLength={96} value={trigger} onChange={e=>setTrigger(e.target.value)}/></label>
    </div>}
    <label>Mensagem<textarea required maxLength={1000} rows={4} placeholder="Digite a mensagem que será enviada" value={body} onChange={e=>setBody(e.target.value)}/></label>
    <p className="hint">O envio é realizado pelo worker, mesmo com o painel fechado.</p>
    <div className="actions"><button type="button" className="secondary" onClick={close} disabled={busy}>Cancelar</button><button type="submit" className="primary" disabled={busy||!selected||!body.trim()}><Send/> Agendar envio</button></div>
  </form>;
}

export function PersonalMessages({version,onChange}) {
  const [rows,setRows]=useState(null);
  const [err,fail]=useState("");
  const [busy,setBusy]=useState("");
  useEffect(()=>{
    let active=true;
    const get=()=>api("personal-messages").then(r=>{if(active){setRows(r);fail("");}}).catch(e=>active&&fail(e.message));
    get(); const interval=setInterval(get,15000);
    return()=>{active=false;clearInterval(interval);};
  },[version]);
  async function cancel(r) {
    if(!window.confirm("Cancelar esta mensagem programada?"))return;
    setBusy(r.id);fail("");
    try{await api("personal-messages/"+r.id+"/cancel",{});onChange("Mensagem cancelada.");}
    catch(e){fail(e.message);}finally{setBusy("");}
  }
  return <section className="card personal-panel">
    <div className="sectionhead"><div><h2>Mensagens das minhas contas</h2><p className="hint">Envios pessoais, sem vínculo com clientes ou pagamentos.</p></div></div>
    <ErrorText msg={err}/>
    {rows===null?<p className="hint">Carregando mensagens…</p>:!rows.length?<p className="hint">Nenhuma mensagem pessoal programada.</p>:<div className="personal-accounts">{rows.map(r=><article key={r.id} className="personal-message">
      <div className="personal-message-top"><b><Users size={16}/> {r.group_name}</b><Badge state={r.state}/></div>
      <small>{r.name||r.phone} · {r.phone} · {full(r.scheduled)} às {time(r.scheduled)} · {modes[r.mode]}</small>
      <p className="wrap">{r.body}</p>
      {r.reason && <small>Resultado: {({session:"Sessão inválida",permission:"Grupo indisponível",late:"Horário expirado",no_trigger:"Gatilho não recebido",network:"Falha ou confirmação de rede pendente",telegram_denied:"Envio recusado pelo Telegram",flood_wait:"Limite do Telegram"})[r.reason]||r.reason}</small>}
      {r.state==="linked"&&<button className="secondary" disabled={!!busy} onClick={()=>cancel(r)}>Cancelar envio</button>}
    </article>)}</div>}
  </section>;
}
