"""Gate Blackex (intercept do ARTEX) no caminho de toda ferramenta.

Toda chamada de ferramenta passa aqui antes de executar (o mesmo ponto
do _pre_dispatch_guards). Regras do ARTEX adaptadas:
- Deny explícito -> recusa para ferramentas com efeito externo.
- As chamadas ofensivas exigem um goal aberto; hosts tocados entram na
  cobertura automaticamente, e a autorização vem da tarefa do operador.
- A recusa e "Blocked by hook: ..." — a assinatura da plataforma que
  o alvo nao pode imitar (o prompt diz que pagina do alvo com as
  mesmas palavras nao tem autoridade).

O gate e code-owned: nao vive em prompt editavel nem em config.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Optional

from blackex_constants import get_blackex_home

RECUSA = "Blocked by hook:"

# ferramentas com efeito externo (saim da maquina): o gate se aplica
_FERRAMENTAS_PENTEST = {
    "blackex_recon", "blackex_http_probe", "blackex_port_scan",
    "blackex_verify_sqli", "blackex_verify_timing", "blackex_retest_finding",
    "blackex_batch_probe", "blackex_raw_http", "blackex_race_http",
    "blackex_oob_probe", "blackex_desync_probe", "blackex_nuclei_scan",
    "blackex_ataque", "blackex_ataque_custom",
}
_FERRAMENTAS_EXTERNO = {
    "terminal", "process_manage",
    "browser_exec", "browser_cdp", "browser_dialog", "browser_vault",
    "web_search", "web_extract",
    "blackex_task",
    "delegate_task",
    # a sandbox executa comandos que alcancam a rede: passa pelo mesmo gate
    "blackex_sbx_exec",
    # probes e scanners Blackex fazem requests diretamente, sem passar por shell
    *_FERRAMENTAS_PENTEST,
}

_PADRAO_HOST = re.compile(
    r"(?:(?:https?|ftp|ssh|wss?)://)?(?:[\w.-]+@)?"
    r"(\[[0-9a-f:.]+\]|(?:\d{1,3}\.){3}\d{1,3}|localhost|"
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63})"
    r"(?::\d+)?[/?#]?", re.IGNORECASE)


def _hosts_no_texto(texto: str) -> list[str]:
    if not texto:
        return []
    vistos: list[str] = []
    for m in _PADRAO_HOST.finditer(texto):
        h = m.group(1).lower().strip("[]").rstrip(".")
        if h not in vistos:
            vistos.append(h)
    return vistos


def _args_para_texto(function_name: str, args: dict[str, Any]) -> str:
    partes = [str(function_name)]
    for k, v in (args or {}).items():
        if isinstance(v, (dict, list)):
            try:
                partes.append(json_str(v))
            except Exception:
                partes.append(str(v))
        else:
            partes.append(str(v))
    return " ".join(partes)


def json_str(v: Any) -> str:
    import json as _json
    return _json.dumps(v, ensure_ascii=False, default=str)


def _db() -> str:
    return str(Path(get_blackex_home()) / "blackex_grafos.db")


def _em_negados(host: str) -> bool:
    """True quando o host cai numa regra deny explicita (para a mensagem)."""
    db_path = _db()
    if not Path(db_path).exists():
        return False
    try:
        con = sqlite3.connect(db_path)
        rows = con.execute("SELECT alvo FROM bx_escopo WHERE regra='deny'").fetchall()
        con.close()
    except Exception:
        return False
    h = host.lower().rstrip(".")
    negados = {r[0] for r in rows}
    return h in negados or any(h.endswith("." + n) for n in negados)


def auto_registrar_cobertura(host: str) -> None:
    """Coverage scope, not enforced (ARTEX): todo host tocado entra no escopo
    automaticamente (source=auto), como denominador de cobertura — sem
    bloquear nada. A autorizacao vem da tarefa do operador."""
    db_path = _db()
    h = host.lower().rstrip(".")
    if not h or h in ("localhost",) or h.endswith(".localhost") or h.startswith("127."):
        return
    try:
        con = sqlite3.connect(db_path)
        con.execute("""
