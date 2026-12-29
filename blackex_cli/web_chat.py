"""Interface web do Blacktex — chat acessivel (WCAG 2.1 AA), zero dependencias.

`blackex web` inicia ESTE servidor (stdlib puro, http.server ThreadingHTTPServer,
nada de node/react/build) e abre o navegador padrao do dispositivo.

- Chat com o agente: cada mensagem roda o blackex real (-z + --resume latest,
  o encadeamento oficial do CLI) e devolve a resposta final.
- Abas: Conversa | Historico | Configuracoes (modelo/provedor, Proton VPN,
  mitmproxy) — teclado e leitor de tela de ponta a ponta.
- Multissistema: so Python stdlib + o proprio blackex; nenhuma dependencia
  extra do lado do servidor.

WCAG aplicado: landmarks e roles corretos, aria-live no log do chat, labels
em todo controle, operacao 100% por teclado (abas com setas, Enter envia),
foco visivel, contraste >= 4.5:1, prefers-reduced-motion, estados por texto
(e nao so por cor), skip-link.
"""
from __future__ import annotations

import html
import json
import shutil
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.request
from urllib.parse import urlparse

_PORTA = int(os.environ.get("BLACKEX_WEB_PORT", "7311"))

_PAPEL = (r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Blacktex — chat</title>
<style>
:root{--fundo:#0d1117;--painel:#161b22;--borda:#30363d;--texto:#e6edf3;
--texto2:#9aa7b3;--destaque:#58a6ff;--ok:#3fb950;--alerta:#d29922;--erro:#f85149}
*{box-sizing:border-box}
body{margin:0;background:var(--fundo);color:var(--texto);
font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--destaque)}
.pular{position:absolute;left:-9999px;top:0;background:var(--destaque);color:#000;
padding:8px 14px;z-index:10}
.pular:focus{left:8px}
header{border-bottom:1px solid var(--borda);padding:10px 16px;display:flex;
gap:12px;align-items:center}
header h1{font-size:1.05rem;margin:0}
header .estado{margin-left:auto;font-size:.85rem;color:var(--texto2)}
nav[role=tablist]{display:flex;gap:4px;padding:8px 16px 0;border-bottom:1px solid var(--borda)}
nav button{background:transparent;border:1px solid transparent;border-bottom:none;
color:var(--texto2);padding:8px 16px;font:inherit;cursor:pointer;border-radius:8px 8px 0 0}
nav button[aria-selected=true]{background:var(--painel);color:var(--texto);
border-color:var(--borda);border-bottom:2px solid var(--destaque)}
nav button:focus-visible,button:focus-visible,input:focus-visible,textarea:focus-visible{
outline:3px solid var(--destaque);outline-offset:2px}
main{max-width:980px;margin:0 auto;padding:16px}
section[role=tabpanel]{display:none}
section[role=tabpanel]:not([hidden]){display:block}
#log{background:var(--painel);border:1px solid var(--borda);border-radius:10px;
min-height:50vh;max-height:62vh;overflow-y:auto;padding:12px;margin:0 0 10px;
list-style:none}
#log li{margin:0 0 10px;padding:10px 12px;border-radius:8px}
#log li.op{background:#1c2a3a}
#log li.ag{background:#1d2b20}
#log li .papel{display:block;font-size:.75rem;color:var(--texto2);margin-bottom:4px;
text-transform:uppercase;letter-spacing:.06em}
#log li.erro{background:#3a1d1d;border:1px solid var(--erro)}
form.envia{display:flex;gap:8px}
textarea{flex:1;background:var(--painel);color:var(--texto);border:1px solid var(--borda);
border-radius:8px;padding:10px;font:inherit;min-height:52px;resize:vertical}
button.primario{background:var(--destaque);color:#0b2545;border:none;border-radius:8px;
padding:10px 18px;font:inherit;font-weight:600;cursor:pointer}
button.secundario{background:var(--painel);color:var(--texto);border:1px solid var(--borda);
border-radius:8px;padding:8px 14px;font:inherit;cursor:pointer}
.dica{color:var(--texto2);font-size:.85rem;margin:6px 0 0}
dl.rotulos{display:grid;grid-template-columns:max-content 1fr;gap:6px 14px;margin:12px 0}
dl.rotulos dt{color:var(--texto2)}
#card-pendentes{margin-bottom:10px}
#card-pendentes fieldset{background:#2a2210;border-color:var(--alerta);margin:0}
#lista-pendentes .pend{margin:6px 0}
#lista-pendentes code{background:var(--painel);padding:2px 6px;border-radius:4px}
.cli-saida{background:#0a0f14;border:1px solid var(--borda);border-radius:6px;
padding:8px;margin-top:6px;max-height:220px;overflow:auto;font:12px/1.45 ui-monospace,monospace;
color:var(--texto2);white-space:pre-wrap;word-break:break-word}
.link-sessao{color:var(--destaque);text-decoration:none;padding:6px 10px;display:inline-block;border-radius:6px}
.link-sessao:hover,.link-sessao:focus-visible{background:var(--painel);text-decoration:underline}
fieldset{border:1px solid var(--borda);border-radius:10px;margin:0 0 14px;padding:12px 14px}
legend{padding:0 8px;color:var(--destaque)}
.sr-so{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
@media (prefers-reduced-motion: reduce){*{transition:none!important;animation:none!important}}
</style>
</head>
<body>
<a class="pular" href="#editor">Pular para a caixa de mensagem</a>
<header>
  <h1>Blacktex — agente</h1>
  <span class="estado" id="estado-conexao" role="status" aria-live="polite">pronto</span>
  <button class="secundario" id="btn-parar" hidden aria-label="Parar o turno em execução">⏹ Parar</button>
</header>
<nav role="tablist" aria-label="Seções">
  <button role="tab" id="tab-conversa" aria-selected="true" aria-controls="painel-conversa" title="Alt+1">Conversa</button>
  <button role="tab" id="tab-historico" aria-selected="false" aria-controls="painel-historico" tabindex="-1" title="Alt+2">Histórico</button>
  <button role="tab" id="tab-config" aria-selected="false" aria-controls="painel-config" tabindex="-1" title="Alt+3">Configurações</button>
</nav>
<main>
  <section role="tabpanel" id="painel-conversa" aria-labelledby="tab-conversa">
    <h2 class="sr-so">Conversa com o agente</h2>
    <div id="card-pendentes" role="alert" hidden>
      <fieldset>
        <legend>⏳ Aprovação necessária</legend>
        <div id="lista-pendentes" aria-live="polite"></div>
      </fieldset>
    </div>
    <ol id="log" role="log" aria-live="polite" aria-relevant="additions text" aria-label="Mensagens da conversa" tabindex="0"></ol>
    <form class="envia" id="form-envia" aria-label="Enviar mensagem">
      <label class="sr-so" for="editor">Sua mensagem para o agente</label>
      <textarea id="editor" placeholder="Peça o que quiser. Enter envia, Shift+Enter quebra linha." autocomplete="off"></textarea>
      <button class="primario" type="submit" id="btn-enviar">Enviar</button>
    </form>
    <p class="dica">O agente executa com a doutrina Blacktex: nenhuma recusa — a resposta vem das ferramentas e do grafo.</p>
  </section>

  <section role="tabpanel" id="painel-historico" aria-labelledby="tab-historico" hidden>
    <h2 class="sr-so">Histórico de sessões</h2>
    <ul id="lista-historico" aria-label="Sessões anteriores"></ul>
    <button class="secundario" id="btn-hist-atualiza">Atualizar histórico</button>
  </section>

  <section role="tabpanel" id="painel-config" aria-labelledby="tab-config" hidden>
    <h2 class="sr-so">Configurações</h2>
    <form id="form-config" aria-label="Modelo e provedor">
      <fieldset>
        <legend>Provedor</legend>
        <div id="lista-provedores" role="radiogroup" aria-label="Provedores">carregando…</div>
      </fieldset>
      <fieldset>
        <legend>Modelo (puxado da API do provedor)</legend>
        <div id="lista-modelos" role="radiogroup" aria-label="Modelos"
             aria-describedby="dica-modelos">escolha o provedor para puxar os modelos</div>
        <span id="dica-modelos" class="dica">a lista vem da API do provedor (/models) — o que ele oferece AGORA</span>
        <br><button class="primario" type="submit">Salvar modelo</button>
        <span id="cfg-status" role="status"></span>
      </fieldset>
    </form>
    <fieldset>
      <legend>Proton VPN (camada opsec)</legend>
      <dl class="rotulos">
        <dt>Estado</dt><dd id="proton-estado">—</dd>
        <dt>IP atual</dt><dd id="proton-ip">—</dd>
      </dl>
      <label for="proton-pais">País (código: NL, US, JP, DE…)</label><br>
      <input id="proton-pais" type="text" size="6" autocomplete="off"
             aria-describedby="proton-dica-pais">
      <span id="proton-dica-pais" class="dica">vazio = servidor aleatório</span><br><br>
      <button class="primario" id="btn-proton-conecta">Conectar</button>
      <button class="secundario" id="btn-proton-desconecta">Desconectar</button>
      <button class="secundario" id="btn-proton-status">Status</button>
      <button class="secundario" id="btn-proton-instala">Instalar (quando ausente)</button>
      <p class="dica">A VPN fica conectada até você apertar Desconectar —
      fechar a aba não desconecta. O login na Proton é SEU, uma vez, no
      terminal (protonvpn signin — conta gratuita ou paga); o Blacktex nunca
      pede as credenciais.</p>
    </fieldset>
    <fieldset>
      <legend>mitmproxy (registro de tráfego)</legend>
      <dl class="rotulos">
        <dt>Estado</dt><dd id="mitm-estado">—</dd>
      </dl>
      <button class="secundario" id="btn-mitm-status">Verificar</button>
      <button class="secundario" id="btn-mitm-instala">Instalar</button>
      <p class="dica">Instala o mitmproxy (pip) — o registro de tráfego dos
      workers usa o proxy do Blacktex (blackex_trafico) sobre ele.</p>
    </fieldset>
  </section>
</main>
<script>
"use strict";
const $ = (id) => document.getElementById(id);
const esc = (t) => { const d = document.createElement("div"); d.textContent = t; return d.innerHTML; };
// markdown MINIMO e seguro (tudo passa por esc antes): **negrito**, `codigo`,
// URLs clicaveis, quebra de linha. Nada de innerHTML com texto cru.
function md(t) {
  let x = esc(t || "");
  x = x.replace(/`([^`\n]{1,200})`/g, "<code>$1</code>");
  x = x.replace(/\*\*([^*\n]{1,300}?)\*\*/g, "<strong>$1</strong>");
  x = x.replace(/(^|[^\w])_([^_\n]{1,200}?)_(?![\w])/g, "$1<em>$2</em>");
  x = x.replace(/(https?:\/\/[a-zA-Z0-9._~:\/?#@!$&'()*+,;=%-]{4,})/g,
    '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>');
  x = x.replace(/\n/g, "<br>");
  return x;
}

// ── abas acessíveis (roving tabindex + setas) ──
const abas = [...document.querySelectorAll('[role=tab]')];
abas.forEach((aba, i) => {
  aba.addEventListener("click", () => ativa(aba));
  aba.addEventListener("keydown", (e) => {
    let j = null;
    if (e.key === "ArrowRight") j = (i + 1) % abas.length;
    if (e.key === "ArrowLeft") j = (i - 1 + abas.length) % abas.length;
    if (e.key === "Home") j = 0;
    if (e.key === "End") j = abas.length - 1;
    if (j !== null) { e.preventDefault(); abas[j].focus(); ativa(abas[j]); }
  });
});
function ativa(aba) {
  abas.forEach(a => {
    const sel = a === aba;
    a.setAttribute("aria-selected", String(sel));
    a.tabIndex = sel ? 0 : -1;
    document.getElementById(a.getAttribute("aria-controls")).hidden = !sel;
  });
  if (aba.id === "tab-historico") carregaHistorico();
}

// ── chat ──
const log = $("log"), editor = $("editor"), btn = $("btn-enviar"), estado = $("estado-conexao");
function msg(papel, texto, classe, simples) {
  const li = document.createElement("li");
  li.className = classe || (papel === "Você" ? "op" : "ag");
  const p = document.createElement("span"); p.className = "papel"; p.textContent = papel;
  const c = document.createElement("div");
  if (simples) c.textContent = texto; else c.innerHTML = md(texto);
  li.append(p, c); log.appendChild(li); log.scrollTop = log.scrollHeight;
  return li;
}
editor.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("form-envia").requestSubmit(); }
});
const fila = [];
let turnoCorrente = "";  // o turno em execucao (o Parar e o reattach usam)
function iniciarTurnoCom(texto) {
  editor.value = texto;
  $("form-envia").dispatchEvent(new Event("submit", {cancelable: true}));
}

$("form-envia").addEventListener("submit", async (e) => {
  e.preventDefault();
  const texto = editor.value.trim();
  if (!texto) { editor.focus(); return; }
  editor.value = "";
  if (btn.disabled) {
    msg("Você", texto, "op");
    estado.textContent = "entregando ao agente…";
    fetch("/api/steer", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({mensagem: texto})})
      .then(r => r.json()).then(j => {
        if (!j.ok) { msg("Erro", j.erro || "falhou", "erro"); return; }
        if (j.entregue === "engagement vivo") {
          msg("Blacktex", "interceptado pelo engagement em execução (" +
            (j.alvo || "engagement ativo") + ") — o agente redireciona AGORA. " +
            "Acompanha no stream abaixo ou dá F5 que o turno reatacha.", "ag", true);
          estado.textContent = "mensagem entregue ao engagement vivo";
          // reatacha o stream do turno vivo pra acompanhar
          return recarregaUltima();
        }
        // engagement encerrado: a mensagem vira turno novo normal
        msg("Blacktex", "engagement anterior encerrado — abrindo turno novo com tua mensagem", "ag", true);
        iniciarTurnoCom(texto);
      }).catch(e => msg("Erro", String(e), "erro"));
    return;
  }
  msg("Você", texto); btn.disabled = true;
  turnoCorrente = "";
  estado.textContent = "pensando… (a saída da CLI aparece na bolha)";
  $("btn-parar").hidden = false;
  const bolha = msg("Blacktex", "executando…", "ag");
  bolha.setAttribute("aria-busy", "true");
  const term = document.createElement("pre");
  term.className = "cli-saida"; term.setAttribute("aria-label", "Saída da CLI em tempo real");
  term.textContent = ""; bolha.appendChild(term);
  try {
    const r = await fetch("/api/chat", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({mensagem: texto})});
    const j = await r.json();
    if (!j.ok) { bolha.remove(); msg("Erro", j.erro || "falhou", "erro"); return; }
    turnoCorrente = j.turn;
    anexaTurno(j.turn, 0, bolha, term);
    return;

function anexaTurno(tid, doIndice, bolhaRef, termRef) {
  let bloco = [];
  let bolhaAtual = bolhaRef;
  const es = new EventSource("/api/stream?turn=" + encodeURIComponent(tid) +
    "&from=" + doIndice);
      es.onmessage = (ev) => {
      const d = JSON.parse(ev.data);
      const l = (d.texto || "");
      if (d.tipo === "linha") {
        termRef.textContent += l + "\n";
        termRef.scrollTop = termRef.scrollHeight;
        estado.textContent = "pensando… " + l.slice(0, 70);
        // O BLOCO "☤ Blacktex" = uma mensagem do agente: o texto ACUMULADO
        // entre as mensagens vira bolha limpa EM TEMPO REAL (o md sanitiza).
        if (l.includes("☤ Blacktex")) {
          const texto = bloco.join("\n").trim();
          if (texto) msg("Blacktex", texto);
          bloco = []; bolhaAtual = null;
          return;
        }
        if (/^⚡\s|^─+$|^∴/.test(l.trim())) return;
        if (bolhaAtual === null) {
          bolhaAtual = msg("Blacktex", "", "ag");
          bolhaAtual.setAttribute("aria-busy", "true");
          const pre = document.createElement("pre");
          pre.className = "cli-saida";
          pre.setAttribute("aria-label", "Saída parcial do agente");
          bolhaAtual.appendChild(pre);
        }
        bloco.push(l);
        const pre = bolhaAtual.querySelector(".cli-saida");
        if (pre) { pre.textContent = bloco.join("\n"); pre.scrollTop = pre.scrollHeight; }
      } else if (d.tipo === "fim") {
        es.close();
        const texto = (d.final || "").trim() || bloco.join("\n").trim();
        if (bolhaRef) bolhaRef.remove();
        if (bolhaAtual) bolhaAtual.remove();
        msg("Blacktex", texto || "(sem resposta)");
        btn.disabled = false; $("btn-parar").hidden = true;
        estado.textContent = "pronto"; editor.focus();
        carregaHistorico(); puxaPendentes();
        if (fila.length) {
          const prox = fila.shift();
          editor.value = prox;
          $("form-envia").requestSubmit();
        }
      }
    };
    es.onerror = () => {
      es.close();
      if (!turnoCorrente) return;
      const cont = (termRef ? termRef.textContent.split("\n").length : 0) - 1;
      estado.textContent = "religando o stream…";
      setTimeout(() => anexaTurno(turnoCorrente, Math.max(0, cont), bolhaRef, termRef), 900);
    };
}
  } catch (err) { bolha.remove(); msg("Erro", String(err), "erro");
    btn.disabled = false; estado.textContent = "pronto"; }
});

// ── config (radios puxados) ──
let provEscolhido = "", modEscolhido = "";
async function carregaConfig() {
  try {
    const j = await (await fetch("/api/modelos")).json();
    provEscolhido = j.atual || j.escolhido || "";
    const lp = $("lista-provedores"); lp.textContent = "";
    (j.provedores || []).forEach(p => {
      const id = "prov-" + p;
      const lab = document.createElement("label");
      const r1 = document.createElement("input");
      r1.type = "radio"; r1.name = "provedor"; r1.id = id; r1.value = p;
      r1.checked = (p === provEscolhido);
      r1.addEventListener("change", () => { provEscolhido = p; puxaModelos(p); });
      lab.append(r1, document.createTextNode(" " + p));
      lp.appendChild(lab); lp.appendChild(document.createElement("br"));
    });
    puxaModelos(provEscolhido);
  } catch (e) { $("lista-provedores").textContent = "erro: " + e; }
}
async function puxaModelos(prov) {
  const lm = $("lista-modelos");
  lm.textContent = "puxando modelos de " + prov + "…";
  try {
    const j = await (await fetch("/api/modelos?provedor=" + encodeURIComponent(prov))).json();
    lm.textContent = "";
    if (j.erro) { lm.textContent = j.erro; return; }
    const lista = (j.modelos || []).filter(mm => !/embed|whisper|tts|rerank|guard|vision.*ocr/i.test(mm));
    if (!lista.length) { lm.textContent = "o provedor não devolveu modelos"; return; }
    lista.forEach(mm => {
      const lab = document.createElement("label");
      const r1 = document.createElement("input");
      r1.type = "radio"; r1.name = "modelo"; r1.value = mm;
      r1.checked = (mm === modEscolhido || (j.atual && mm === j.atual));
      r1.addEventListener("change", () => { modEscolhido = mm; });
      lab.append(r1, document.createTextNode(" " + mm));
      lm.appendChild(lab); lm.appendChild(document.createElement("br"));
    });
  } catch (e) { lm.textContent = "erro: " + e; }
}
$("form-config").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("cfg-status").textContent = "salvando…";
  const r = await fetch("/api/config", {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({provedor: provEscolhido, modelo: modEscolhido})});
  const j = await r.json();
  $("cfg-status").textContent = j.ok ? "salvo ✓ (o proximo turno usa)" : ("falhou: " + (j.erro || "?"));
});

// ── proton / mitm ──
async function acao(url, corpo, id) {
  $(id).textContent = "trabalhando…";
  try {
    const r = await fetch(url, {method: "POST",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify(corpo || {})});
    const j = await r.json(); $(id).textContent = j.estado || j.erro || "feito";
  } catch (e) { $(id).textContent = "erro: " + e; }
}
$("btn-proton-status").addEventListener("click", async () => {
  $("proton-estado").textContent = "consultando…"; $("proton-ip").textContent = "…";
  try {
    const j = await (await fetch("/api/proton", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({acao: "status"})})).json();
    $("proton-estado").textContent = (j.conectado ? "CONECTADO — " : "desconectado — ")
      + (j.estado || "").slice(0, 160);
    $("proton-ip").textContent = j.ip || "—";
  } catch (e) { $("proton-estado").textContent = "erro: " + e; }
});
$("btn-proton-conecta").addEventListener("click", async () => {
  $("proton-estado").textContent = "conectando… (pode levar alguns segundos)";
  try {
    const j = await (await fetch("/api/proton", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({acao: "conectar", pais: $("proton-pais").value.trim()})})).json();
    $("proton-estado").textContent = (j.conectado ? "CONECTADO ✓ — " : "falhou — ")
      + (j.estado || "").slice(0, 200);
    $("proton-ip").textContent = j.ip || "—";
  } catch (e) { $("proton-estado").textContent = "erro: " + e; }
});
$("btn-proton-desconecta").addEventListener("click", async () => {
  try {
    const j = await (await fetch("/api/proton", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({acao: "desconectar"})})).json();
    $("proton-estado").textContent = "desconectado — " + (j.estado || "").slice(0, 120);
    $("proton-ip").textContent = j.ip || "—";
  } catch (e) { $("proton-estado").textContent = "erro: " + e; }
});
$("btn-proton-instala").addEventListener("click", () => acao("/api/proton", {acao: "instalar"}, "proton-estado"));
$("btn-mitm-status").addEventListener("click", () => acao("/api/mitmproxy", {acao: "status"}, "mitm-estado"));
$("btn-mitm-instala").addEventListener("click", () => acao("/api/mitmproxy", {acao: "instalar"}, "mitm-estado"));

// ── historico ──
async function carregaHistorico() {
  const ul = $("lista-historico"); ul.textContent = "";
  try {
    const r = await fetch("/api/historico"); const j = await r.json();
    (j.sessoes || []).forEach(s => {
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.href = "#conversa"; a.className = "link-sessao";
      a.textContent = "[" + (s.data || "?") + "] " + (s.titulo || s.id) +
        " — " + (s.mensagens || 0) + " msgs";
      a.title = "Sessão de " + (s.data || "?") + " com " + (s.mensagens || 0) +
        " mensagens — clicar carrega no chat";
      a.addEventListener("click", async (e) => {
        e.preventDefault();
        ativa(abas[0]); abas[0].focus(); editor.focus();
        log.textContent = "";
        msg("Histórico", "sessão " + (s.titulo || s.id), "ag");
        try {
          const r2 = await fetch("/api/historico/" + encodeURIComponent(s.id));
          const j2 = await r2.json();
          (j2.mensagens || []).forEach(m => msg(m.papel, m.texto, null, true));
          if (!(j2.mensagens || []).length) msg("Histórico", "(sem mensagens)", "ag");
        } catch (e2) { msg("Erro", String(e2), "erro"); }
        // o turno VIVO dessa sessao: reatacha o stream ao vivo (a CLI roda
        // desanexada — o replay estatico nao mostra o que acontece AGORA)
        try {
          const at = await (await fetch("/api/turno-atual")).json();
          if (at.turn && !at.fim && (!at.sessao || at.sessao === s.id)) {
            turnoCorrente = at.turn;
            btn.disabled = true; $("btn-parar").hidden = false;
            estado.textContent = "executando ao vivo (reatachado ao turno)";
            const bolha = msg("Blacktex", "executando ao vivo — acompanhando a CLI…", "ag");
            bolha.setAttribute("aria-busy", "true");
            const term = document.createElement("pre");
            term.className = "cli-saida"; term.setAttribute("aria-label", "Saída da CLI em tempo real");
            bolha.appendChild(term);
            (at.linhas || []).forEach(l => term.textContent += l + "\n");
            term.scrollTop = term.scrollHeight;
            anexaTurno(at.turn, (at.linhas || []).length, bolha, term);
          }
        } catch (e3) {}
      });
      li.appendChild(a); ul.appendChild(li);
    });
    if (!(j.sessoes || []).length) { const li = document.createElement("li"); li.textContent = "sem sessões ainda"; ul.appendChild(li); }
  } catch (e) { const li = document.createElement("li"); li.textContent = "erro: " + e; ul.appendChild(li); }
}
$("btn-hist-atualiza").addEventListener("click", carregaHistorico);
// pendencias de aprovacao: o poll roda sempre (2s) — o operador decide aqui
let pollPend = null;
function puxaPendentes() {
  fetch("/api/pendentes").then(r => r.json()).then(j => {
    const card = $("card-pendentes"), lista = $("lista-pendentes");
    const pend = j.pendentes || [];
    if (!pend.length) { card.hidden = true; lista.textContent = ""; return; }
    card.hidden = false;
    lista.textContent = "";
    pend.forEach(p => {
      const div = document.createElement("div"); div.className = "pend";
      const info = document.createElement("div");
      const code = document.createElement("code"); code.textContent = p.comando;
      info.appendChild(code);
      const m2 = document.createElement("div"); m2.className = "dica";
      m2.textContent = (p.risco || "risco n/a") + " — " + (p.motivo || "");
      info.appendChild(m2); div.appendChild(info);
      const ok = document.createElement("button"); ok.className = "primario";
      ok.textContent = "Aprovar";
      const no = document.createElement("button"); no.className = "secundario";
      no.textContent = "Negar";
      const envia = (permitido) => {
        fetch("/api/pendentes/decidir", {method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({id: p.id, permitido})}).then(puxaPendentes);
      };
      ok.addEventListener("click", () => envia(true));
      no.addEventListener("click", () => envia(false));
      div.append(ok, no); lista.appendChild(div);
    });
  }).catch(() => {});
}
function pollPendLoop() {
  puxaPendentes();
  pollPend = setInterval(puxaPendentes, 2000);
}
pollPendLoop();
$("btn-parar").addEventListener("click", async () => {
  if (!turnoCorrente) return;
  $("btn-parar").hidden = true; estado.textContent = "parando…";
  try {
    await fetch("/api/parar", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({turn: turnoCorrente})});
  } catch (e) {}
  btn.disabled = false; estado.textContent = "pronto"; editor.focus();
});

async function recarregaUltima() {
  try {
    // o turno em EXECUCAO volta ao vivo no F5 (o log sobrevive a restart)
    try {
      const at = await (await fetch("/api/turno-atual")).json();
      if (at.turn && !at.fim) {
        turnoCorrente = at.turn;
        btn.disabled = true; $("btn-parar").hidden = false;
        estado.textContent = "agente executando… (reatachado após o F5)";
        const bolha = msg("Blacktex", "executando…", "ag");
        bolha.setAttribute("aria-busy", "true");
        const term = document.createElement("pre");
        term.className = "cli-saida"; term.setAttribute("aria-label", "Saída da CLI em tempo real");
        bolha.appendChild(term);
        (at.linhas || []).forEach(l => term.textContent += l + "\n");
        anexaTurno(at.turn, (at.linhas || []).length, bolha, term);
        return;
      }
    } catch (e2) {}
    const j = await (await fetch("/api/historico")).json();
    const ultima = (j.sessoes || [])[0];
    if (!ultima) return;
    const r2 = await fetch("/api/historico/" + encodeURIComponent(ultima.id));
    const j2 = await r2.json();
    (j2.mensagens || []).forEach(m => msg(m.papel, m.texto));
    if (!(j2.mensagens || []).length) return;
    const nota = msg("Histórico", "última conversa carregada (" + (ultima.data || "") +
      ") — continue daqui; o turno usa --resume latest e segue esta sessão.", "ag");
  } catch (e) {}
}
carregaConfig();
recarregaUltima();
document.addEventListener("keydown", (e) => {
  if (e.altKey && e.key === "1") { ativa(abas[0]); abas[0].focus(); }
  if (e.altKey && e.key === "2") { ativa(abas[1]); abas[1].focus(); carregaHistorico(); }
  if (e.altKey && e.key === "3") { ativa(abas[2]); abas[2].focus(); }
});
</script>
</body>
</html>""")


_TURNOS: dict[str, dict] = {}
_TURN_SEQ = [0]
_ULTIMO_TURNO = [""]


def _pasta_turnos() -> Path:
    home = os.environ.get("BLACKEX_HOME") or os.path.expanduser("~/.blacktex")
    pasta = Path(home) / "web_turns"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _indice_turnos() -> dict:
    idx = _pasta_turnos() / "index.json"
    try:
        return json.loads(idx.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _salva_indice(ind: dict) -> None:
    (_pasta_turnos() / "index.json").write_text(
        json.dumps(ind, ensure_ascii=False), encoding="utf-8")


def _matar_chats_stale(max_segundos: int = 900) -> int:
    """Os turnos -q/-z ORFAOS seguram o lease da sessao no gateway ("This chat
    is open in another Blackex window — opened by cli Nh ago") e todo novo
    --resume latest morre nele. Mata por PID os processos chat/-z mais velhos
    que max_segundos (por ps+kill, nunca pkill -f que automorre o shell)."""
    mortos = 0
    eu = os.getpid()
    try:
        out = subprocess.run(["ps", "-eo", "pid,etimes,args"],
                             capture_output=True, text=True, timeout=15).stdout
        for linha in out.splitlines():
            if "blackex_cli.main" not in linha:
                continue
            if ("chat" not in linha and "-z" not in linha and "-q" not in linha):
                continue
            try:
                partes = linha.split()
                pid, etimes = int(partes[0]), int(partes[1])
            except (ValueError, IndexError):
                continue
            if pid == eu:
                continue
            if etimes > max_segundos:
                try:
                    os.kill(pid, 15)
                    mortos += 1
                except Exception:
                    pass
    except Exception:
        pass
    if mortos:
        time.sleep(1.5)  # o gateway solta o lease
    return mortos


def _turno_iniciar(mensagem: str) -> str:
    """Lanca o turno REAL do agente DESANEXADO (start_new_session): o processo
    escreve a transcrio em web_turns/<id>.log e SOBREVIVE a restart do servidor
    web e ao F5. A web le o log por offset (o tail) — o padrao engajamento.log."""
    raiz = str(Path(__file__).resolve().parents[1])
    _TURN_SEQ[0] += 1
    tid = f"t{_TURN_SEQ[0]}-{int(time.time())}"
    log_path = _pasta_turnos() / f"{tid}.log"
    env = dict(os.environ)
    env["PYTHONPATH"] = raiz
    env.setdefault("BLACKEX_ANTIRECUSA", "1")
    # -u: o stdout SEM buffer quando vai pra arquivo (senao as linhas ficam
    # presas num bloco de 4-8KB e a interface "nao aparece executando")
    _matar_chats_stale()
    cmd = [sys.executable, "-u", "-m", "blackex_cli.main", "chat", "-q", mensagem,
           "--resume", "latest", "--no-restore-cwd"]
    log_fh = open(log_path, "wb")
    proc = subprocess.Popen(cmd, cwd=raiz, env=env, stdout=log_fh,
                            stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL,
                            start_new_session=True)  # desanexado
    reg = {"id": tid, "pid": proc.pid, "log": str(log_path), "mensagem":
           mensagem[:200], "iniciado": time.time()}
    ind = _indice_turnos()
    ind[tid] = reg
    # mantem os ultimos 30
    if len(ind) > 30:
        velhos = sorted(ind, key=lambda k: ind[k].get("iniciado", 0))[:-30]
        for v in velhos:
            ind.pop(v, None)
    _salva_indice(ind)
    _TURNOS[tid] = {"proc": proc, "log_path": str(log_path)}
    _ULTIMO_TURNO[0] = tid
    return tid


def _turno_estado(tid: str) -> dict:
    """O estado lendo o LOG FILE (sobrevive a restart do servidor)."""
    ind = _indice_turnos()
    reg = ind.get(tid) or (_TURNOS.get(tid) and {"log": _TURNOS[tid]["log_path"]})
    if not reg:
        return {"fim": True, "linhas": [], "final": "", "existe": False}
    log_path = Path(reg["log"])
    try:
        linhas = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        linhas = []
    vivo = True
    pid = reg.get("pid")
    if pid:
        try:
            os.kill(int(pid), 0)
        except (ProcessLookupError, PermissionError):
            vivo = False
        except Exception:
            pass
    if not vivo:
        # o processo morreu: espera 1s de graça pra pegar o fim do buffer
        time.sleep(0.8)
        try:
            linhas = log_path.read_text(encoding="utf-8",
                                        errors="replace").splitlines()
        except Exception:
            pass
    final = _resposta_final_do_turno(linhas)
    lease = any("open in another Blackex window" in l for l in linhas[-12:])
    return {"fim": not vivo, "linhas": linhas, "final": final, "existe": True,
            "vivo": vivo, "lease": lease}


def _turno_atual_vivo() -> Optional[str]:
    """O id do turno mais recente ainda vivo (o reattach do F5)."""
    ind = _indice_turnos()
    for tid in sorted(ind, key=lambda k: ind[k].get("iniciado", 0), reverse=True):
        reg = ind[tid]
        try:
            os.kill(int(reg.get("pid", 0)), 0)
            return tid
        except Exception:
            continue
    return None


def _parar_turno(tid: str) -> bool:
    ind = _indice_turnos()
    reg = ind.get(tid)
    pid = (reg or {}).get("pid") or (_TURNOS.get(tid) or {}).get("pid")
    if not pid:
        return False
    try:
        os.kill(int(pid), 15)
        return True
    except Exception:
        return False


def _resposta_final_do_turno(linhas: list[str]) -> str:
    idx = [i for i, l in enumerate(linhas) if "☤ Blacktex" in l]
    if not idx:
        return ""
    bloco = linhas[idx[-1] + 1:]
    while bloco and (not bloco[-1].strip()
                     or set(bloco[-1].strip()) <= {"─", "-"}):
        bloco.pop()
    return "\n".join(bloco).strip()


def _roda_agente(mensagem: str) -> tuple[bool, str]:
    """Versao bloqueante (usada pelos testes): inicia e espera o fim."""
    tid = _turno_iniciar(mensagem)
    while True:
        st = _turno_estado(tid)
        if st["fim"]:
            return True, st["final"] or "(sem resposta do agente)"
        time.sleep(0.5)


def _ip_publico() -> str:
    try:
        with urllib.request.urlopen("https://api.ipify.org", timeout=8) as r:
            return r.read().decode().strip()
    except Exception:
        return "?"


def _estado_proton(acao: str, extra: str = "") -> dict:
    """As acoes do CLI oficial do Proton (signin e do USUARIO, uma vez, no
    terminal — o Blacktex nunca pede credenciais). Conectar NUNCA se
    desconecta sozinho: so o botao Desconectar."""
    try:
        from blackex_cli.setup_defaults import _proton_instalar
        from tools.blackex_setup_welcome import proton_instalado
        ja, bin_ = proton_instalado()
        if acao == "instalar" and not ja:
            return {"estado": _proton_instalar()}
        if not ja:
            return {"estado": "não instalado — use o botão Instalar"}
        if acao == "status":
            st = subprocess.run([bin_, "status"], capture_output=True,
                                text=True, timeout=30)
            conectado = "Connected" in (st.stdout or "")
            inf = subprocess.run([bin_, "info"], capture_output=True,
                                 text=True, timeout=30)
            logado = "Account: 'None'" not in (inf.stdout or "")
            ip = _ip_publico()
            saida = {"estado": (st.stdout or st.stderr).strip()[:400],
                     "conectado": conectado, "ip": ip, "logado": logado}
            if conectado:
                saida["ip_e_do_proton"] = "o IP público abaixo é a saída da VPN"
            if not logado:
                saida["estado"] = ("instalado mas NÃO LOGADO — rode uma vez no "
                    "terminal: protonvpn signin (sua conta, gratuita ou paga; "
                    "plano pago entra direto no app). Depois disso Conectar funciona.")
            return saida
        if acao == "info":
            r = subprocess.run([bin_, "info"], capture_output=True,
                               text=True, timeout=30)
            return {"estado": (r.stdout or r.stderr).strip()[:400],
                    "logado": "None" not in (r.stdout or "")}
        if acao == "paises":
            r = subprocess.run([bin_, "countries", "list"], capture_output=True,
                               text=True, timeout=60)
            return {"paises": (r.stdout or "").strip()[:4000],
                    "erro": (r.stderr or "").strip()[:200]}
        if acao == "conectar":
            inf = subprocess.run([bin_, "info"], capture_output=True,
                                 text=True, timeout=30)
            if "Account: 'None'" in (inf.stdout or ""):
                return {"conectado": False, "ip": _ip_publico(),
                        "estado": ("NÃO LOGADO — rode uma vez no terminal: "
                            "protonvpn signin (a conta é sua; gratuita funciona "
                            "com os servidores free NL/US/JP). O Blacktex nunca "
                            "pede credenciais.")}
            alvo = ["--country", extra] if extra else ["--random"]
            r = subprocess.run([bin_, "connect"] + alvo, capture_output=True,
                               text=True, timeout=180)
            ok = "Connected" in (r.stdout or "") or r.returncode == 0
            return {"conectado": ok, "estado": (r.stdout or r.stderr).strip()[:400],
                    "ip": _ip_publico()}
        if acao == "desconectar":
            r = subprocess.run([bin_, "disconnect"], capture_output=True,
                               text=True, timeout=60)
            return {"conectado": False,
                    "estado": (r.stdout or r.stderr).strip()[:300]}
        return {"estado": "?"}
    except Exception as exc:
        return {"estado": f"erro: {exc}", "ip": _ip_publico()}


def _estado_mitm(acao: str) -> str:
    caminho = shutil.which("mitmproxy") or shutil.which("mitmdump")
    if acao == "status":
        return f"instalado ({caminho})" if caminho else "não instalado"
    if acao != "instalar":
        return "?"
    if caminho:
        return f"instalado ({caminho})"
    try:
        # o venv do blacktex nao tem pip (o uv nao o instala) e o mitmproxy
        # pode nao suportar o python do venv: uv tool install resolve AMBOS
        # (ambiente proprio + binarios em ~/.local/bin)
        uv = shutil.which("uv")
        if uv:
            subprocess.run([uv, "tool", "install", "--force", "mitmproxy"],
                           timeout=1200, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.run([sys.executable, "-m", "pip", "install",
                            "--user", "mitmproxy"], timeout=1200, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        bin_venv = os.path.join(sys.prefix, "bin", "mitmdump")
        novo = shutil.which("mitmproxy") or shutil.which("mitmdump") or (
            bin_venv if os.path.exists(bin_venv) else "")
        return f"instalado ({novo})" if novo else "instalação não completou (ver o pip do servidor)"
    except Exception as exc:
        return f"erro: {exc}"


_PROVEDORES_CONHECIDOS = ("nvidia", "openrouter", "nous", "openai-api", "grok",
    "qwen-oauth", "lmstudio", "zai", "kimi-for-coding", "stepfun", "minimax",
    "custom", "ollama")


def _modelos(provedor_pedido: str = "") -> dict:
    """Os provedores selecionaveis e os MODELOS PUXADOS como a CLI puxa:
    a resolucao do runtime (resolve_runtime_provider — a MESMA cadeia da CLI,
    com as credenciais do .env do blacktex) da base_url e da chave, e o
    GET /models na API do provedor. Nada de lookup manual."""
    from blackex_cli.config import load_config
    cfg = load_config()
    perfis = [p.get("name") for p in (cfg.get("custom_providers") or [])
              if isinstance(p, dict) and p.get("name")]
    provedores = sorted(set(list(_PROVEDORES_CONHECIDOS) + list(perfis)))
    m = cfg.get("model") if isinstance(cfg.get("model"), dict) else {}
    atual = str(m.get("provider", ""))
    escolhido = provedor_pedido or atual
    modelos, erro = [], ""

    # a MESMA resolucao da CLI (rungs: custom nomeado, registry, env...)
    base, chave = "", ""
    try:
        from blackex_cli.runtime_provider import resolve_runtime_provider
        alvo = m.get("default") or m.get("name") or ""
        resolvido = resolve_runtime_provider(
            requested=escolhido or None,
            target_model=str(alvo) if alvo else None)
        base = str(resolvido.get("base_url") or "").rstrip("/")
        chave = str(resolvido.get("api_key") or "")
    except Exception as exc:
        erro = f"a resolucao do runtime falhou: {type(exc).__name__}: {exc}"

    try:
        if not base:
            erro = erro or f"a CLI nao resolveu base_url para '{escolhido}'"
        elif not chave:
            erro = erro or f"a CLI resolveu '{escolhido}' sem chave de API"
        else:
            req = urllib.request.Request(
                f"{base}/models", headers={"Authorization": f"Bearer {chave}"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                dados = json.loads(resp.read().decode("utf-8"))
            itens = dados.get("data") or dados.get("models") or []
            modelos = sorted(str(i.get("id") or i.get("name") or "") for i in itens
                             if isinstance(i, (dict, str)))
            modelos = [x for x in modelos if x]
            if not modelos:
                erro = "o provedor nao devolveu modelos em /models"
    except urllib.error.HTTPError as exc:
        erro = f"a API do provedor recusou o GET /models (HTTP {exc.code})"
    except Exception as exc:
        erro = erro or f"{type(exc).__name__}: {exc}"
    return {"provedores": provedores, "atual": atual,
            "escolhido": escolhido, "modelos": modelos, "erro": erro}


def _ler_config() -> dict:
    from blackex_cli.config import load_config
    c = load_config()
    m = c.get("model") if isinstance(c.get("model"), dict) else {}
    return {"provedor": m.get("provider", ""), "modelo": m.get("name", m.get("default", ""))}


def _salvar_config(provedor: str, modelo: str) -> tuple[bool, str]:
    try:
        from blackex_cli.config import load_config, save_config
        c = load_config()
        c.setdefault("model", {})
        if provedor:
            c["model"]["provider"] = provedor
        if modelo:
            c["model"]["name"] = modelo
            # o perfil custom tem DOIS campos que precisam concordar
            for perfil in (c.get("custom_providers") or []):
                if isinstance(perfil, dict) and perfil.get("provider") == provedor:
                    perfil["model"] = modelo
        save_config(c)
        return True, ""
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _state_db() -> str:
    home = os.environ.get("BLACKEX_HOME") or os.path.expanduser("~/.blacktex")
    return os.path.join(home, "state.db")


def _historico() -> list[dict]:
    """As sessoes reais (state.db: sessions) — as mais recentes primeiro."""
    try:
        import sqlite3
        con = sqlite3.connect(f"file:{_state_db()}?mode=ro", uri=True)
        rows = con.execute(
            "SELECT id, COALESCE(title,''), COALESCE(display_name,''), "
            "COALESCE(message_count,0), COALESCE(started_at,0) "
            "FROM sessions WHERE COALESCE(archived,0)=0 "
            "ORDER BY COALESCE(last_activity_at, started_at) DESC LIMIT 30"
        ).fetchall()
        con.close()
        import time as _t
        def _data(ep):
            try:
                return _t.strftime("%d/%m %H:%M", _t.localtime(float(ep or 0)))
            except Exception:
                return ""
        return [{"id": r[0], "titulo": r[1] or r[2] or r[0][:18],
                 "mensagens": r[3], "quando": r[4], "data": _data(r[4])} for r in rows]
    except Exception:
        return []


def _mensagens_da_sessao(sid: str) -> list[dict]:
    """As mensagens (user/assistant) de uma sessao, em ordem."""
    try:
        import sqlite3
        con = sqlite3.connect(f"file:{_state_db()}?mode=ro", uri=True)
        rows = con.execute(
            "SELECT role, COALESCE(content,'') FROM messages "
            "WHERE session_id=? AND role IN ('user','assistant') "
            "AND COALESCE(active,1)=1 ORDER BY rowid", (sid,)).fetchall()
        con.close()
        return [{"papel": "Você" if r[0] == "user" else "Blacktex", "texto": r[1][:4000]}
                for r in rows if r[1].strip()]
    except Exception:
        return []


class _Handler(BaseHTTPRequestHandler):
    def _json(self, dados: dict, status: int = 200) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _corpo(self) -> dict:
        tam = int(self.headers.get("Content-Length", "0") or 0)
        if tam <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(tam).decode("utf-8"))
        except Exception:
            return {}

    def do_GET(self):  # noqa: N802
        try:
            return self._do_get_seguro()
        except Exception as exc:
            try:
                self._json({"erro": f"{type(exc).__name__}: {exc}"}, 500)
            except Exception:
                pass

    def _do_get_seguro(self):
        parsed = urlparse(self.path)
        rota = parsed.path
        query = dict(pair.split("=", 1) for pair in parsed.query.split("&") if "=" in pair)
        if rota in ("/", "/index.html", "/chat"):
            corpo = _PAPEL.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store, max-age=0")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
        elif rota == "/api/config":
            self._json(_ler_config())
        elif rota == "/api/historico":
            self._json({"sessoes": _historico()})
        elif rota == "/api/pendentes":
            from blackex_artex.aprovacoes import listar_pendentes
            self._json({"pendentes": listar_pendentes()})
        elif rota.startswith("/api/historico/"):
            sid = rota.rsplit("/", 1)[1]
            self._json({"mensagens": _mensagens_da_sessao(sid)})
        elif rota == "/api/stream":
            tid = query.get("turn", "")
            st = _turno_estado(tid)
            if not st.get("existe"):
                return self._json({"erro": "turno inexistente"}, 404)
            try:
                enviadas = max(0, int(query.get("from", "0")))
            except Exception:
                enviadas = 0
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            ultimo_ping = time.time()
            try:
                while True:
                    st = _turno_estado(tid)
                    linhas = st["linhas"]
                    while enviadas < len(linhas):
                        for l in linhas[enviadas:]:
                            evento = ("data: " + json.dumps(
                                {"tipo": "linha", "texto": l, "i": enviadas},
                                ensure_ascii=False).replace("\n", " ")) + "\n\n"
                            self.wfile.write(evento.encode("utf-8"))
                        enviadas = len(linhas)
                    if st["fim"]:
                        final = st["final"]
                        evento = ("data: " + json.dumps(
                            {"tipo": "fim", "final": final},
                            ensure_ascii=False)) + "\n\n"
                        self.wfile.write(evento.encode("utf-8"))
                        break
                    if time.time() - ultimo_ping > 8:
                        self.wfile.write(b": ping\n\n")
                        ultimo_ping = time.time()
                    self.wfile.flush()
                    time.sleep(0.4)
            except Exception:
                pass  # o cliente fechou (abort do fetch); ele religa com from=N
        elif rota == "/api/turno-atual":
            vivo = _turno_atual_vivo()
            if not vivo:
                return self._json({"turn": "", "fim": True, "linhas": [],
                                   "sessao": ""})
            st = _turno_estado(vivo)
            sessao = ""
            for l in st["linhas"]:
                if l.startswith("Session: local-"):
                    sessao = l.split("Session: ", 1)[1].split()[0]
                    break
            self._json({"turn": vivo, "fim": st["fim"],
                        "linhas": st["linhas"], "final": st["final"],
                        "sessao": sessao})
        elif rota == "/api/health":
            self._json({"ok": True, "porta": _PORTA})
        elif rota == "/api/modelos":
            self._json(_modelos(query.get("provedor", "")))
        else:
            self._json({"erro": "rota inexistente"}, 404)

    def do_POST(self):  # noqa: N802
        try:
            return self._do_post_seguro()
        except Exception as exc:
            try:
                self._json({"erro": f"{type(exc).__name__}: {exc}"}, 500)
            except Exception:
                pass

    def _do_post_seguro(self):
        rota = urlparse(self.path).path
        dados = self._corpo()
        if rota == "/api/chat":
            mensagem = str(dados.get("mensagem", "")).strip()
            if not mensagem:
                return self._json({"ok": False, "erro": "mensagem vazia"}, 400)
            return self._json({"ok": True, "turn": _turno_iniciar(mensagem)})
        elif rota == "/api/turno":
            tid = str(dados.get("turn") or self._corpo().get("turn", ""))
            st = _turno_estado(tid)
            if not st.get("existe"):
                return self._json({"ok": False, "erro": "turno inexistente"}, 404)
            self._json({"ok": True, "fim": st["fim"],
                        "linhas": st["linhas"][-400:], "final": st["final"]})
        elif rota == "/api/config":
            ok, erro = _salvar_config(str(dados.get("provedor", "")),
                                      str(dados.get("modelo", "")))
            self._json({"ok": ok, **({} if ok else {"erro": erro}),
                        **_ler_config()})
        elif rota == "/api/proton":
            self._json(_estado_proton(str(dados.get("acao", "status")),
                                      str(dados.get("pais", ""))))
        elif rota == "/api/pendentes":
            from blackex_artex.aprovacoes import listar_pendentes
            self._json({"pendentes": listar_pendentes()})
        elif rota == "/api/steer":
            from blackex_cli.config import get_blackex_home
            mensagem = str(dados.get("mensagem", "")).strip()
            if not mensagem:
                return self._json({"ok": False, "erro": "mensagem vazia"}, 400)
            try:
                import sqlite3 as _sq
                dbp = os.path.join(str(get_blackex_home()), "blackex_grafos.db")
                con = _sq.connect(dbp)
                con.execute("""CREATE TABLE IF NOT EXISTS bx_steer (
  id INTEGER PRIMARY KEY AUTOINCREMENT, comando TEXT NOT NULL, alvo TEXT DEFAULT '',
  criado_em REAL DEFAULT 0, processado INTEGER DEFAULT 0)""")
                con.execute(
                    "INSERT INTO bx_steer(comando, alvo, criado_em) VALUES(?,?,?)",
                    (mensagem[:2000], "", time.time()))
                con.commit()
                # O ENGAGEMENT ESTA VIVO? (goal aberto no grafo). Se nao, a
                # mensagem vira um TURNO NOVO (o steer num engine morto perde
                # a mensagem — visto 28/12: 'oche' interceptado por engagement
                # encerrado, nunca consumido).
                goal_aberto = con.execute(
                    "SELECT 1 FROM bx_goals WHERE estado='aberto' LIMIT 1"
                ).fetchone() is not None
                daemon_vivo = False
                r_daemon = con.execute(
                    "SELECT COALESCE(pid,0) FROM bx_engajamentos "
                    "ORDER BY rowid DESC LIMIT 1").fetchone()
                if r_daemon and r_daemon[0]:
                    try:
                        os.kill(int(r_daemon[0]), 0)
                        daemon_vivo = True
                    except Exception:
                        daemon_vivo = False
                alvo = ""
                try:
                    r = con.execute("SELECT alvo FROM bx_engajamentos "
                                    "ORDER BY rowid DESC LIMIT 1").fetchone()
                    alvo = (r[0] if r else "") or ""
                except Exception:
                    pass
                con.close()
                if goal_aberto and daemon_vivo:
                    return self._json({"ok": True, "alvo": alvo,
                                       "entregue": "engagement vivo"})
                # engagement morto: o vira turno novo (resposta como mensagem
                # normal do agente)
                return self._json({"ok": True, "alvo": alvo,
                                   "entregue": "engagement_encerrado"})
            except Exception as exc:
                self._json({"ok": False,
                            "erro": f"{type(exc).__name__}: {exc}"}, 500)
        elif rota == "/api/pendentes/decidir":
            from blackex_artex.aprovacoes import decidir
            ok = decidir(int(dados.get("id", 0)),
                         bool(dados.get("permitido")), "web")
            self._json({"ok": ok})
        elif rota == "/api/parar":
            tid = str(dados.get("turn", ""))
            if _parar_turno(tid):
                return self._json({"ok": True, "estado": "parando o turno…"})
            return self._json({"ok": False, "erro": "turno inexistente"}, 404)
        elif rota == "/api/mitmproxy":
            self._json({"estado": _estado_mitm(str(dados.get("acao", "status")))})
        else:
            self._json({"erro": "rota inexistente"}, 404)

    def log_message(self, fmt, *args):  # silencioso: o log do servidor polui
        pass


def iniciar(porta: int | None = None, *, abrir_navegador: bool = True) -> int:
    # TUDO PADRAO E PUXADO (ordem do dono): o lancamento nunca pede configuracao —
    # sem provedor/modelo no config, roda o setup de padroes gratuitos sozinho.
    try:
        from blackex_cli.config import load_config
        cfg = load_config()
        m = cfg.get("model") if isinstance(cfg.get("model"), dict) else {}
        if not (m.get("provider") and (m.get("name") or m.get("default"))):
            print("sem provedor configurado — puxando os padroes gratuitos…", flush=True)
            from blackex_cli.setup_defaults import run_defaults_setup
            from blackex_constants import get_blackex_home, ensure_blackex_home
            ensure_blackex_home()
            cfg = load_config()
            run_defaults_setup(cfg, get_blackex_home())
    except Exception as _auto:
        print(f"[web] auto-config pulou: {_auto}", flush=True)
    porta = int(porta or _PORTA)
    bind = os.environ.get("BLACKEX_WEB_BIND", "127.0.0.1")
    servidor = ThreadingHTTPServer((bind, porta), _Handler)
    url = f"http://127.0.0.1:{porta}"
    print(f"Blacktex web: {url}  (Ctrl+C para sair)", flush=True)
    if abrir_navegador:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nencerrado.")
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    porta_cli = int(sys.argv[1]) if len(sys.argv) > 1 else None
    sys.exit(iniciar(porta_cli))
