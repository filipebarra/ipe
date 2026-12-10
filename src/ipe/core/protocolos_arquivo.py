"""Protocolos de exibição em arquivo (0.100.183).

Pedido dele (10/12/2026), depois de ver o Inobitec: levar um protocolo (o de RM de mama, por exemplo) para outra
clínica ou distribuí-lo com o curso. O arquivo é JSON (`.ipeprot.json`), legível e versionado:

    {"formato": "ipe-protocolos", "versao": 1, "programa": "Ipê 0.100.183", "criado": "2026-12-10T19:30",
     "hanging_protocols": [...], "mg_protocols": [...], "wl_presets": {...}}

- `hanging_protocols`: os protocolos por etapas (TC, RM, PET…), como em Configurações ▸ Protocolos de exibição.
- `mg_protocols`: os de mamografia (aba Mamografia).
- `wl_presets`: só as janelas nomeadas que os quadros do protocolo usam, para o protocolo abrir igual.

Importar nunca apaga nada: um nome que já existe entra como "Nome (importado)" — a não ser que ele escolha
substituir. Janela nomeada que já existe com outro valor fica como está (a dele vale).
"""
from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path

FORMATO = "ipe-protocolos"
VERSAO = 1
EXTENSAO = ".ipeprot.json"


class ArquivoInvalido(ValueError):
    pass


def _janelas_usadas(protos: list[dict]) -> set[str]:
    nomes: set[str] = set()
    for p in protos:
        for st in p.get("steps", []) or []:
            for c in st.get("cells", []) or []:
                if isinstance(c, dict):
                    for chave in ("window", "fusao_janela"):
                        v = str(c.get(chave) or "")
                        if v and "/" not in v:       # "400/40" é número; o resto é o nome de uma janela
                            nomes.add(v)
    return nomes


def montar(settings, genericos: list[dict] | None = None, mamografia: list[dict] | None = None,
           programa: str = "") -> dict:
    """O conteúdo do arquivo com os protocolos dados (cópias)."""
    genericos = copy.deepcopy(genericos or [])
    mamografia = copy.deepcopy(mamografia or [])
    presets = (settings.get("viewer.wl_presets", {}) if settings is not None else {}) or {}
    usadas = _janelas_usadas(genericos)
    if not programa:
        try:
            from ipe import __version__
            programa = f"Ipê {__version__}"
        except Exception:  # noqa: BLE001
            programa = "Ipê"
    return {"formato": FORMATO, "versao": VERSAO, "programa": programa,
            "criado": datetime.now().strftime("%Y-%m-%dT%H:%M"),
            "hanging_protocols": genericos, "mg_protocols": mamografia,
            "wl_presets": {k: v for k, v in presets.items() if k in usadas}}


def salvar(caminho: str | Path, dados: dict) -> Path:
    p = Path(caminho)
    if not p.name.endswith(".json"):
        p = p.with_name(p.name + EXTENSAO)
    p.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def ler(caminho: str | Path) -> dict:
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ArquivoInvalido(f"não consegui ler o arquivo ({e})") from e
    if not isinstance(dados, dict) or dados.get("formato") != FORMATO:
        raise ArquivoInvalido("não é um arquivo de protocolos do Ipê")
    if int(dados.get("versao", 0) or 0) > VERSAO:
        raise ArquivoInvalido("o arquivo é de uma versão mais nova do Ipê; atualize o programa")
    for chave in ("hanging_protocols", "mg_protocols"):
        lst = dados.get(chave, []) or []
        if not isinstance(lst, list) or not all(isinstance(p, dict) and p.get("name") for p in lst):
            raise ArquivoInvalido(f"lista “{chave}” com protocolo sem nome")
        dados[chave] = lst
    if not isinstance(dados.get("wl_presets", {}) or {}, dict):
        raise ArquivoInvalido("janelas inválidas")
    return dados


def nome_livre(nome: str, existentes: set[str]) -> str:
    base = f"{nome} (importado)"
    novo, k = base, 2
    while novo.lower() in existentes:
        novo = f"{nome} (importado {k})"
        k += 1
    return novo


def juntar(atuais: list[dict], novos: list[dict], substituir: bool = False) -> tuple[list[dict], list[str]]:
    """A lista com os importados no fim. Devolve (lista, nomes como entraram)."""
    out = copy.deepcopy(atuais)
    nomes_entraram = []
    for p in copy.deepcopy(novos):
        nome = str(p.get("name", "")).strip() or "Protocolo"
        existentes = {str(x.get("name", "")).lower() for x in out}
        if nome.lower() in existentes:
            if substituir:
                i = next(i for i, x in enumerate(out) if str(x.get("name", "")).lower() == nome.lower())
                out[i] = p
                nomes_entraram.append(nome)
                continue
            nome = nome_livre(nome, existentes)
        p["name"] = nome
        out.append(p)
        nomes_entraram.append(nome)
    return out, nomes_entraram


def ajustar_janelas(protos: list[dict], presets_arquivo: dict, presets_atuais: dict) -> list[dict]:
    """As janelas dos quadros apontam para a tecla da janela nomeada ("2" = Mediastino na casa de quem exportou).
    Aqui elas passam a apontar para a janela de **mesmo nome** de quem importa; se ela não tiver uma com esse
    nome, o quadro recebe os números ("400/40") — o protocolo abre igual, sem mexer nas janelas dela."""
    def nome_de(v):
        return str(v[0]).strip().lower() if isinstance(v, (list, tuple)) and v else ""
    por_nome = {nome_de(v): k for k, v in (presets_atuais or {}).items() if nome_de(v)}
    out = copy.deepcopy(protos)
    for p in out:
        for st in p.get("steps", []) or []:
            for c in st.get("cells", []) or []:
                if not isinstance(c, dict):
                    continue
                v = str(c.get("window") or "")
                if not v or "/" in v or v not in (presets_arquivo or {}):
                    continue
                d = presets_arquivo[v]
                nome = nome_de(d)
                if nome and nome in por_nome:
                    c["window"] = por_nome[nome]
                elif isinstance(d, (list, tuple)) and len(d) >= 3:
                    c["window"] = f"{d[1]:g}/{d[2]:g}"
    return out
