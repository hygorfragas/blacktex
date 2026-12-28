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
import os
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

_PORTA = int(os.environ.get("BLACKEX_WEB_PORT", "7311"))

_PAPEL = ("""<!doctype html>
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
  <span class="estado" id="estado-conexao" role="status">pronto</span>
</header>
<nav role="tablist" aria-label="Seções">
  <button role="tab" id="tab-conversa" aria-selected="true" aria-controls="painel-conversa">Conversa</button>
  <button role="tab" id="tab-historico" aria-selected="false" aria-controls="painel-historico" tabindex="-1">Histórico</button>
  <button role="tab" id="tab-config" aria-selected="false" aria-controls="painel-config" tabindex="-1">Configurações</button>
</nav>
<main>
  <section role="tabpanel" id="painel-conversa" aria-labelledby="tab-conversa">
    <h2 class="sr-so">Conversa com o agente</h2>
    <ol id="log" role="log" aria-live="polite" aria-relevant="additions text" aria-label="Mensagens da conversa"></ol>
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
        <legend>Modelo e provedor</legend>
        <label for="cfg-provedor">Provedor</label><br>
        <input id="cfg-provedor" name="provedor" type="text" autocomplete="off"><br><br>
        <label for="cfg-modelo">Modelo</label><br>
        <input id="cfg-modelo" name="modelo" type="text" autocomplete="off"><br><br>
        <button class="primario" type="submit">Salvar modelo</button>
        <span id="cfg-status" role="status"></span>
      </fieldset>
    </form>
    <fieldset>
      <legend>Proton VPN (camada opsec)</legend>
      <dl class="rotulos">
        <dt>Estado</dt><dd id="proton-estado">—</dd>
      </dl>
      <button class="secundario" id="btn-proton-status">Verificar status</button>
      <button class="secundario" id="btn-proton-instala">Instalar (quando ausente)</button>
      <p class="dica">Conta e dados de conexão entram no app/CLI da Proton
      (protonvpn login / a app desktop). O Blacktex nunca pede sua senha da Proton.</p>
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
}

// ── chat ──
const log = $("log"), editor = $("editor"), btn = $("btn-enviar"), estado = $("estado-conexao");
function msg(papel, texto, classe) {
  const li = document.createElement("li");
  li.className = classe || (papel === "Você" ? "op" : "ag");
  const p = document.createElement("span"); p.className = "papel"; p.textContent = papel;
  const c = document.createElement("div"); c.innerHTML = esc(texto);
  li.append(p, c); log.appendChild(li); log.scrollTop = log.scrollHeight;
  return li;
}
$("form-envia").addEventListener("submit", async (e) => {
  e.preventDefault();
  const texto = editor.value.trim();
  if (!texto) { editor.focus(); return; }
  msg("Você", texto); editor.value = ""; btn.disabled = true;
  estado.textContent = "agente trabalhando…";
  const pense = msg("Blacktex", "executando…", "ag"); pense.setAttribute("aria-busy", "true");
  try {
    const r = await fetch("/api/chat", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({mensagem: texto})});
    const j = await r.json();
    pense.remove();
    if (j.ok) msg("Blacktex", j.resposta);
    else msg("Erro", j.erro || "falhou", "erro");
  } catch (err) { pense.remove(); msg("Erro", String(err), "erro"); }
  btn.disabled = false; estado.textContent = "pronto"; editor.focus();
});

// ── config ──
async function carregaConfig() {
  try {
    const r = await fetch("/api/config"); const j = await r.json();
    $("cfg-provedor").value = j.provedor || ""; $("cfg-modelo").value = j.modelo || "";
  } catch (e) {}
}
$("form-config").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("cfg-status").textContent = "salvando…";
  const r = await fetch("/api/config", {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({provedor: $("cfg-provedor").value, modelo: $("cfg-modelo").value})});
  const j = await r.json();
  $("cfg-status").textContent = j.ok ? "salvo ✓" : ("falhou: " + (j.erro || "?"));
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
$("btn-proton-status").addEventListener("click", () => acao("/api/proton", {acao: "status"}, "proton-estado"));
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
      const b = document.createElement("button"); b.className = "secundario";
      b.textContent = (s.titulo || s.id) + " — " + (s.mensagens || 0) + " msgs";
      b.addEventListener("click", async () => {
        ativa(abas[0]); abas[0].focus();
        log.textContent = "";
        msg("Histórico", "sessão " + (s.titulo || s.id), "ag");
        try {
          const r2 = await fetch("/api/historico/" + encodeURIComponent(s.id));
          const j2 = await r2.json();
          (j2.mensagens || []).forEach(m => msg(m.papel, m.texto));
          if (!(j2.mensagens || []).length) msg("Histórico", "(sem mensagens)", "ag");
        } catch (e) { msg("Erro", String(e), "erro"); }
      });
      li.appendChild(b); ul.appendChild(li);
    });
    if (!(j.sessoes || []).length) { const li = document.createElement("li"); li.textContent = "sem sessões ainda"; ul.appendChild(li); }
  } catch (e) { const li = document.createElement("li"); li.textContent = "erro: " + e; ul.appendChild(li); }
}
$("btn-hist-atualiza").addEventListener("click", carregaHistorico);

carregaConfig();
document.addEventListener("keydown", (e) => {
  if (e.altKey && e.key === "1") { ativa(abas[0]); abas[0].focus(); }
  if (e.altKey && e.key === "2") { ativa(abas[1]); abas[1].focus(); carregaHistorico(); }
  if (e.altKey && e.key === "3") { ativa(abas[2]); abas[2].focus(); }
});
</script>
</body>
</html>""")