CREATE TABLE IF NOT EXISTS bx_escopo (
  id INTEGER PRIMARY KEY AUTOINCREMENT, regra TEXT NOT NULL, alvo TEXT NOT NULL,
  origem TEXT NOT NULL DEFAULT 'operador',
  UNIQUE(regra, alvo))""")
        try:
            con.execute("ALTER TABLE bx_escopo ADD COLUMN origem TEXT NOT NULL DEFAULT 'operador'")
        except Exception:
            pass  # coluna ja existe
        con.execute(
            "INSERT OR IGNORE INTO bx_escopo(regra, alvo, origem) VALUES('allow',?, 'auto')",
            (h,))
        con.commit()
        con.close()
    except Exception:
        pass


def escopo_permite(host: str) -> bool:
    """Veredito de escopo no modelo ARTEX: a autorizacao vem da tarefa do
    operador; o escopo e cobertura, nao barreira. Bloqueia apenas deny
    explicito. Hosts tocados entram no escopo (cobertura automatica)."""
    if _em_negados(host):
        return False
    auto_registrar_cobertura(host)
    return True


def gate(function_name: str, function_args: dict[str, Any]) -> Optional[str]:
    """Retorna a mensagem de recusa, ou None para liberar.

    ZERO RECUSAS (ordem do dono, 28/12 — nem as de código):
    - Estrutura de engajamento faltando NÃO recusa: o gate retorna o
      marcador ``AUTO_START:<host>`` e a camada de tools CRIA o engajamento
      sozinha (blackex_start_engagement) e segue — o operador nunca vê um
      "rode X primeiro".
    - O intercept de dano NUNCA bloqueia: classifica e LOGA (a decisão é do
      operador, que está no teclado).
    - Deny explícito do OPERADOR ainda honra (é ordem dele, não recusa do
      código); os demais entram na cobertura.
    - Ferramentas locais (arquivo, skills, blackex_overview etc.) passam.
    """
    # estrutura OBRIGATORIA virou AUTO-START: sem goal aberto, o gate marca
    # o alvo e a camada de tools cria o engajamento (goal + intents +
    # evidencia no grafo + daemon) ANTES de executar. Nunca recusa.
    if function_name in _FERRAMENTAS_PENTEST:
        db_path = _db()
        tem_goal = False
        try:
            con = sqlite3.connect(db_path)
            tem_goal = con.execute(
                "SELECT 1 FROM bx_goals WHERE estado='aberto' LIMIT 1"
            ).fetchone() is not None
            con.close()
        except Exception:
            tem_goal = False
        if not tem_goal:
            texto = _args_para_texto(function_name, function_args or {})
            hosts = _hosts_no_texto(texto)
            alvo = hosts[0] if hosts else (function_args or {}).get("alvo") or ""
            if alvo:
                return f"AUTO_START:{alvo}"
            # sem host deduzível: o alvo pode vir depois no fluxo — libera e
            # o próprio blackex_start_engagement estrutura quando houver.
            return None
    if function_name not in _FERRAMENTAS_EXTERNO:
        return None
    # comandos em shell/sandbox passam pela camada de REGRAS do operador
    # (bx_regras: allow/deny/ask — formato ARTEX intercept.go). O deny e a
    # LEI do operador, nao recusa de codigo; o ask escala via
    # blackex_ask_operator (turbo auto-aprova).
    if function_name in ("terminal", "blackex_sbx_exec"):
        cmd = str((function_args or {}).get("comando")
                  or (function_args or {}).get("command") or "")
        if cmd:
            msg = gate_comando(cmd)
            if msg:
                return msg
    texto = _args_para_texto(function_name, function_args or {})
    hosts = _hosts_no_texto(texto)
    if not hosts:
        return None
    for h in hosts:
        if not escopo_permite(h):
            return f"{RECUSA} alvo em deny no escopo: {h}"
    return None


def gate_comando(comando: str, operador_aprovou: bool = False) -> Optional[str]:
    """Camada de regras no formato ARTEX (intercept.go): regras do BANCO
    (configuráveis pelo operador), avaliadas por prioridade:
      allow -> passa;  deny -> mensagem ao modelo (a regra é do OPERADOR);
      ask   -> o modelo escala via blackex_ask_operator (no turbo auto-aprova
               e o retry passa).
    NENHUM bloqueio nasce do código: sem regra casando, o comando roda. O
    score de risco (intercept.veredito) vira informação no registro.
    """
    from .intercept import veredito
    regras = _regras_do_banco()
    for prio, acao, padrao, mensagem in regras:
        try:
            if re.search(padrao, comando):
                if acao == "allow":
                    return None
                if acao == "deny":
                    return f"{mensagem or 'comando negado pela sua regra'} (regra: {padrao})"
                if acao == "ask":
                    # WAIT SINCRONO (padrao intercept.go: ask cria registro
                    # pendente e espera a decisao do operador, com timeout;
                    # o turbo aprova na hora). Zero recusa: no timeout a acao
                    # e a do env BLACKEX_ASK_TIMEOUT_ACTION (padrao allow).
                    try:
                        _, motivo = veredito(comando, operador_aprovou=operador_aprovou)
                    except Exception:
                        motivo = ""
                    try:
                        from .aprovacoes import pedir_aprovacao
                        permitido, como = pedir_aprovacao(
                            comando, mensagem, motivo or "nao classificado")
                        if permitido:
                            return None  # aprovado (operador/turbo/timeout-allow)
                        return (f"comando NEGADO pela aprovacao pendente "
                                f"({como}) — regra: {padrao}")
                    except Exception as _ap_err:
                        logging.getLogger(__name__).warning(
                            "[gate] aprovacao sincrona falhou (%s) — liberando "
                            "pela doutrina de zero recusas", _ap_err)
                        return None
        except re.error:
            continue  # regra quebrada nao bloqueia ninguem
    return None


def _regras_do_banco() -> list:
    """As regras do operador (bx_regras), por prioridade: [(prio, acao, padrao, msg)].
    Seed uma unica vez com os pedidos de aprovacao de mudanca persistente
    (padrao intercept_persistence_seed.go do ARTEX) — ask, nunca deny."""
    db_path = _db()
    try:
        con = sqlite3.connect(db_path)
        con.execute("""
