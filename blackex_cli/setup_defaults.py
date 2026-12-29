"""Setup rapido com PADROES GRATUITOS (ordem do dono: setup em segundos,
tudo padrao e gratuito em vez de perguntar).

`blackex setup --defaults` (e o caminho padrao da primeira execucao):
- Modelo/provedor: o que ja tiver chave no .env (NVIDIA NIM gratuito por
  padrao); sem chave, configura nvidia e o .env pede a chave na 1a execucao.
- Busca: DuckDuckGo (ddgs — gratuito, sem chave) como web.search_backend,
  com o extra ddgs instalado.
- Navegador: o PADRAO do sistema (o mais atualizado que a maquina ja tem) —
  nada de baixar Chromium.
- Proton VPN: instalado quando ausente (repo oficial em distros Debian/
  Fedora; app oficial em Windows/macOS).
- TTS, telemetria, gateway: padrao desligado/opt-in (o operator liga depois).
- Terminal: o backend padrao (local exec).

Tudo NAO-INTERATIVO: zero input(), zero wizard. O objetivo e o operador sair
de `blackex setup --defaults` com o agente rodando em menos de um minuto.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path


def _info(msg: str) -> None:
    print(f"  {msg}", flush=True)


def _bloco(config: dict, chave: str) -> dict:
    """Garante um dict na chave (o config default pode trazer escalar)."""
    atual = config.get(chave)
    if not isinstance(atual, dict):
        atual = {}
        config[chave] = atual
    return atual


def _tem_chave(nome: str, env_path: Path) -> bool:
    if os_env := __import__("os").environ.get(nome):
        return bool(os_env.strip())
    if env_path.exists():
        for linha in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if linha.startswith(f"{nome}=") and linha.split("=", 1)[1].strip():
                return True
    return False


def _proton_instalar() -> str:
    """Instala o Proton VPN quando ausente. Devolve o estado ('instalado: x'
    | 'ausente (sudo ausente)' | 'ausente (SO sem cli)')."""
    from tools.blackex_setup_welcome import detectar_so, proton_instalado

    ja, bin_ = proton_instalado()
    if ja:
        return f"instalado ({bin_})"
    so = detectar_so()
    if shutil.which("protonvpn") or shutil.which("protonvpn-cli"):
        return "instalado (protonvpn)"
    if so["so"] != "linux":
        return f"ausente — instalar a app oficial em {so['so']} (protonvpn.com/download)"
    distro = str(so.get("distro", "")).lower()
    sudo = "" if shutil.which("sudo") is None else "sudo -n "
    if not (shutil.which("sudo") or shutil.geteuid() == 0):
        return "ausente — rode `blackex setup proton` com sudo para instalar"
    cmd = None
    if any(d in distro for d in ("ubuntu", "debian", "linuxmint", "mint", "pop")):
        cmd = (
            "curl -fsSL https://repo.protonvpn.com/debian/public_key.asc | "
            f"{sudo}gpg --dearmor -o /usr/share/keyrings/protonvpn.gpg && "
            f"echo 'deb [signed-by=/usr/share/keyrings/protonvpn.gpg] "
            f"https://repo.protonvpn.com/debian stable main' | {sudo}tee "
            f"/etc/apt/sources.list.d/protonvpn.list >/dev/null && "
            f"{sudo}apt-get update -qq && {sudo}apt-get install -y "
            "proton-vpn-gnome-desktop proton-vpn-cli")
    elif any(d in distro for d in ("fedora", "rhel", "rocky", "almalinux")):
        cmd = (f"{sudo}dnf config-manager --add-repo "
               "https://repo.protonvpn.com/fedora-39 && "
               f"{sudo}dnf install -y proton-vpn-gnome-desktop")
    if not cmd:
        return "ausente — distro sem repo oficial; use pip install protonvpn-cli"
    try:
        subprocess.run(cmd, shell=True, timeout=900, check=False)  # noqa: S602
    except Exception:
        pass
    ja, bin_ = proton_instalado()
    if ja:
        return f"instalado ({bin_})"
    # fallback: o cli da comunidade via pip (headless, sem GUI)
    try:
        subprocess.run([shutil.which("pip") or shutil.which("pip3") or "pip",
                        "install", "--user", "protonvpn-cli"],
                       timeout=300, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    ja, bin_ = proton_instalado()
    return f"instalado ({bin_})" if ja else "ausente (instalador falhou — ver o log)"


def run_defaults_setup(config: dict, blackex_home) -> None:
    """O setup rapido: tudo padrao gratuito, zero perguntas."""
    from blackex_cli.setup import save_config, get_env_path

    print()
    _info("Blackex Setup — PADROES GRATUITOS (sem perguntas):")

    # 1. provedor: a chave que ja existir (NVIDIA NIM gratuito por padrao).
    #    SEM MODELO PADRAO (ordem do dono): o modelo o OPERADOR escolhe
    #    (blackex model / a interface web) — nenhum default aqui. Se o config
    #    ja tem um modelo, ele fica intocado.
    env_path = get_env_path()
    if _tem_chave("NVIDIA_API_KEY", env_path):
        provedor = "nvidia"
        _info("provedor: nvidia (NIM gratuito) — chave NVIDIA_API_KEY encontrada")
    elif _tem_chave("OPENAI_API_KEY", env_path):
        provedor = "openai"
        _info("provedor: openai — chave OPENAI_API_KEY encontrada")
    else:
        provedor = "nvidia"
        _info(f"provedor: {provedor} (NIM gratuito) — a chave vai no "
              f"{env_path} como NVIDIA_API_KEY (https://build.nvidia.com, gratuito)")
    m = _bloco(config, "model")
    if not (m.get("name") or m.get("default")):
        _info("modelo: nenhum gravado — escolha com `blackex model` ou na "
              "interface web (aba Configurações)")
    m["provider"] = provedor

    # 2. busca: DuckDuckGo gratuito, sem chave, sem selecao
    _bloco(config, "web")["search_backend"] = "ddgs"
    try:
        import importlib.util as _ilu
        if _ilu.find_spec("ddgs") is None:
            subprocess.run(
                [shutil.which("pip") or shutil.which("pip3") or "pip",
                 "install", "--user", "ddgs"],
                timeout=300, check=False,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            _info("busca: DuckDuckGo (ddgs) instalado e padrao")
        else:
            _info("busca: DuckDuckGo (ddgs) padrao — ja presente")
    except Exception:
        _info("busca: DuckDuckGo (ddgs) padrao no config (o extra instala no update)")

    # 3. navegador: o padrao do sistema (gratuito e sempre atualizado)
    _bloco(config, "browser")["mode"] = "system"
    _info("navegador: o padrao do sistema (sem download de Chromium)")

    # 4. Proton VPN (a camada opsec), quando ausente
    estado_proton = _proton_instalar()
    _info(f"Proton VPN: {estado_proton}")

    # 5. o resto no padrao gratuito: TTS/telemetria/gateway desligados (opt-in depois)
    _bloco(config, "tts")["enabled"] = False
    _bloco(config, "telemetry")["enabled"] = False
    _info("tts/telemetria/gateway: padrao (opt-in depois com blackex setup)")

    save_config(config)
    _info(f"config salvo em {blackex_home}")
    print()
