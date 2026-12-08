"""Medidas ortopédicas por pontos guiados (0.100.178, ideia do manual do MedDream).

Cada medida é uma lista de pontos com nome; o médico clica um de cada vez e o rótulo diz qual é o
próximo. Com todos os pontos, as contas saem daqui — sem Qt, em milímetros (o espaçamento do pixel
entra antes de qualquer ângulo, para não torcer o ângulo em imagem com pixel não quadrado).

- **TT-TG** (TC/RM axial do joelho): linha condilar posterior (2 pontos), sulco troclear (TG) e
  tuberosidade tibial (TT). A distância é a componente TG→TT paralela à linha condilar. O TT pode
  ser marcado em outro corte da mesma série (a medida acompanha o corte — é a sobreposição que se
  faz à mão).
- **Membro inferior** (panorâmica em carga): centros do quadril, do joelho e do tornozelo e as
  linhas articulares do fêmur e da tíbia. Ângulo HKA (varo/valgo), desvio do eixo mecânico (MAD),
  mLDFA, mMPTA, JLCA e comprimentos.
- **Osteotomia tibial alta** (Miniaci): quadril, tornozelo, bordas do platô, ponto de dobradiça e
  início do corte. Ângulo de correção para a linha de carga passar no ponto de Fujisawa (62,5% do
  platô, a partir da borda medial) e a abertura da cunha.
- **Arco do pé** (perfil em carga): ângulo de Costa-Bartani, inclinação do calcâneo e altura do
  arco.
- **Equilíbrio sagital** (perfil da coluna inteira): SVA, inclinação sacral (SS), versão pélvica
  (PT) e incidência pélvica (PI).

Os números são ajuda para o laudo: a posição dos pontos é do médico, e a imagem tem de estar de pé
(vertical da tela = vertical do paciente) nas medidas que usam a horizontal ou a vertical.
"""
from __future__ import annotations

import math

PONTOS: dict[str, list[str]] = {
    "tttg": ["linha condilar posterior: côndilo medial", "linha condilar posterior: côndilo lateral",
             "fundo do sulco troclear (TG)", "tuberosidade tibial (TT)"],
    "membro": ["centro da cabeça femoral", "centro do joelho", "centro do tornozelo (tálus)",
               "linha articular do fêmur: côndilo medial", "linha articular do fêmur: côndilo lateral",
               "platô tibial: borda medial", "platô tibial: borda lateral"],
    "hto": ["centro da cabeça femoral", "centro do tornozelo (tálus)", "platô tibial: borda medial",
            "platô tibial: borda lateral", "ponto de dobradiça (lateral)", "início do corte (cortical medial)"],
    "arco_pe": ["calcâneo: ponto mais baixo da tuberosidade", "calcâneo: ponto ântero-inferior",
                "ponto mais baixo da articulação talonavicular", "sesamoide do 1º metatarso (ponto mais baixo)"],
    "balanco": ["centro do corpo de C7", "S1: canto póstero-superior", "S1: canto ântero-superior",
                "centro das cabeças femorais (ponto médio)"],
}
NOMES = {"tttg": "TT-TG", "membro": "Eixos do membro inferior", "hto": "Osteotomia tibial alta (Miniaci)",
         "arco_pe": "Arco do pé (pé plano)", "balanco": "Equilíbrio sagital da coluna"}
#: medidas cujos pontos podem vir de cortes diferentes da mesma série
ENTRE_CORTES = {"tttg"}
FUJISAWA = 0.625


def _mm(p, sp):
    rs, cs = sp or (1.0, 1.0)
    return (float(p[0]) * cs, float(p[1]) * rs)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _norma(v):
    return math.hypot(v[0], v[1])


def _ang(v1, v2) -> float:
    """Ângulo (0–180°) entre dois vetores."""
    n = _norma(v1) * _norma(v2)
    if n == 0:
        return 0.0
    c = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / n))
    return math.degrees(math.acos(c))


