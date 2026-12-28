"""`blackex web`: o chat acessivel (WCAG 2.1 AA) no navegador do dispositivo.

Servidor stdlib puro (zero dependencia, zero build) + uma pagina unica: abas
Conversa/Historico/Configuracoes, chat com o agente real, Proton VPN,
mitmproxy e troca de modelo/provedor. Multissistema: so Python stdlib.
"""
from __future__ import annotations

from typing import Callable


def build_web_parser(subparsers, *, cmd_web: Callable) -> None:
    parser = subparsers.add_parser(
        "web",
        help="Chat acessivel (WCAG) com o agente no navegador do dispositivo",
        description=(
            "Abre o chat do Blacktex no navegador padrao: conversa com o agente "
            "real, abas de historico e configuracoes (modelo/provedor, Proton "
            "VPN, mitmproxy). Leve: um arquivo, zero build. WCAG 2.1 AA "
            "(leitores de tela e teclado)."))
    parser.add_argument("--port", type=int, default=None,
                        help="Porta do servidor (padrao 7311; BLACKEX_WEB_PORT)")
    parser.add_argument("--no-open", action="store_true",
                        help="Nao abrir o navegador automaticamente")
    parser.set_defaults(func=cmd_web, sem_web=True)
