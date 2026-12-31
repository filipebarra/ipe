"""Qualidade do posicionamento na mamografia (0.100.198, fase 1 do plano "plano-posicionamento-mamografia").

Pedido dele (29/12/2026): avaliar o posicionamento em MLO e CC, em 2D e tomossíntese, com cada critério medido e a
nota PGMI derivada com a regra à mostra; painel por técnico depois; **não vai ao laudo**.

Fase 1 — **detecção clássica** (sem modelo treinado; decisão dele, 29/12/2026: os modelos abertos não publicam os
pesos). Tudo em numpy, numa cópia reduzida da imagem (~`ALTURA` pixels), com a parede torácica virada para a esquerda:

- **contorno da mama**: em cada linha, a faixa de tecido que começa na parede torácica (limiar de Otsu); letreiros e
  marcadores ficam de fora porque não encostam na parede; o comprimento da faixa é suavizado (mediana);
- **peitoral (MLO)**: a reta que vai da borda de cima (x = a) à borda da parede (y = b) e melhor separa o triângulo
  claro do peitoral da faixa logo depois dele (busca em grade, depois refinada);
- **mamilo**: na CC, o ponto mais anterior do contorno; na MLO, o ponto do contorno mais distante da reta do peitoral;
- **PNL**: na MLO, do mamilo perpendicular ao peitoral; na CC, do mamilo até a borda da parede (horizontal).

Critérios (provisórios até a validação com os exames dele; cada um diz a regra):
- MLO: **peitoral até a altura da PNL** (maior), **tecido cortado embaixo** (maior), **ângulo do peitoral** 20–35°
  (aceitável 15–45°; menor), **possível mama caída** (menor). Largura do peitoral na axila: só informada.
- CC: **regra dos 10 mm** — PNL da CC ≥ PNL da MLO do mesmo lado − 10 mm (maior); **tecido cortado** em cima/embaixo
  (medial/lateral; maior).
- Nota por imagem: nenhuma falha → P; uma menor → G; uma maior ou duas menores → M; duas maiores ou mais → I. O exame
  fica com a pior das imagens.

Os pontos ficam guardados em pixels da imagem original; corrigi-los (arrastar na janela) refaz as medidas sem detectar
de novo (`refazer`). A medida fica em `revisao_ia` (módulo "posicionamento"), como a densidade e a calcificação.
"""
from __future__ import annotations

import json
import logging
import math

import numpy as np

log = logging.getLogger(__name__)

MODULO = "posicionamento"
VERSAO = 1
ALTURA = 512                     # altura da cópia reduzida em que se detecta
PGMI = ("P", "G", "M", "I")
NOMES_PGMI = {"P": "Perfeita", "G": "Boa", "M": "Moderada", "I": "Inadequada"}
REGRA_PGMI = ("Nota: nenhuma falha → P; uma falha menor → G; uma falha maior ou duas menores → M; "
              "duas maiores ou mais → I. O exame fica com a pior imagem.")
ANGULO_BOM = (20.0, 35.0)
ANGULO_ACEITAVEL = (15.0, 45.0)
TOLERANCIA_10MM = 10.0
CORTE_FRACAO = 0.20              # o contorno encostando na borda numa faixa > 20% da profundidade da mama = cortado
CAIDA_MM = 20.0                  # o ponto mais anterior > 20 mm abaixo do mamilo = possível mama caída
CENTRO_PCT = 25.0                # CC: o mamilo até 25% da meia-altura da base (parede) fora do eixo = centrado (provisório)

#: fase 2 (0.100.198): critérios que o médico marca olhando (sim/não). Sem resposta, "a marcar" — não conta na nota.
#: As marcações dele são também o rótulo para treinar os classificadores da fase 4.
VISUAIS = (
    {"id": "sulco", "nome": "Sulco inframamário visível e aberto", "incidencias": ("MLO",), "gravidade": "menor"},
    {"id": "peitoral_formato", "nome": "Peitoral largo e convexo", "incidencias": ("MLO",), "gravidade": "menor"},
    {"id": "mamilo_perfil", "nome": "Mamilo de perfil", "incidencias": ("MLO", "CC"), "gravidade": "menor"},
    {"id": "dobras", "nome": "Sem dobras de pele", "incidencias": ("MLO", "CC"), "gravidade": "menor"},
    {"id": "movimento", "nome": "Sem borramento por movimento", "incidencias": ("MLO", "CC"), "gravidade": "maior"},
    # 31/12/2026, pedido do Filipe
    {"id": "gordura_posterior", "nome": "Gordura retroglandular (posterior) incluída", "incidencias": ("CC",),
     "gravidade": "menor"},
    {"id": "peitoral_cc", "nome": "Peitoral visível na CC", "incidencias": ("CC",), "gravidade": "menor"},
    {"id": "peitoral_menor", "nome": "Peitoral menor visível", "incidencias": ("MLO",), "gravidade": "menor"},
)
#: "info": registrado e contado na validação, mas não entra na nota PGMI. Os dois de peitoral começaram assim e
#: passaram a "menor" a pedido do Filipe (31/12/2026).
GEOMETRICOS = ("peitoral_pnl", "angulo", "corte_baixo", "caida", "regra_10mm", "corte_cima", "mamilo_centrado")
PONTOS = ("mamilo", "peitoral_topo", "peitoral_base")


def visuais_da(incidencia: str) -> list[dict]:
    return [v for v in VISUAIS if incidencia in v["incidencias"]]


