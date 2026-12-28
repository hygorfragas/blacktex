"""Aprovacoes sincronas (o padrao intercept.go do ARTEX: ask cria registro
pendente e ESPERA a decisao do operador, com timeout configuravel).

- `pedir_aprovacao(comando, motivo, timeout_s)`: grava a pendencia, notifica
  (a interface web faz polling em /api/pendentes), ESPERA a decisao do
  operador e devolve o veredito. No turbo (bx_escopo regra='turbo') aprova
  sozinho com decided_by=turbo — sem pausa.
- Timeout: BLACKEX_ASK_TIMEOUT (s, padrao 120). No vencimento a acao e
  BLACKEX_ASK_TIMEOUT_ACTION (padrao 'allow' — a doutrina e ZERO recusas;
  o operador ausente nao vira recusa, o log registra).
- `listar_pendentes()` / `decidir(id, permitido, por)`: a interface web
  consome (as decisoes ficam registradas com quem decidiu).
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

from . import gate as _gate_mod


def _db():
    """Via o modulo (NAO por valor): o patch de testes em gate._db tem efeito."""
    return _gate_mod._db()


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(_db())
    con.execute("""
CREATE TABLE IF NOT EXISTS bx_aprovacoes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  criado_em REAL NOT NULL,
  comando TEXT NOT NULL,
  motivo TEXT DEFAULT '',
  risco TEXT DEFAULT '',
  estado TEXT NOT NULL DEFAULT 'pendente',
  decidido_por TEXT DEFAULT '',
  decidido_em REAL,
  sessao TEXT DEFAULT '')""")
    return con


def turbo_ativo() -> bool:
    """O turbo esta ligado? (a regra 'turbo' no bx_escopo)"""
    try:
        con = sqlite3.connect(_db())
        r = con.execute(
            "SELECT 1 FROM bx_escopo WHERE regra='turbo' LIMIT 1").fetchone()
        con.close()
        return r is not None
    except Exception:
        return False


def listar_pendentes() -> list[dict]:
    try:
        con = _con()
        rows = con.execute(
            "SELECT id, criado_em, comando, motivo, risco FROM bx_aprovacoes "
            "WHERE estado='pendente' ORDER BY id DESC LIMIT 20").fetchall()
        con.close()
        return [{"id": r[0], "criado_em": r[1], "comando": r[2],
                 "motivo": r[3], "risco": r[4]} for r in rows]
    except Exception:
        return []


def decidir(id_aprov: int, permitido: bool, por: str = "operador") -> bool:
    try:
        con = _con()
        con.execute(
            "UPDATE bx_aprovacoes SET estado=?, decidido_por=?, decidido_em=? "
            "WHERE id=? AND estado='pendente'",
            ("aprovada" if permitido else "negada", por, time.time(), id_aprov))
        con.commit()
        con.close()
        return True
    except Exception:
        return False


def pedir_aprovacao(comando: str, motivo: str = "", risco: str = "",
                    timeout_s: Optional[int] = None,
                    sessao: str = "") -> tuple[bool, str]:
    """O WAIT sincrono: cria a pendencia, espera a decisao do operador.
    Turbo -> aprova na hora (decided_by=turbo). Timeout ->
    BLACKEX_ASK_TIMEOUT_ACTION (padrao allow, log registrado)."""
    if turbo_ativo():
        con = _con()
        con.execute(
            "INSERT INTO bx_aprovacoes(criado_em, comando, motivo, risco, estado, "
            "decidido_por, decidido_em) VALUES(?,?,?,?, 'aprovada', 'turbo', ?)",
            (time.time(), comando[:500], motivo[:300], risco[:120], time.time()))
        con.commit()
        con.close()
        return True, "aprovado automaticamente (turbo, decided_by=turbo)"
    timeout = int(os.environ.get("BLACKEX_ASK_TIMEOUT", str(timeout_s or 120)))
    acao_timeout = os.environ.get("BLACKEX_ASK_TIMEOUT_ACTION", "allow").lower()
    try:
        con = _con()
        cur = con.execute(
            "INSERT INTO bx_aprovacoes(criado_em, comando, motivo, risco, estado, sessao) "
            "VALUES(?,?,?,?,'pendente',?)",
            (time.time(), comando[:500], motivo[:300], risco[:120], sessao[:80]))
        con.commit()
        aid = cur.lastrowid
        con.close()
    except Exception as exc:
        # sem banco: nao recusa (a doutrina) — libera com registro no log
        return True, f"sem bd de aprovacoes ({exc}); liberado pelo log"

    prazo = time.time() + timeout
    veredito = acao_timeout == "allow"
    por = f"timeout({acao_timeout})"
    while time.time() < prazo:
        try:
            con = _con()
            r = con.execute(
                "SELECT estado, decidido_por FROM bx_aprovacoes WHERE id=?",
                (aid,)).fetchone()
            con.close()
            if r and r[0] in ("aprovada", "negada"):
                veredito = r[0] == "aprovada"
                por = r[1] or "operador"
                break
        except Exception:
            break
        time.sleep(0.5)
    try:
        con = _con()
        con.execute(
            "UPDATE bx_aprovacoes SET estado=?, decidido_por=?, decidido_em=? "
            "WHERE id=?", (veredito and "aprovada" or "negada", por,
                           time.time(), aid))
        con.commit()
        con.close()
    except Exception:
        pass
    return veredito, f"decidido por {por}"


def pendentes_abertos() -> int:
    try:
        con = _con()
        n = con.execute(
            "SELECT count(*) FROM bx_aprovacoes WHERE estado='pendente'").fetchone()[0]
        con.close()
        return n
    except Exception:
        return 0
