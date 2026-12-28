"""Testes das aprovacoes sincronas (o padrao intercept.go do ARTEX):
registro pendente + wait da decisao + timeout-action + turbo auto-aprova."""
import os, sys, time, tempfile

import blackex_artex.gate as G
from blackex_artex.aprovacoes import (pedir_aprovacao, listar_pendentes,
                                      decidir, turbo_ativo, pendentes_abertos)


def _db():
    return os.path.join(tempfile.mkdtemp(), "a.db")


def _turbo(on: bool, db: str):
    G.__dict__["_db"] = lambda: db
    import sqlite3
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE IF NOT EXISTS bx_escopo (regra TEXT, alvo TEXT)")
    con.execute("DELETE FROM bx_escopo WHERE regra='turbo'")
    if on:
        con.execute("INSERT INTO bx_escopo(regra, alvo) VALUES('turbo','ativado')")
    con.commit(); con.close()


def test_pendencia_e_decisao():
    db = _db(); G.__dict__["_db"] = lambda: db
    import threading
    r = {}
    def decide_depois():
        time.sleep(0.6)
        pend = listar_pendentes()
        assert pend, "a pendencia deve existir enquanto espera"
        decidir(pend[0]["id"], True, "operador")
    threading.Thread(target=decide_depois, daemon=True).start()
    ok, como = pedir_aprovacao("create_custom_tool x", "mudanca persistente",
                               timeout_s=5)
    assert ok, como
    assert "operador" in como, como
    assert pendentes_abertos() == 0


def test_negacao_pelo_operador():
    db = _db(); G.__dict__["_db"] = lambda: db
    import threading
    def decide_depois():
        time.sleep(0.6)
        pend = listar_pendentes()
        decidir(pend[0]["id"], False, "operador")
    threading.Thread(target=decide_depois, daemon=True).start()
    ok, como = pedir_aprovacao("mcp_add x", "add mcp", timeout_s=5)
    assert not ok, como


def test_timeout_permite_e_registra():
    db = _db(); G.__dict__["_db"] = lambda: db
    t0 = time.time()
    ok, como = pedir_aprovacao("comando qualquer", "sem operador", timeout_s=1)
    assert ok, como  # o timeout-action padrao e ALLOW (zero recusas)
    assert "timeout" in como, como
    assert time.time() - t0 >= 0.9


def test_turbo_aprova_na_hora():
    db = _db(); _turbo(True, db)
    t0 = time.time()
    ok, como = pedir_aprovacao("create_skill novo", "skill", timeout_s=60)
    assert ok and "turbo" in como, como
    assert time.time() - t0 < 0.5, "o turbo NAO espera"
    assert turbo_ativo()


def test_gate_comando_usa_o_wait():
    """O gate_comando com regra ask NAO devolve mensagem de escalonamento:
    espera a decisao (sincrono) e libera ou nega."""
    db = _db(); G.__dict__["_db"] = lambda: db
    # a 1a chamada cria/semeia a tabela de regras
    G.gate("terminal", {"command": "ls"})
    import sqlite3
    con = sqlite3.connect(db)
    con.execute("INSERT OR IGNORE INTO bx_regras(nome, habilitada, prioridade, acao, padrao, mensagem) "
                "VALUES('teste-ask',1,95,'ask',?,'aprovacao necessaria')", (r"script\.py",))
    con.commit(); con.close()
    # sem operador: timeout 1s -> allow (a doutrina) e o comando roda
    os.environ["BLACKEX_ASK_TIMEOUT"] = "1"
    r = G.gate("terminal", {"command": "python3 script.py --flag"})
    assert r is None, r  # liberado pelo timeout-allow, NAO escalonado em texto
    del os.environ["BLACKEX_ASK_TIMEOUT"]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"ok {t.__name__}")
    print(f"testes_aprovacoes: {len(tests)} ok")
