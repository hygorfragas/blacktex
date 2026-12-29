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


def _nim_modelo_vivo(env_path: Path) -> str:
    """O modelo NIM vivo: consulta o catalogo, ordena por preferencia de
    familia e valida com um completion curto. O primeiro que responder vira
    o default (nenhum fixo no codigo — modelos morrem; a licao do EOL)."""
    import urllib.request
    import urllib.error
    chave = ""
    if os.environ.get("NVIDIA_API_KEY", "").strip():
        chave = os.environ["NVIDIA_API_KEY"].strip()
    else:
        for linha in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if linha.startswith("NVIDIA_API_KEY="):
                chave = linha.split("=", 1)[1].strip()
    if not chave:
        return ""
    try:
        req = urllib.request.Request("https://integrate.api.nvidia.com/v1/models",
                                     headers={"Authorization": f"Bearer {chave}"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            dados = json.load(resp)
        ids = [m.get("id", "") for m in dados.get("data", [])]
    except Exception:
        return ""
    chat = [i for i in ids if not re.search(
        r"embed|rerank|guard|safety|nv-embedqa|vlm|nvclip|whisper|riva|pii|"
        r"topic-control|vision|ocr|video|audio", i, re.I)]
    preferencia = ["z-ai/glm", "meta/llama-3", "meta/llama-4", "qwen/qwen",
                   "deepseek", "mistral", "nvidia/nemotron"]
    chat.sort(key=lambda i: next((k for k, pref in enumerate(preferencia)
                                  if i.startswith(pref)), len(preferencia)))
    for candidato in chat[:5]:
        try:
            req = urllib.request.Request(
                "https://integrate.api.nvidia.com/v1/chat/completions",
                data=json.dumps({"model": candidato,
                                 "messages": [{"role": "user", "content": "ok"}],
                                 "max_tokens": 5}).encode(),
                headers={"Authorization": f"Bearer {chave}",
                         "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                r = json.load(resp)
            if r.get("choices"):
                return candidato
        except urllib.error.HTTPError:
            continue
        except Exception:
            continue
    return ""


def run_defaults_setup(config: dict, blackex_home) -> None:
    """O setup rapido: tudo padrao gratuito, zero perguntas."""
    from blackex_cli.setup import save_config, get_env_path

    print()
    _info("Blackex Setup — PADROES GRATUITOS (sem perguntas):")

    # 1. modelo/provedor: a chave que ja existir (NVIDIA NIM gratuito por padrao)
    env_path = get_env_path()
    provedor = "nvidia"
    if _tem_chave("NVIDIA_API_KEY", env_path):
        # o modelo padrao NAO e fixo: o meta/llama-3.3 morreu com EOL na
        # NVIDIA (410 Gone, visto 28/12) e os candidatos novos respondiam
        # vazio. O default vem do CATALOGO AO VIVO do NIM, validado com um
        # completion de teste antes de gravar (fall-through ate um responder).
        _info("provedor: nvidia (NIM gratuito) — chave NVIDIA_API_KEY encontrada")
        modelo = _nim_modelo_vivo(env_path)
        if modelo:
            _info(f"modelo: {modelo} (validado com completion de teste)")
        else:
            modelo = ""
            _info("nenhum modelo do NIM respondeu agora — o provider fica "
                  "gravado; escolha o modelo com `blackex model` ou "
                  "editando model.default no config.yaml")
    elif _tem_chave("OPENAI_API_KEY", env_path):
        provedor, modelo = "openai", "gpt-4o-mini"
        _info("provedor: openai (chave OPENAI_API_KEY encontrada)")
    else:
        modelo = "z-ai/glm-5.3-flash"
        _info(f"provedor: {provedor} (NIM gratuito) — a chave vai no "
              f"{env_path} como NVIDIA_API_KEY (https://build.nvidia.com, gratuito)")
    bloco = _bloco(config, "model")
    bloco["provider"] = provedor
    # o runtime le model.name; o DEFAULT_CONFIG carrega model.default —
    # os dois ficam IGUAIS (a mesma licao do config.yaml corrompido)
    if modelo:
        bloco["name"] = modelo
        bloco["default"] = modelo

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