# ------------------------------------------------------------------ preparo
def _otsu(a8: np.ndarray) -> float:
    h = np.bincount(a8.ravel(), minlength=256).astype(np.float64)
    p = h / max(h.sum(), 1)
    w = np.cumsum(p)
    mu = np.cumsum(p * np.arange(256))
    mt = mu[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        s = (mt * w - mu) ** 2 / (w * (1 - w))
    s[~np.isfinite(s)] = 0
    return float(np.argmax(s))


def _caixa(a: np.ndarray, r: int) -> np.ndarray:
    """Média em janela (2r+1)² — integral, sem scipy."""
    if r <= 0:
        return a.astype(np.float32)
    p = np.pad(a.astype(np.float64), r, mode="edge")
    c = p.cumsum(0).cumsum(1)
    c = np.pad(c, ((1, 0), (1, 0)))
    k = 2 * r + 1
    s = c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]
    return (s / (k * k)).astype(np.float32)


def _mediana1d(v: np.ndarray, r: int) -> np.ndarray:
    if r <= 0 or v.size < 3:
        return v
    p = np.pad(v, r, mode="edge")
    janelas = np.lib.stride_tricks.sliding_window_view(p, 2 * r + 1)
    return np.median(janelas, axis=1)


def preparar(img8: np.ndarray, parede: str = "") -> dict:
    """Reduz, põe a parede à esquerda e acha o contorno. {"peq", "k", "inverteu", "faixa"(comprimento por linha)}."""
    from ipe.imaging.mammo import chest_wall_side
    k = max(1, int(math.ceil(img8.shape[0] / ALTURA)))
    peq = img8[::k, ::k].astype(np.float32)
    parede = parede or chest_wall_side(img8) or "left"
    inverteu = parede == "right"
    if inverteu:
        peq = peq[:, ::-1]
    suave = _caixa(peq, 1)
    t = _otsu(np.clip(suave, 0, 255).astype(np.uint8))
    tecido = suave > max(t * 0.6, 8.0)          # 0.6 × Otsu: pega a gordura da borda (a pele fica mais escura)
    faixa = np.zeros(peq.shape[0], np.float32)
    for y in range(peq.shape[0]):
        lin = tecido[y]
        if not lin[:3].any():
            continue
        fora = np.nonzero(~lin)[0]
        faixa[y] = fora[0] if fora.size else lin.size
    faixa = _mediana1d(faixa, max(2, peq.shape[0] // 100)).astype(np.float32)
    return {"peq": peq, "suave": suave, "k": k, "inverteu": inverteu, "faixa": faixa,
            "forma": tuple(int(x) for x in img8.shape)}


# ------------------------------------------------------------------ detecção
def achar_peitoral(p: dict) -> dict | None:
    """Reta do peitoral na MLO, em pixels da cópia reduzida (parede à esquerda): {"a": x no topo, "b": y na parede,
    "contraste"}. None se não houver um triângulo claro convincente."""
    img, faixa = p["suave"], p["faixa"]
    h, w = img.shape
    linhas_com_mama = np.nonzero(faixa > 0)[0]
    if linhas_com_mama.size < h * 0.3:
        return None
    topo = int(linhas_com_mama[0])
    larg_topo = float(np.max(faixa[topo:topo + max(3, h // 20)])) if faixa[topo:].size else 0
    if larg_topo < 5:
        return None
    yy, xx = np.mgrid[0:h, 0:w]
    dentro_mama = xx < faixa[:, None]

    def nota(a, b):
        # lado da reta: x/a + (y - topo)/b < 1 é o triângulo do peitoral
        f = xx / a + (yy - topo) / b
        tri = (f < 1.0) & dentro_mama & (yy >= topo)
        banda = (f >= 1.0) & (f < 1.35) & dentro_mama & (yy >= topo)
        if tri.sum() < 30 or banda.sum() < 30:
            return -1e9
        return float(img[tri].mean() - img[banda].mean())

    melhor = (-1e9, None, None)
    for a in np.linspace(larg_topo * 0.12, larg_topo * 0.95, 18):
        for b in np.linspace((h - topo) * 0.12, (h - topo) * 0.98, 22):
            s = nota(a, b)
            if s > melhor[0]:
                melhor = (s, a, b)
    s, a, b = melhor
    if a is None:
        return None
    for passo in (0.06, 0.025):                       # refina em volta do melhor
        for da in (-2, -1, 0, 1, 2):
            for db in (-2, -1, 0, 1, 2):
                a2, b2 = a * (1 + da * passo), b * (1 + db * passo)
                s2 = nota(a2, b2)
                if s2 > s:
                    s, a, b = s2, a2, b2
    if s < 6.0:                                       # menos de ~6 níveis de cinza de diferença: não é peitoral
        return None
    return {"a": float(a), "b": float(b), "topo": float(topo), "contraste": float(s)}


def achar_mamilo(p: dict, peitoral: dict | None = None) -> tuple[float, float] | None:
    """(x, y) do mamilo na cópia reduzida (parede à esquerda)."""
    faixa = p["faixa"]
    ys = np.nonzero(faixa > 0)[0]
    if ys.size < 10:
        return None
    if peitoral is None:
        m = float(faixa.max())
        perto = ys[faixa[ys] >= m - max(1.0, 0.01 * m)]
        y = float(np.median(perto))
        return float(faixa[int(round(y))]), y
    a, b, topo = peitoral["a"], peitoral["b"], peitoral["topo"]
    # distância de (faixa(y), y) à reta x/a + (y-topo)/b = 1
    n = math.hypot(1 / a, 1 / b)
    d = (faixa[ys] / a + (ys - topo) / b - 1) / n
    i = int(np.argmax(d))
    melhor = d[i]
    perto = ys[d >= melhor - max(1.0, 0.01 * melhor)]
    y = float(np.median(perto))
    return float(faixa[int(round(y))]), y


def _corte(p: dict, view: str) -> dict:
    """Tecido cortado: o contorno encostando na borda de cima/de baixo numa faixa grande."""
    faixa = p["faixa"]
    ys = np.nonzero(faixa > 0)[0]
    if ys.size == 0:
        return {}
    prof = float(faixa.max())
    h = faixa.size
    out = {}
    cima = float(faixa[0]) / prof if prof else 0
    baixo = float(faixa[h - 1]) / prof if prof else 0
    if view == "CC":
        out["cima"], out["baixo"] = cima, baixo
    else:                                             # MLO: em cima é a axila (encostar é normal)
        out["baixo"] = baixo
    return out


# ------------------------------------------------------------------ medidas
def _para_original(p: dict, x: float, y: float) -> list[float]:
    k = p["k"]
    if p["inverteu"]:
        x = (p["peq"].shape[1] - 1) - x
    return [float(x * k), float(y * k)]


def _para_peq(p: dict, x: float, y: float) -> tuple[float, float]:
    k = p["k"]
    x, y = x / k, y / k
    if p["inverteu"]:
        x = (p["peq"].shape[1] - 1) - x
    return x, y


def detectar(img8: np.ndarray, view: str, parede: str = "") -> dict:
    """Pontos e contorno de uma imagem. Pontos em pixels da imagem original."""
    p = preparar(img8, parede)
    out = {"inverteu": p["inverteu"], "k": p["k"], "corte": _corte(p, view)}
    pe = achar_peitoral(p) if view == "MLO" else None
    mam = achar_mamilo(p, pe)
    if mam:
        out["mamilo"] = _para_original(p, *mam)
    if pe:
        out["peitoral"] = _para_original(p, pe["a"], pe["topo"]) + _para_original(p, 0.0, pe["topo"] + pe["b"])
        out["contraste_peitoral"] = round(pe["contraste"], 1)
    # ponto mais anterior (para a mama caída)
    faixa = p["faixa"]
    if faixa.max() > 0:
        ya = float(np.median(np.nonzero(faixa >= faixa.max() - 1)[0]))
        out["anterior"] = _para_original(p, float(faixa.max()), ya)
        if view == "CC":                            # a base da mama na parede (para o mamilo centrado)
            ys = np.nonzero(faixa > 0)[0]
            out["base"] = [_para_original(p, 0.0, float(ys.min()))[1], _para_original(p, 0.0, float(ys.max()))[1]]
    out["parede"] = "right" if p["inverteu"] else "left"
    return out


def medir_pontos(det: dict, view: str, passo_mm: tuple[float, float]) -> dict:
    """Medidas a partir dos pontos (detectados ou corrigidos à mão). passo_mm = (linha, coluna) em mm por pixel."""
    sy, sx = float(passo_mm[0]), float(passo_mm[1])
    m: dict = {}
    mam = det.get("mamilo")
    if not mam:
        return m
    nx, ny = mam[0] * sx, mam[1] * sy
    if view == "MLO" and det.get("peitoral"):
        x1, y1, x2, y2 = det["peitoral"]
        ax, ay, bx, by = x1 * sx, y1 * sy, x2 * sx, y2 * sy
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        if L2 > 0:
            t = ((nx - ax) * dx + (ny - ay) * dy) / L2
            fx, fy = ax + t * dx, ay + t * dy
            m["pnl_mm"] = round(math.hypot(nx - fx, ny - fy), 1)
            m["pe_pnl"] = [fx / sx, fy / sy]
            m["t_pnl"] = round(t, 3)                  # 0 = topo do peitoral, 1 = onde ele termina
            m["peitoral_ate_pnl"] = bool(t <= 1.0)
            m["angulo_peitoral"] = round(math.degrees(math.atan2(abs(dx), abs(dy))), 1)
            m["largura_peitoral_mm"] = round(abs(dx), 1)
            m["comprimento_peitoral_mm"] = round(math.sqrt(L2), 1)
    elif view == "CC":
        parede_x = 0.0 if det.get("parede", "left") == "left" else None
        if parede_x is None:
            forma = det.get("forma") or [0, 0]
            parede_x = (forma[1] - 1) * sx
        m["pnl_mm"] = round(abs(nx - parede_x), 1)
        m["pe_pnl"] = [parede_x / sx, ny / sy]
    base = det.get("base")
    if view == "CC" and base and base[1] > base[0]:
        centro, meia = (base[0] + base[1]) / 2, (base[1] - base[0]) / 2
        desvio = mam[1] - centro
        m["desvio_mamilo_mm"] = round(abs(desvio) * sy, 1)
        m["desvio_mamilo_pct"] = round(100 * abs(desvio) / meia, 0)
        m["eixo_cc"] = [0.0 if det.get("parede", "left") == "left" else float((det.get("forma") or [0, 0])[1] - 1),
                        centro]
    ant = det.get("anterior")
    if view == "MLO" and ant:
        m["anterior_abaixo_mm"] = round((ant[1] - mam[1]) * sy, 1)
    return m


def criterios(view: str, m: dict, det: dict, pnl_mlo: float | None = None, visuais: dict | None = None) -> list[dict]:
    """Lista de critérios: {"id", "nome", "ok" (True/False/None = não medido), "valor", "regra", "gravidade"}."""
    c: list[dict] = []
    corte = det.get("corte") or {}
    if view == "MLO":
        if "peitoral_ate_pnl" in m:
            c.append({"id": "peitoral_pnl", "nome": "Peitoral até a altura da PNL", "gravidade": "maior",
                      "ok": m["peitoral_ate_pnl"],
                      "valor": "sim" if m["peitoral_ate_pnl"] else f"termina {abs(m['t_pnl'] - 1) * m.get('comprimento_peitoral_mm', 0):.0f} mm antes",
                      "regra": "a borda do peitoral desce até a PNL ou abaixo"})
            ang = m["angulo_peitoral"]
            c.append({"id": "angulo", "nome": "Ângulo do peitoral", "gravidade": "menor",
                      "ok": ANGULO_ACEITAVEL[0] <= ang <= ANGULO_ACEITAVEL[1], "valor": f"{ang:.0f}°",
                      "regra": f"{ANGULO_BOM[0]:.0f}–{ANGULO_BOM[1]:.0f}° com a vertical (aceitável "
                               f"{ANGULO_ACEITAVEL[0]:.0f}–{ANGULO_ACEITAVEL[1]:.0f}°)"})
        else:
            c.append({"id": "peitoral_pnl", "nome": "Peitoral até a altura da PNL", "gravidade": "maior", "ok": None,
                      "valor": "peitoral não encontrado", "regra": "a borda do peitoral desce até a PNL ou abaixo"})
        if "baixo" in corte:
            c.append({"id": "corte_baixo", "nome": "Tecido cortado embaixo", "gravidade": "maior",
                      "ok": corte["baixo"] <= CORTE_FRACAO, "valor": f"{corte['baixo'] * 100:.0f}% da profundidade",
                      "regra": f"a mama não encosta na borda de baixo (até {CORTE_FRACAO * 100:.0f}%)"})
        if "anterior_abaixo_mm" in m:
            v = m["anterior_abaixo_mm"]
            c.append({"id": "caida", "nome": "Possível mama caída", "gravidade": "menor", "ok": v <= CAIDA_MM,
                      "valor": f"{v:.0f} mm", "regra": f"o ponto mais anterior até {CAIDA_MM:.0f} mm abaixo do mamilo"})
    else:
        if pnl_mlo is not None and "pnl_mm" in m:
            dif = m["pnl_mm"] - pnl_mlo
            c.append({"id": "regra_10mm", "nome": "Regra dos 10 mm", "gravidade": "maior",
                      "ok": dif >= -TOLERANCIA_10MM, "valor": f"CC {m['pnl_mm']:.0f} mm × MLO {pnl_mlo:.0f} mm",
                      "regra": "PNL da CC ≥ PNL da MLO − 10 mm"})
        else:
            c.append({"id": "regra_10mm", "nome": "Regra dos 10 mm", "gravidade": "maior", "ok": None,
                      "valor": "sem a MLO do mesmo lado", "regra": "PNL da CC ≥ PNL da MLO − 10 mm"})
        if "desvio_mamilo_pct" in m:
            c.append({"id": "mamilo_centrado", "nome": "Mamilo centrado", "gravidade": "menor",
                      "ok": m["desvio_mamilo_pct"] <= CENTRO_PCT,
                      "valor": f"{m['desvio_mamilo_mm']:.0f} mm do eixo ({m['desvio_mamilo_pct']:.0f}%)",
                      "regra": f"o mamilo no eixo da mama: até {CENTRO_PCT:.0f}% da meia-altura da base na parede"})
        elif "mamilo" in det:
            c.append({"id": "mamilo_centrado", "nome": "Mamilo centrado", "gravidade": "menor", "ok": None,
                      "valor": "medir de novo", "regra": "medida antiga, sem a base da mama"})
        for borda, nome in (("cima", "Tecido cortado na borda de cima"), ("baixo", "Tecido cortado na borda de baixo")):
            if borda in corte:
                c.append({"id": f"corte_{borda}", "nome": nome, "gravidade": "maior",
                          "ok": corte[borda] <= CORTE_FRACAO, "valor": f"{corte[borda] * 100:.0f}% da profundidade",
                          "regra": f"a mama não encosta na borda (até {CORTE_FRACAO * 100:.0f}%)"})
    if "mamilo" not in det:
        c.insert(0, {"id": "mamilo", "nome": "Mamilo", "gravidade": "maior", "ok": None, "valor": "não encontrado",
                     "regra": "o mamilo precisa ser achado para medir a PNL"})
    visuais = visuais or {}
    for v in visuais_da(view):
        r = visuais.get(v["id"])
        c.append({"id": v["id"], "nome": v["nome"], "gravidade": v["gravidade"], "visual": True,
                  "ok": r if isinstance(r, bool) else None,
                  "valor": {True: "sim", False: "não"}.get(r, "a marcar") if isinstance(r, bool) else "a marcar",
                  "regra": "marcado pelo médico, olhando a imagem"})
    return c


def nota_pgmi(crit: list[dict]) -> str:
    maiores = sum(1 for c in crit if c["ok"] is False and c["gravidade"] == "maior")
    menores = sum(1 for c in crit if c["ok"] is False and c["gravidade"] == "menor")
    if maiores >= 2:
        return "I"
    if maiores == 1 or menores >= 2:
        return "M"
    if menores == 1:
        return "G"
    return "P"


def pior(notas) -> str:
    notas = [n for n in notas if n in PGMI]
    return max(notas, key=PGMI.index) if notas else ""


def escolhidas_padrao(imagens: list[dict], antes: dict | None = None) -> dict:
    """{incidência: SOP da imagem avaliada}. Com mais de uma imagem na incidência (a técnica repetiu), o médico escolhe
    qual vale (0.100.198); sem escolha, a última — normalmente a repetição boa. Uma escolha que não existe mais (o exame
    mudou) volta para a última."""
    antes = antes or {}
    out: dict[str, str] = {}
    for im in imagens:
        out[im["chave"]] = im.get("sop", "")
    sops = {(im["chave"], im.get("sop", "")) for im in imagens}
    for k, sop in antes.items():
        if (k, sop) in sops:
            out[k] = sop
    return out


def da_incidencia(imagens: list[dict], chave: str) -> list[dict]:
    return [im for im in imagens if im["chave"] == chave]


def avaliada(medida: dict, chave: str) -> dict | None:
    """A imagem da incidência que entra na nota do exame."""
    ims = da_incidencia(medida.get("imagens") or [], chave)
    if not ims:
        return None
    sop = (medida.get("escolhidas") or {}).get(chave)
    return next((im for im in ims if im.get("sop") == sop), ims[-1])


def avaliar(imagens: list[dict], escolhidas: dict | None = None, excluidas=None) -> dict:
    """Junta as imagens do exame: medidas, critérios (a regra dos 10 mm cruza CC e MLO do mesmo lado) e as notas.
    Todas as imagens são medidas (trocar a escolhida é imediato); a nota do exame, as falhas e a MLO da regra dos 10 mm
    vêm só das escolhidas, uma por incidência."""
    escolhidas = escolhidas_padrao(imagens, escolhidas)
    fora = set(excluidas or [])
    for im in imagens:
        im["excluida"] = im.get("sop", "") in fora
    vale = [im for im in imagens if escolhidas.get(im["chave"]) == im.get("sop", "") and not im["excluida"]]
    for im in imagens:
        im["medidas"] = medir_pontos(im.get("det") or {}, im["incidencia"], im["passo_mm"])
    pnl_mlo = {im["lado"]: im["medidas"].get("pnl_mm") for im in vale if im["incidencia"] == "MLO"}
    for im in imagens:
        im["criterios"] = criterios(im["incidencia"], im["medidas"], im.get("det") or {},
                                    pnl_mlo.get(im["lado"]) if im["incidencia"] == "CC" else None,
                                    im.get("visuais"))
        im["pgmi"] = nota_pgmi(im["criterios"]) if im.get("det", {}).get("mamilo") else ""
    falhas: dict[str, int] = {}
    for im in vale:
        for c in im["criterios"]:
            if c["ok"] is False and c["gravidade"] in ("maior", "menor"):
                falhas[c["nome"]] = falhas.get(c["nome"], 0) + 1
    return {"pgmi": pior(im["pgmi"] for im in vale), "falhas": falhas, "regra": REGRA_PGMI,
            "escolhidas": escolhidas, "excluidas": sorted(fora & {im.get("sop", "") for im in imagens})}


# ------------------------------------------------------------------ exame
def _passo(ds) -> tuple[float, float]:
    for kw in ("ImagerPixelSpacing", "PixelSpacing"):
        v = getattr(ds, kw, None)
        try:
            if v and len(v) >= 2 and float(v[0]) > 0:
                return float(v[0]), float(v[1])
        except (TypeError, ValueError):
            pass
    return 0.1, 0.1


def _oito_bits_tomo(ds) -> np.ndarray:
    """Tomossíntese sem 2D sintetizada: projeção de máxima intensidade de alguns cortes do terço central."""
    from pydicom.pixels import pixel_array

    from ipe.ai import calc_vascular as C
    n = int(getattr(ds, "NumberOfFrames", 1) or 1)
    idx = sorted({int(round(n * f)) for f in np.linspace(0.35, 0.65, 5)} & set(range(n)))
    pilha = None
    for i in idx:
        q = pixel_array(ds, index=i).astype(np.float32)
        pilha = q if pilha is None else np.maximum(pilha, q)
    if pilha is None:
        raise ValueError("tomossíntese sem quadros")

    class _D:                                        # o oito_bits espera um ds com pixel_array 2D
        pass
    d = _D()
    d.__dict__.update({k: getattr(ds, k) for k in ("PhotometricInterpretation", "WindowCenter", "WindowWidth",
                                                   "VOILUTFunction", "RescaleSlope", "RescaleIntercept")
                       if hasattr(ds, k)})
    d.pixel_array = pilha
    try:
        return C.oito_bits(d)
    except Exception:  # noqa: BLE001 - sem janela no arquivo: estica
        lo, hi = np.percentile(pilha, (1, 99.5))
        return np.clip((pilha - lo) * (255.0 / max(hi - lo, 1)), 0, 255).astype(np.uint8)


def imagens_do_exame(repo, study_uid: str) -> list[dict]:
    """As MLO e CC do exame (sem as complementares, a compressão localizada e a ampliação). 2D adquirida; sem ela, a 2D
    sintetizada; sem as duas, a tomossíntese (projeção dos cortes centrais)."""
    import pydicom

    from ipe.ai import calc_vascular as C
    from ipe.imaging import densidade_revisao as R
    lista = [dict(x, tipo="sintetica" if x["sintetica"] else "2D")
             for x in C.imagens_do_exame(repo, study_uid)
             if x["incidencia"] in ("CC", "MLO") and not x["extra"]]
    tem = {x["chave"] for x in lista}
    for f in repo.files_for_study(study_uid):
        if not f:
            continue
        try:
            ds = pydicom.dcmread(str(f), stop_before_pixels=True, force=True)
        except Exception:  # noqa: BLE001
            continue
        if str(getattr(ds, "Modality", "") or "").upper() != "MG":
            continue
        try:
            n = int(getattr(ds, "NumberOfFrames", 1) or 1)
        except (TypeError, ValueError):
            n = 1
        if not R.eh_tomo(ds, n):
            continue
        lado, inc = R._lado(ds), C._incidencia_livre(ds)
        if not lado or inc not in ("CC", "MLO") or f"{lado}-{inc}" in tem:
            continue
        tem.add(f"{lado}-{inc}")
        lista.append({"caminho": str(f), "sop": str(getattr(ds, "SOPInstanceUID", "") or ""), "chave": f"{lado}-{inc}",
                      "lado": lado, "incidencia": inc, "extra": False, "sintetica": False, "tipo": "tomo",
                      "modificadores": [], "serie": str(getattr(ds, "SeriesDescription", "") or "").strip(),
                      "aparelho": " ".join(x for x in (str(getattr(ds, "Manufacturer", "") or "").strip(),
                                                       str(getattr(ds, "ManufacturerModelName", "") or "").strip())
                                           if x)})
    ordem = ("R-CC", "L-CC", "R-MLO", "L-MLO")
    # a última de cada incidência (a repetida substitui a primeira) — mas todas ficam, a nota é da última
    lista.sort(key=lambda x: (ordem.index(x["chave"]) if x["chave"] in ordem else 9))
    return lista


def medir_imagem(ds, view: str, tipo: str = "2D") -> dict:
    from ipe.ai import calc_vascular as C
    img8 = _oito_bits_tomo(ds) if tipo == "tomo" else C.oito_bits(ds)
    det = detectar(img8, view)
    det["forma"] = [int(img8.shape[0]), int(img8.shape[1])]
    return det


def medir_exame(repo, study_uid: str, stop=None) -> dict:
    import pydicom
    imagens = []
    tecnicos, aparelhos = set(), set()
    for x in imagens_do_exame(repo, study_uid):
        if stop is not None and stop():
            break
        try:
            ds = pydicom.dcmread(x["caminho"], force=True)
            det = medir_imagem(ds, x["incidencia"], x["tipo"])
            erro = ""
        except Exception as e:  # noqa: BLE001
            log.warning("posicionamento: %s", x.get("chave"), exc_info=True)
            ds, det, erro = None, {}, str(e)
        tec = str(getattr(ds, "OperatorsName", "") or "").strip() if ds is not None else ""
        if tec:
            tecnicos.add(tec)
        if x.get("aparelho"):
            aparelhos.add(x["aparelho"])
        imagens.append({"chave": x["chave"], "lado": x["lado"], "incidencia": x["incidencia"], "sop": x["sop"],
                        "tipo": x["tipo"], "serie": x.get("serie", ""), "aparelho": x.get("aparelho", ""),
                        "tecnico": tec, "passo_mm": list(_passo(ds)) if ds is not None else [0.1, 0.1],
                        "det": det, "det_auto": json.loads(json.dumps(det)), "erro": erro})
    resumo = avaliar(imagens)
    return {"versao": VERSAO, "imagens": imagens, "tecnicos": sorted(tecnicos), "aparelhos": sorted(aparelhos),
            **resumo}


def refazer(medida: dict) -> dict:
    """Depois de corrigir pontos à mão: refaz medidas, critérios e notas."""
    medida = dict(medida)
    medida.update(avaliar(medida["imagens"], medida.get("escolhidas"), medida.get("excluidas")))
    return medida


def excluir(medida: dict, sop: str, sim: bool = True) -> dict:
    """Tira (ou põe de volta) uma imagem da análise: fora da nota do exame, das falhas e do relatório das técnicas
    (0.100.198). A imagem continua medida e à mostra."""
    medida = dict(medida)
    fora = set(medida.get("excluidas") or [])
    (fora.add if sim else fora.discard)(sop)
    medida["excluidas"] = sorted(fora)
    return refazer(medida)


def escolher(medida: dict, chave: str, sop: str) -> dict:
    """O médico escolhe qual imagem da incidência é avaliada; refaz a regra dos 10 mm e as notas."""
    medida = dict(medida)
    medida["escolhidas"] = dict(medida.get("escolhidas") or {}, **{chave: sop})
    return refazer(medida)


def mover_ponto(medida: dict, sop: str, chave: str, ponto: str, xy) -> dict:
    """Corrige um ponto ("mamilo", "peitoral_topo", "peitoral_base") de uma imagem e refaz tudo."""
    for im in medida["imagens"]:
        if (sop and im.get("sop") == sop) or (not sop and im["chave"] == chave):
            det = im.setdefault("det", {})
            if ponto == "mamilo":
                det["mamilo"] = [float(xy[0]), float(xy[1])]
            elif ponto in ("peitoral_topo", "peitoral_base"):
                pe = list(det.get("peitoral") or [xy[0], xy[1], xy[0], xy[1]])
                if ponto == "peitoral_topo":
                    pe[0], pe[1] = float(xy[0]), float(xy[1])
                else:
                    pe[2], pe[3] = float(xy[0]), float(xy[1])
                det["peitoral"] = pe
            det.setdefault("corrigidos", [])
            if ponto not in det["corrigidos"]:
                det["corrigidos"].append(ponto)
    return refazer(medida)


# ------------------------------------------------------------------ guardar
def guardada(repo, study_uid: str) -> dict | None:
    try:
        r = repo.revisao_ia(study_uid, MODULO)
    except Exception:  # noqa: BLE001
        log.debug("posicionamento guardado", exc_info=True)
        return None
    if not r or not r.get("dados"):
        return None
    try:
        d = json.loads(r["dados"])
    except ValueError:
        return None
    d["estado"] = r.get("estado") or "auto"
    if r.get("usuario"):
        d["revisor"] = r["usuario"]
    return d


def guardar(repo, study_uid: str, medida: dict, estado: str = "auto", usuario: str = "") -> None:
    """estado: "auto" (como a detecção deixou), "aceito" (conferido sem mudar) ou "editado" (pontos corrigidos)."""
    d = {k: v for k, v in medida.items() if k not in ("estado", "revisor")}
    repo.salvar_revisao_ia(study_uid, MODULO, estado, estado == "editado", usuario,
                           json.dumps(d, ensure_ascii=False, default=str))


def resumo_curto(m: dict) -> str:
    if not m or not m.get("imagens"):
        return "sem imagens MLO/CC"
    n = m.get("pgmi") or "?"
    falhas = m.get("falhas") or {}
    txt = f"PGMI {n} ({NOMES_PGMI.get(n, '?')})"
    if falhas:
        txt += " — " + "; ".join(f"{k} ({v})" for k, v in sorted(falhas.items(), key=lambda kv: -kv[1])[:3])
    return txt


# ------------------------------------------------------------------ fase 2: validação (0.100.198)
def marcar_visual(medida: dict, sop: str, criterio: str, valor) -> dict:
    """A resposta do médico a um critério visual (True = atende, False = não atende, None = a marcar)."""
    for im in medida.get("imagens") or []:
        if im.get("sop") == sop:
            v = dict(im.get("visuais") or {})
            if valor is None:
                v.pop(criterio, None)
            else:
                v[criterio] = bool(valor)
            im["visuais"] = v
    return refazer(medida)


def automatica(medida: dict) -> dict:
    """O que o Ipê diria sozinho: os pontos como a detecção achou, sem os critérios visuais. {"pgmi", "criterios":
    {sop: {id: ok}}} — para comparar com a avaliação do médico. Imagem sem os pontos originais guardados (medida de
    antes da fase 2, já corrigida) fica de fora."""
    import copy
    ims = []
    for im in medida.get("imagens") or []:
        det_auto = im.get("det_auto")
        if det_auto is None:
            if (im.get("det") or {}).get("corrigidos"):
                continue
            det_auto = im.get("det") or {}
        x = copy.deepcopy({k: v for k, v in im.items() if k not in ("visuais",)})
        x["det"] = copy.deepcopy(det_auto)
        ims.append(x)
    r = avaliar(ims, medida.get("escolhidas"), medida.get("excluidas"))
    crit = {im.get("sop", ""): {c["id"]: c["ok"] for c in im["criterios"] if not c.get("visual")}
            for im in ims if not im.get("excluida")}
    return {"pgmi": r["pgmi"], "criterios": crit}


def _ponto(det: dict, qual: str):
    if qual == "mamilo":
        return det.get("mamilo")
    pe = det.get("peitoral")
    if not pe:
        return None
    return pe[:2] if qual == "peitoral_topo" else pe[2:]


def erros_dos_pontos(medida: dict) -> dict:
    """{sop: {ponto: mm}}: quanto o médico moveu cada ponto da detecção (0 = aceitou). Só imagens na análise e com os
    pontos originais guardados."""
    out = {}
    for im in medida.get("imagens") or []:
        if im.get("excluida") or im.get("det_auto") is None:
            continue
        px, py = (im.get("passo_mm") or [0.1, 0.1])[:2]
        e = {}
        for q in PONTOS:
            a, b = _ponto(im["det_auto"], q), _ponto(im.get("det") or {}, q)
            if a is not None and b is not None:
                e[q] = round(math.hypot((b[0] - a[0]) * px, (b[1] - a[1]) * py), 1)
        if e:
            out[im.get("sop", "")] = e
    return out


def para_conferir(medida: dict, nota_medico: str) -> dict:
    """A medida pronta para guardar como conferida: a nota do médico, o que o Ipê diria sozinho e os erros dos pontos."""
    import time
    m = refazer(medida)
    m["nota_medico"] = nota_medico if nota_medico in PGMI else m.get("pgmi", "")
    auto = automatica(m)
    m["pgmi_auto"] = auto["pgmi"]
    m["criterios_auto"] = auto["criterios"]
    m["erros_pontos"] = erros_dos_pontos(m)
    m["conferido_em"] = time.strftime("%Y-%m-%d %H:%M")
    return m


def _kappa(pares: list[tuple], cats, ponderado: bool = False) -> float | None:
    n = len(pares)
    if not n:
        return None
    cats = list(cats)
    idx = {c: i for i, c in enumerate(cats)}
    k = len(cats)
    mat = np.zeros((k, k))
    for a, b in pares:
        mat[idx[a], idx[b]] += 1
    mat /= n
    w = np.ones((k, k)) - np.eye(k)
    if ponderado and k > 1:
        i, j = np.mgrid[0:k, 0:k]
        w = ((i - j) / (k - 1)) ** 2
    esp = np.outer(mat.sum(1), mat.sum(0))
    d = float((w * esp).sum())
    return round(1 - float((w * mat).sum()) / d, 3) if d > 0 else 1.0


def _resumo(v: list[float]) -> dict:
    if not v:
        return {"n": 0}
    a = np.asarray(v, float)
    return {"n": len(v), "media": round(float(a.mean()), 1), "mediana": round(float(np.median(a)), 1),
            "p90": round(float(np.percentile(a, 90)), 1), "ate_5mm": round(float((a <= 5).mean()), 3)}


def validacao(conferidas: list[dict]) -> dict:
    """Concordância do Ipê com o médico, das medidas conferidas (`dados` da revisão, estado ≠ auto). Só números:
    PGMI do exame (κ simples e ponderado), cada critério geométrico por imagem (κ), erro dos pontos em mm (também por
    aparelho e por tipo 2D/tomo) e quantas imagens já têm os critérios visuais marcados."""
    pares_pgmi, crit, pontos = [], {}, {q: [] for q in PONTOS}
    por_grupo: dict[str, list] = {}
    visuais = {v["id"]: {"sim": 0, "nao": 0} for v in VISUAIS}
    for m in conferidas:
        if m.get("pgmi_auto") in PGMI and m.get("nota_medico") in PGMI:
            pares_pgmi.append((m["pgmi_auto"], m["nota_medico"]))
        auto = m.get("criterios_auto") or {}
        erros = m.get("erros_pontos") or {}
        for im in m.get("imagens") or []:
            if im.get("excluida"):
                continue
            sop = im.get("sop", "")
            fim = {c["id"]: c["ok"] for c in im.get("criterios") or []}
            for cid, ok in (auto.get(sop) or {}).items():
                if cid in GEOMETRICOS and isinstance(ok, bool) and isinstance(fim.get(cid), bool):
                    crit.setdefault(cid, []).append((ok, fim[cid]))
            for q, mm in (erros.get(sop) or {}).items():
                pontos.setdefault(q, []).append(mm)
                if q == "mamilo":
                    g = f"{im.get('aparelho') or '?'} · {im.get('tipo') or '2D'}"
                    por_grupo.setdefault(g, []).append(mm)
            for vid, r in (im.get("visuais") or {}).items():
                if vid in visuais and isinstance(r, bool):
                    visuais[vid]["sim" if r else "nao"] += 1
    nomes = {}
    for txt in ("peitoral_pnl:Peitoral até a altura da PNL", "angulo:Ângulo do peitoral",
                "corte_baixo:Tecido cortado embaixo", "caida:Possível mama caída", "regra_10mm:Regra dos 10 mm",
                "corte_cima:Tecido cortado na borda de cima", "mamilo_centrado:Mamilo centrado"):
        k, n = txt.split(":", 1)
        nomes[k] = n
    return {
        "exames": len(conferidas),
        "pgmi": {"n": len(pares_pgmi),
                 "concordancia": round(sum(a == b for a, b in pares_pgmi) / len(pares_pgmi), 3) if pares_pgmi else None,
                 "kappa": _kappa(pares_pgmi, PGMI), "kappa_ponderado": _kappa(pares_pgmi, PGMI, True)},
        "criterios": [{"id": k, "nome": nomes.get(k, k), "n": len(v),
                       "concordancia": round(sum(a == b for a, b in v) / len(v), 3), "kappa": _kappa(v, (True, False))}
                      for k, v in crit.items()],
        "pontos": {q: _resumo(v) for q, v in pontos.items()},
        "mamilo_por_grupo": {g: _resumo(v) for g, v in sorted(por_grupo.items())},
        "visuais": [{"id": v["id"], "nome": v["nome"], **visuais[v["id"]]} for v in VISUAIS],
    }


def texto_da_validacao(v: dict, tr=lambda s: s) -> str:
    """Uma linha para a janela."""
    if not v or not v.get("exames"):
        return tr("Validação: nenhum exame conferido ainda.")
    p = v["pgmi"]
    partes = [tr("Validação: {} exames conferidos").format(v["exames"])]
    if p.get("n"):
        partes.append(tr("PGMI: concordância {}%, κ {} (ponderado {})").format(
            round(100 * p["concordancia"]), p["kappa"], p["kappa_ponderado"]))
    mam = (v.get("pontos") or {}).get("mamilo") or {}
    if mam.get("n"):
        partes.append(tr("mamilo: erro mediano {} mm").format(mam["mediana"]))
    pe = (v.get("pontos") or {}).get("peitoral_base") or {}
    if pe.get("n"):
        partes.append(tr("base do peitoral: {} mm").format(pe["mediana"]))
    return " · ".join(partes)


def item_do_achado(medida: dict) -> dict:
    """O achado "Posicionamento" para o painel de achados — **não vai ao laudo** (ver `ai/achados.NAO_VAO_AO_LAUDO`)."""
    nota = medida.get("nota_medico") or medida.get("pgmi") or "?"
    falhas = medida.get("falhas") or {}
    nums = {"PGMI": nota}
    for im in medida.get("imagens") or []:
        if not im.get("excluida") and (medida.get("escolhidas") or {}).get(im["chave"]) == im.get("sop"):
            if "pnl_mm" in (im.get("medidas") or {}):
                nums[f"PNL {im['chave']} (mm)"] = round(im["medidas"]["pnl_mm"], 1)
    return {"rotulo": f"PGMI {nota}", "tipo": "Posicionamento", "local": ", ".join(medida.get("tecnicos") or []),
            "numeros": nums, "modelo": "Detecção clássica", "versao": str(VERSAO),
            "nota": "; ".join(f"{k} ({n})" for k, n in falhas.items()) or "sem falhas"}