def _cruz(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _dist_reta(p, a, b) -> float:
    """Distância do ponto p à reta a–b (sem sinal)."""
    d = _sub(b, a)
    n = _norma(d)
    return abs(_cruz(d, _sub(p, a))) / n if n else _norma(_sub(p, a))


def faltam(kind: str, n: int) -> str | None:
    """O nome do próximo ponto a clicar, ou None quando a medida está completa."""
    nomes = PONTOS.get(kind) or []
    return nomes[n] if n < len(nomes) else None


def segmentos(kind: str, pts) -> list[tuple[int, int]]:
    """Pares de índices a ligar por linha (desenho e clique sobre a medida)."""
    n = len(pts)
    s = {"tttg": [(0, 1), (2, 3)],
         "membro": [(0, 1), (1, 2), (0, 2), (3, 4), (5, 6)],
         "hto": [(0, 1), (2, 3), (4, 5), (4, 1)],
         "arco_pe": [(0, 2), (2, 3), (0, 3), (0, 1)],
         "balanco": [(1, 2), (3, 1), (3, 2)]}.get(kind, [])
    return [(i, j) for i, j in s if i < n and j < n]


# ------------------------------------------------------------------ contas
def tttg(pts, sp) -> dict:
    c1, c2, tg, tt = (_mm(p, sp) for p in pts[:4])
    u = _sub(c2, c1)
    n = _norma(u) or 1.0
    d = _sub(tt, tg)
    return {"tttg_mm": abs((d[0] * u[0] + d[1] * u[1]) / n)}


def membro(pts, sp) -> dict:
    h, k, a, fm, fl, tm, tl = (_mm(p, sp) for p in pts[:7])
    out: dict = {}
    hka = _ang(_sub(h, k), _sub(a, k))                 # 180 = membro reto
    desvio = 180.0 - hka
    lado = _sub(fl, fm)                                 # para o lado lateral
    # joelho do lado lateral da linha quadril–tornozelo = a linha de carga passa medial = varo
    s_k = _cruz(_sub(a, h), _sub(k, h))
    s_l = _cruz(_sub(a, h), lado)
    varo = (s_k * s_l) > 0
    out["hka"] = desvio
    out["hka_tipo"] = "neutro" if desvio < 0.5 else ("varo" if varo else "valgo")
    out["mad_mm"] = _dist_reta(k, h, a)
    out["mad_lado"] = "medial" if varo else "lateral"
    out["mldfa"] = _ang(_sub(h, k), _sub(fl, fm))
    out["mmpta"] = _ang(_sub(a, k), _sub(tm, tl))
    out["jlca"] = min(_ang(_sub(fl, fm), _sub(tl, tm)), 180 - _ang(_sub(fl, fm), _sub(tl, tm)))
    out["femur_mm"] = _norma(_sub(k, h))
    out["tibia_mm"] = _norma(_sub(a, k))
    out["membro_mm"] = _norma(_sub(a, h))
    return out


def _intersecao_param(p0, p1, q0, q1):
    """t ao longo de p0→p1 onde a reta cruza a reta q0–q1 (None se paralelas)."""
    d, e = _sub(p1, p0), _sub(q1, q0)
    den = _cruz(d, e)
    if abs(den) < 1e-9:
        return None
    return _cruz(_sub(q0, p0), e) / den


def hto(pts, sp, alvo: float = FUJISAWA) -> dict:
    h, a, pm, pl, dob, corte = (_mm(p, sp) for p in pts[:6])
    out: dict = {"alvo_pct": alvo * 100}
    t = _intersecao_param(pm, pl, h, a)                 # onde a linha de carga cruza o platô (0 = medial)
    out["carga_pct"] = None if t is None else t * 100
    w = (pm[0] + alvo * (pl[0] - pm[0]), pm[1] + alvo * (pl[1] - pm[1]))
    # tornozelo novo: na reta quadril→W, à mesma distância da dobradiça que o tornozelo de hoje
    r = _norma(_sub(a, dob))
    d = _sub(w, h)
    dn = _norma(d) or 1.0
    u = (d[0] / dn, d[1] / dn)
    f = _sub(h, dob)
    b = f[0] * u[0] + f[1] * u[1]
    c = f[0] ** 2 + f[1] ** 2 - r * r
    disc = b * b - c
    if disc < 0:
        out["erro"] = "a linha pelo alvo não alcança o arco do tornozelo (confira a dobradiça)"
        return out
    s = -b + math.sqrt(disc)                            # a solução mais distal
    a2 = (h[0] + s * u[0], h[1] + s * u[1])
    alfa = _ang(_sub(a, dob), _sub(a2, dob))
    out["correcao"] = alfa
    out["cunha_mm"] = 2 * _norma(_sub(corte, dob)) * math.sin(math.radians(alfa) / 2)
    out["tornozelo_novo"] = a2
    return out


def arco_pe(pts, sp) -> dict:
    c, ci, n, s = (_mm(p, sp) for p in pts[:4])
    return {"costa_bartani": _ang(_sub(c, n), _sub(s, n)),
            "pitch": _ang(_sub(ci, c), _sub(s, c)),
            "altura_mm": _dist_reta(n, c, s),
            "comprimento_mm": _norma(_sub(s, c))}


def balanco(pts, sp) -> dict:
    c7, sp_, sa, fh = (_mm(p, sp) for p in pts[:4])
    frente = 1.0 if sa[0] >= sp_[0] else -1.0           # para onde fica a frente do paciente na tela
    m = ((sp_[0] + sa[0]) / 2, (sp_[1] + sa[1]) / 2)
    placa = _sub(sa, sp_)
    ss = math.degrees(math.atan2(abs(placa[1]), abs(placa[0])))
    # PT: positivo quando o meio do platô sacral fica atrás do eixo das cabeças femorais
    atras = (fh[0] - m[0]) * frente
    pt = math.degrees(math.atan2(atras, fh[1] - m[1])) if fh[1] != m[1] else 0.0
    normal = (-placa[1], placa[0])
    if normal[1] < 0:                                    # a normal que entra no sacro (para baixo)
        normal = (-normal[0], -normal[1])
    pi = _ang(normal, _sub(fh, m))
    return {"sva_mm": (c7[0] - sp_[0]) * frente, "ss": ss, "pt": pt, "pi": pi}


CONTAS = {"tttg": tttg, "membro": membro, "hto": hto, "arco_pe": arco_pe, "balanco": balanco}


def calcular(kind: str, pts, sp, meta: dict | None = None) -> dict | None:
    if kind not in CONTAS or len(pts) < len(PONTOS[kind]):
        return None
    if kind == "hto":
        return hto(pts, sp, float((meta or {}).get("alvo", FUJISAWA)))
    return CONTAS[kind](pts, sp)


def rotulos(kind: str, pts, sp, meta: dict | None = None) -> list[str]:
    """O texto ao lado da medida: o próximo ponto a clicar ou os resultados."""
    prox = faltam(kind, len(pts))
    if prox is not None:
        return [f"{NOMES[kind]}: clique {prox} ({len(pts) + 1}/{len(PONTOS[kind])})"]
    r = calcular(kind, pts, sp, meta) or {}
    un = "mm" if sp else "px"
    if kind == "tttg":
        v = r["tttg_mm"]
        nota = " (aumentada: ≥ 20 mm)" if sp and v >= 20 else (" (limítrofe: 15–20 mm)" if sp and v >= 15 else "")
        return [f"TT-TG {v:.1f} {un}{nota}"]
    if kind == "membro":
        tipo = r["hka_tipo"]
        out = [f"HKA {r['hka']:.1f}° {tipo}" if tipo != "neutro" else "HKA 0° (neutro)",
               f"MAD {r['mad_mm']:.1f} {un} {r['mad_lado']}",
               f"mLDFA {r['mldfa']:.1f}°  mMPTA {r['mmpta']:.1f}°  JLCA {r['jlca']:.1f}°",
               f"Fêmur {r['femur_mm']:.0f}  Tíbia {r['tibia_mm']:.0f}  Membro {r['membro_mm']:.0f} {un}"]
        return out
    if kind == "hto":
        out = []
        if r.get("carga_pct") is not None:
            out.append(f"Linha de carga hoje: {r['carga_pct']:.0f}% do platô (medial → lateral)")
        if r.get("erro"):
            return out + [f"HTO: {r['erro']}"]
        out.append(f"Correção {r['correcao']:.1f}° (alvo {r['alvo_pct']:.1f}%)")
        out.append(f"Abertura da cunha {r['cunha_mm']:.1f} {un}")
        return out
    if kind == "arco_pe":
        cb = r["costa_bartani"]
        nota = " (pé plano > 130°)" if cb > 130 else (" (pé cavo < 115°)" if cb < 115 else "")
        return [f"Costa-Bartani {cb:.1f}°{nota}", f"Inclinação do calcâneo {r['pitch']:.1f}°",
                f"Altura do arco {r['altura_mm']:.1f} {un}"]
    if kind == "balanco":
        return [f"SVA {r['sva_mm']:+.1f} {un}" + (" (desequilíbrio > 50 mm)" if sp and r["sva_mm"] > 50 else ""),
                f"PI {r['pi']:.1f}°  PT {r['pt']:.1f}°  SS {r['ss']:.1f}°"]
    return []
