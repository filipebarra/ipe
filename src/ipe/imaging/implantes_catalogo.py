"""Biblioteca de implantes por marca e linha (0.100.174), para o implante virtual da odontologia.

Pedido dele (04/12/2026): "cadastre você o máximo que achar interessante". Cada linha traz diâmetros e
comprimentos **nominais** de catálogo. `fonte` é o documento do fabricante consultado; quando vazia, a linha foi
montada de conhecimento geral e está marcada `conferir=True` — tem de ser conferida no catálogo antes de valer
para planejamento. O comprimento real pode diferir do nominal (ex.: Nobel avisa que o NobelActive é 0,5 mm mais
curto que o nome e o NobelReplace CC 0,6 mm mais longo). O implante virtual do Ipê é um cilindro com o diâmetro
maior: serve para distância ao canal e às estruturas de risco, não para guia cirúrgico.

O serviço cadastra as suas linhas (`app_setting` "implantes.cadastro"), que aparecem junto com estas.
"""
from __future__ import annotations

CHAVE_CADASTRO = "implantes.cadastro"

_STR = "https://shop.straumann.com/"

CATALOGO: list[dict] = [
    # ---------------- Neodent (Straumann Group)
    {"marca": "Neodent", "linha": "Grand Morse Helix", "conexao": "Cone Morse (GM)",
     "diametros": [3.5, 3.75, 4.0, 4.3, 5.0, 6.0], "comprimentos": [8, 10, 11.5, 13, 16, 18],
     "obs": "Ø6,0 só nos comprimentos curtos", "fonte": "https://shop.straumann.com/neodent/", "conferir": True},
    {"marca": "Neodent", "linha": "Grand Morse Helix Long", "conexao": "Cone Morse (GM)",
     "diametros": [3.75], "comprimentos": [20, 22.5, 25], "obs": "", "fonte": "https://shop.straumann.com/neodent/",
     "conferir": True},
    {"marca": "Neodent", "linha": "Grand Morse Drive", "conexao": "Cone Morse (GM)",
     "diametros": [3.5, 4.3, 5.0], "comprimentos": [8, 10, 11.5, 13, 16], "obs": "", "fonte": "", "conferir": True},
    {"marca": "Neodent", "linha": "Titamax Cortical", "conexao": "Hexágono externo / Cone Morse",
     "diametros": [3.75, 4.0, 5.0], "comprimentos": [7, 9, 11, 13, 15, 17], "obs": "", "fonte": "", "conferir": True},
    # ---------------- Straumann
    {"marca": "Straumann", "linha": "Bone Level Tapered (BLT)", "conexao": "CrossFit (SC/NC/RC)",
     "diametros": [2.9, 3.3, 4.1, 4.8], "comprimentos": [8, 10, 12, 14, 16, 18],
     "obs": "Ø2,9 (SC) em 10, 12 e 14 mm, só Roxolid", "fonte": _STR, "conferir": False},
    {"marca": "Straumann", "linha": "Bone Level (BL)", "conexao": "CrossFit (NC/RC)",
     "diametros": [3.3, 4.1, 4.8], "comprimentos": [8, 10, 12, 14], "obs": "", "fonte": _STR, "conferir": True},
    {"marca": "Straumann", "linha": "BLX", "conexao": "TorcFit (RB/WB)",
     "diametros": [3.75, 4.0, 4.5, 5.0, 5.5, 6.5], "comprimentos": [6, 8, 10, 12, 14, 16, 18], "obs": "",
     "fonte": "", "conferir": True},
    {"marca": "Straumann", "linha": "Tissue Level Standard Plus", "conexao": "synOcta (NN/RN/WN)",
     "diametros": [3.3, 4.1, 4.8], "comprimentos": [6, 8, 10, 12, 14], "obs": "", "fonte": "", "conferir": True},
    # ---------------- Nobel Biocare
    {"marca": "Nobel Biocare", "linha": "NobelActive", "conexao": "Cônica interna (NP/RP/WP)",
     "diametros": [3.0, 3.5, 4.3, 5.0, 5.5], "comprimentos": [7, 8.5, 10, 11.5, 13, 15, 18],
     "obs": "comprimento real 0,5 mm menor que o nominal; Ø3,0 de 10 a 15 mm; Ø5,5 (WP) até 15 mm",
     "fonte": "https://www.nobelbiocare.com/", "conferir": False},
    {"marca": "Nobel Biocare", "linha": "NobelParallel Conical Connection", "conexao": "Cônica interna (NP/RP/WP)",
     "diametros": [3.75, 4.3, 5.0, 5.5], "comprimentos": [7, 8.5, 10, 11.5, 13, 15, 18], "obs": "",
     "fonte": "https://www.nobelbiocare.com/", "conferir": False},
    {"marca": "Nobel Biocare", "linha": "NobelReplace Conical Connection", "conexao": "Cônica interna (NP/RP)",
     "diametros": [3.5, 4.3, 5.0], "comprimentos": [8, 10, 11.5, 13, 16],
     "obs": "comprimento real 0,6 mm maior que o nominal", "fonte": "https://www.nobelbiocare.com/", "conferir": False},
    # ---------------- Dentsply Sirona
    {"marca": "Dentsply Sirona", "linha": "Astra Tech Implant EV", "conexao": "EV (XS/S/M/L/XL)",
     "diametros": [3.0, 3.6, 4.2, 4.8, 5.4], "comprimentos": [6, 8, 9, 11, 13, 15, 17],
     "obs": "Ø3,0 de 8 a 15 mm; 6 mm só nos retos", "fonte": "https://www.dentsplysirona.com/", "conferir": False},
    {"marca": "Dentsply Sirona", "linha": "Astra Tech Implant EV Profile", "conexao": "EV",
     "diametros": [4.2, 4.8], "comprimentos": [8, 9, 11, 13, 15, 17], "obs": "para rebordo inclinado",
     "fonte": "https://www.dentsplysirona.com/", "conferir": False},
    {"marca": "Dentsply Sirona", "linha": "Ankylos C/X", "conexao": "TissueCare cônica",
     "diametros": [3.5, 4.5, 5.5, 7.0], "comprimentos": [6.6, 8, 9.5, 11, 14, 17], "obs": "", "fonte": "",
     "conferir": True},
    # ---------------- S.I.N. (Brasil)
    {"marca": "S.I.N.", "linha": "Strong SW", "conexao": "HE / HI / Cone Morse",
     "diametros": [3.5, 3.75, 3.8, 4.5, 5.0], "comprimentos": [7, 8.5, 10, 11.5, 13, 15, 18, 20, 22, 24],
     "obs": "18–24 mm conforme a conexão", "fonte": "https://www.sinimplantsystem.com/", "conferir": False},
    {"marca": "S.I.N.", "linha": "Strong SW Plus", "conexao": "HE / HI / Cone Morse",
     "diametros": [3.5, 3.75, 3.8, 4.5, 5.0], "comprimentos": [7, 8.5, 10, 11.5, 13, 15], "obs": "HAnano",
     "fonte": "https://www.sinimplantsystem.com/", "conferir": False},
    {"marca": "S.I.N.", "linha": "Unitite", "conexao": "Cone Morse",
     "diametros": [3.5, 4.3, 5.0], "comprimentos": [7, 8.5, 10, 11.5, 13, 15], "obs": "", "fonte": "",
     "conferir": True},
    {"marca": "S.I.N.", "linha": "Epikut", "conexao": "Cone Morse / HE",
     "diametros": [3.5, 3.8, 4.5, 5.0], "comprimentos": [7, 8.5, 10, 11.5, 13, 15], "obs": "", "fonte": "",
     "conferir": True},
    # ---------------- outras nacionais
    {"marca": "Conexão", "linha": "Torque Type / Flash", "conexao": "HE / Cone Morse",
     "diametros": [3.5, 3.75, 4.0, 5.0], "comprimentos": [7, 8.5, 10, 11.5, 13, 15], "obs": "", "fonte": "",
     "conferir": True},
    {"marca": "Implacil De Bortoli", "linha": "Maestro / Due Cone", "conexao": "HE / Cone Morse",
     "diametros": [3.5, 3.75, 4.0, 4.5, 5.0], "comprimentos": [7, 8, 9, 11, 13, 15], "obs": "", "fonte": "",
     "conferir": True},
    {"marca": "Bionnovation", "linha": "Biomorse / Duo", "conexao": "Cone Morse",
     "diametros": [3.5, 4.0, 4.5, 5.0], "comprimentos": [7, 8.5, 10, 11.5, 13, 15], "obs": "", "fonte": "",
     "conferir": True},
    {"marca": "Titanium Fix", "linha": "Cone Morse", "conexao": "Cone Morse",
     "diametros": [3.5, 3.75, 4.0, 5.0], "comprimentos": [8, 9, 11, 13, 15], "obs": "", "fonte": "", "conferir": True},
    # ---------------- importadas comuns
    {"marca": "Osstem", "linha": "TSIII SA", "conexao": "Hexágono interno cônico 11°",
     "diametros": [3.5, 4.0, 4.5, 5.0, 6.0, 7.0], "comprimentos": [7, 8.5, 10, 11.5, 13],
     "obs": "faixa do fabricante: Ø3–7 mm, 6–13 mm", "fonte": "https://www.osstem.com/", "conferir": True},
    {"marca": "Zimmer Biomet", "linha": "Tapered Screw-Vent (TSV)", "conexao": "Hexágono interno",
     "diametros": [3.7, 4.1, 4.7, 6.0], "comprimentos": [8, 10, 11.5, 13, 16], "obs": "", "fonte": "",
     "conferir": True},
    {"marca": "BioHorizons", "linha": "Tapered Pro", "conexao": "Cônica interna",
     "diametros": [3.0, 3.5, 3.8, 4.2, 4.6, 5.2], "comprimentos": [7.5, 9, 10.5, 12, 15, 18], "obs": "",
     "fonte": "", "conferir": True},
    {"marca": "MIS", "linha": "C1", "conexao": "Cônica (CS)",
     "diametros": [3.3, 3.75, 4.2, 5.0], "comprimentos": [8, 10, 11.5, 13, 16], "obs": "", "fonte": "",
     "conferir": True},
    {"marca": "MegaGen", "linha": "AnyRidge", "conexao": "Cônica interna",
     "diametros": [3.5, 4.0, 4.5, 5.0, 5.5, 6.0], "comprimentos": [7, 8.5, 10, 11.5, 13, 15], "obs": "",
     "fonte": "", "conferir": True},
]