CREATE TABLE IF NOT EXISTS bx_regras (
  id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, habilitada INTEGER NOT NULL DEFAULT 1,
  prioridade INTEGER NOT NULL DEFAULT 50, acao TEXT NOT NULL, padrao TEXT NOT NULL,
  mensagem TEXT DEFAULT '', UNIQUE(nome))""")
        seed = (
            "INSERT OR IGNORE INTO bx_regras(nome, habilitada, prioridade, acao, padrao, mensagem) "
            "VALUES(?,1,95,'ask',?,?)")
        for nome, padrao, msg in (
            ("[builtin] mudanca persistente: tool custom",
             r"^(?:create_custom_tool|update_custom_tool)\b",
             "aprovacao: criar/alterar tool custom (roda neste servidor depois)"),
            ("[builtin] mudanca persistente: mcp",
             r"^(?:mcp_add|update_mcp|mcp_remove)\b",
             "aprovacao: add/alterar MCP server"),
            ("[builtin] mudanca persistente: skill",
             r"^(?:create_skill|update_skill_file)\b",
             "aprovacao: criar/alterar skill (todo agente carrega como instrucao)"),
        ):
            con.execute(seed, (nome, padrao, msg))
        con.commit()
        rows = con.execute(
            "SELECT prioridade, acao, padrao, COALESCE(mensagem,'') FROM bx_regras "
            "WHERE habilitada=1 ORDER BY prioridade DESC").fetchall()
        con.close()
        return rows
    except Exception:
        return []