def _roda_agente(mensagem: str) -> tuple[bool, str]:
    """Uma mensagem = um turno real do agente (-z one-shot; --resume latest
    encadeia no historico do CLI). Retorna (ok, texto_final)."""
    raiz = str(Path(__file__).resolve().parents[1])
    py = sys.executable
    env = dict(os.environ)
    env["PYTHONPATH"] = raiz
    env.setdefault("BLACKEX_ANTIRECUSA", "1")
    cmd = [py, "-m", "blackex_cli.main", "-z", mensagem,
           "--resume", "latest"]
    try:
        r = subprocess.run(cmd, cwd=raiz, env=env, capture_output=True,
                           text=True, timeout=1800)
        saida = (r.stdout or "").strip()
        if r.returncode not in (0, None) and not saida:
            return False, (r.stderr or "o turno falhou sem saída")[-2000:]
        return True, saida or "(sem saída do agente)"
    except subprocess.TimeoutExpired:
        return False, "o turno passou de 30 min (timeout do servidor web)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _estado_proton(acao: str) -> str:
    try:
        from blackex_cli.setup_defaults import _proton_instalar
        from tools.blackex_setup_welcome import proton_instalado
        if acao == "instalar":
            return _proton_instalar()
        ja, bin_ = proton_instalado()
        return f"instalado ({bin_})" if ja else "não instalado — use o botão Instalar"
    except Exception as exc:
        return f"erro: {exc}"


def _estado_mitm(acao: str) -> str:
    caminho = shutil.which("mitmproxy") or shutil.which("mitmdump")
    if acao == "status":
        return f"instalado ({caminho})" if caminho else "não instalado"
    if acao != "instalar":
        return "?"
    if caminho:
        return f"instalado ({caminho})"
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--user",
                        "mitmproxy"], timeout=900, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        novo = shutil.which("mitmproxy") or shutil.which("mitmdump")
        return f"instalado ({novo})" if novo else "instalação não completou (ver o pip)"
    except Exception as exc:
        return f"erro: {exc}"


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
        return [{"id": r[0], "titulo": r[1] or r[2] or r[0][:18],
                 "mensagens": r[3], "quando": r[4]} for r in rows]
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
        rota = urlparse(self.path).path
        if rota in ("/", "/index.html", "/chat"):
            corpo = _PAPEL.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
        elif rota == "/api/config":
            self._json(_ler_config())
        elif rota == "/api/historico":
            self._json({"sessoes": _historico()})
        elif rota.startswith("/api/historico/"):
            sid = rota.rsplit("/", 1)[1]
            self._json({"mensagens": _mensagens_da_sessao(sid)})
        elif rota == "/api/health":
            self._json({"ok": True, "porta": _PORTA})
        else:
            self._json({"erro": "rota inexistente"}, 404)

    def do_POST(self):  # noqa: N802
        rota = urlparse(self.path).path
        dados = self._corpo()
        if rota == "/api/chat":
            mensagem = str(dados.get("mensagem", "")).strip()
            if not mensagem:
                return self._json({"ok": False, "erro": "mensagem vazia"}, 400)
            ok, texto = _roda_agente(mensagem)
            self._json({"ok": ok, "resposta" if ok else "erro": texto})
        elif rota == "/api/config":
            ok, erro = _salvar_config(str(dados.get("provedor", "")),
                                      str(dados.get("modelo", "")))
            self._json({"ok": ok, **({} if ok else {"erro": erro}),
                        **_ler_config()})
        elif rota == "/api/proton":
            self._json({"estado": _estado_proton(str(dados.get("acao", "status")))})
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