def todas(cadastro: list | None = None) -> list[dict]:
    """As linhas de fábrica e as do serviço (as do serviço primeiro, marcadas `servico=True`)."""
    proprias = []
    for d in cadastro or []:
        try:
            proprias.append({"marca": str(d["marca"]), "linha": str(d["linha"]), "conexao": str(d.get("conexao", "")),
                             "diametros": sorted(float(x) for x in d["diametros"]),
                             "comprimentos": sorted(float(x) for x in d["comprimentos"]),
                             "obs": str(d.get("obs", "")), "fonte": "cadastro do serviço", "conferir": False,
                             "servico": True})
        except (KeyError, TypeError, ValueError):
            continue
    return proprias + [dict(x) for x in CATALOGO]


def marcas(linhas: list[dict]) -> list[str]:
    vistas = []
    for x in linhas:
        if x["marca"] not in vistas:
            vistas.append(x["marca"])
    return vistas


def numeros(texto: str) -> list[float]:
    """"3,5; 4.0 4,3" → [3.5, 4.0, 4.3]."""
    import re
    out = []
    for p in re.split(r"[;\s/]+|,(?=\s)", texto.strip()):
        p = p.strip().replace(",", ".")
        if not p:
            continue
        try:
            v = float(p)
        except ValueError:
            continue
        if v > 0:
            out.append(v)
    return sorted(set(out))


def rotulo(linha: dict, diametro: float, comprimento: float) -> str:
    return f"{linha['marca']} {linha['linha']} Ø{diametro:g}×{comprimento:g}"
