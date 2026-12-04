"""Regiões da odontologia (0.100.170): via aérea, seio maxilar, altura óssea residual, ATM e estruturas de risco.

Tudo aqui é cálculo puro (NumPy, sem SciPy e sem Qt), em cima de um volume `data[k, j, i]` e da `Grade`
das estruturas. Na CBCT a escala de cinza **não é calibrada em HU**: por isso os limiares nascem do
próprio exame (ar, tecido mole, osso) e nunca de números fixos.
"""
from __future__ import annotations

import numpy as np

from ipe.imaging.dental_canal import _otsu
from ipe.imaging.estruturas import rotular
from ipe.imaging.volume import sample_trilinear

AVISO_HU = ("Atenção: na tomografia cone-beam (CBCT) os valores de cinza não são calibrados em unidades Hounsfield "
            "e mudam de um aparelho para outro. Use-os para ver a forma e as distâncias, não para medir "
            "densidade óssea.")

#: margem de segurança (mm) de cada estrutura de risco do implante
RISCOS = {
    "Forame mentual": 2.0,
    "Alça do nervo mentual": 3.0,
    "Canal incisivo": 1.5,
    "Assoalho do seio": 1.0,
}
RISCO_RAIO = {"Forame mentual": 1.5, "Alça do nervo mentual": 1.0, "Canal incisivo": 1.5, "Assoalho do seio": 0.0}


# ---------------------------------------------------------------- CBCT?
def parece_cbct(espacamento_zyx, extensao_mm, descricao: str = "", modalidade: str = "CT") -> bool:
    """Palpite de que o exame é CBCT: tomografia de campo pequeno (< 25 cm), voxel fino e quase cúbico, ou o
    nome da série diz. Só serve para mostrar o aviso de que o cinza não é HU."""
    d = (descricao or "").lower()
    if any(p in d for p in ("cbct", "cone", "odonto", "dental", "implant", "panor")):
        return True
    if (modalidade or "").upper() not in ("CT", "DX", "PX", "OT", ""):
        return False
    sp = np.asarray(espacamento_zyx, float)
    ext = np.asarray(extensao_mm, float)
    return bool(sp.max() <= 0.6 and sp.max() / max(sp.min(), 1e-6) < 1.3 and ext.max() <= 250.0)


# ---------------------------------------------------------------- limiares e filtros simples
def limiares_globais(data: np.ndarray) -> tuple[float, float]:
    """(limiar ar/tecido, limiar tecido mole/osso) do próprio volume: Otsu duas vezes, em amostra."""
    v = np.asarray(data[::4, ::4, ::4], np.float32).ravel()
    v = v[np.isfinite(v)]
    if v.size < 50 or float(v.max() - v.min()) < 1e-6:
        raise ValueError("O volume não tem contraste suficiente.")
    t_ar = _otsu(v)
    resto = v[v > t_ar]
    t_osso = _otsu(resto) if resto.size > 100 else t_ar
    return float(t_ar), float(t_osso)


def _max1d(m: np.ndarray, r: int, eixo: int) -> np.ndarray:
    if r <= 0:
        return m
    out = m.copy()
    n = m.shape[eixo]
    for d in range(1, r + 1):
        if d >= n:
            break
        a = [slice(None)] * m.ndim
        b = [slice(None)] * m.ndim
        a[eixo], b[eixo] = slice(d, None), slice(None, -d)
        out[tuple(a)] |= m[tuple(b)]
        out[tuple(b)] |= m[tuple(a)]
    return out


def dilatar(m: np.ndarray, r) -> np.ndarray:
    """Dilatação por cubo de lado 2r+1 (separável). `r` pode ser um inteiro ou (rz, ry, rx)."""
    rr = (r, r, r) if np.isscalar(r) else tuple(r)
    out = np.asarray(m, bool)
    for ax in range(3):
        out = _max1d(out, int(rr[ax]), ax)
    return out


def erodir(m: np.ndarray, r) -> np.ndarray:
    """Erosão pelo mesmo cubo. A borda do volume conta como 'dentro' (não come a máscara que encosta nela)."""
    return ~dilatar(~np.asarray(m, bool), r)


def _raio_vox(mm: float, espac) -> tuple[int, int, int]:
    return tuple(max(0, int(round(mm / max(float(s), 1e-6)))) for s in espac)


# ---------------------------------------------------------------- cavidade aérea (via aérea, seio)
def segmentar_cavidade(data: np.ndarray, espac_zyx, semente_ijk, meia_caixa_mm=(30.0, 30.0, 40.0),
                       abertura_mm: float = 0.0) -> dict:
    """Cavidade de ar ligada à semente (voxel i, j, k), dentro de uma caixa em volta dela.

    O limiar é meio caminho entre o cinza do ar (em volta da semente) e o do tecido mole (a moda do
    recorte), e **desce** (0,5 → 0,2) se a cavidade vazar pelos lados da caixa. `abertura_mm` > 0 faz uma
    abertura morfológica antes de rotular, para cortar passagens finas (óstio do seio).

    Devolve {mascara, offset (k0, j0, i0), limiar, ar, tecido, vazou}.
    """
    nz, ny, nx = data.shape
    i0, j0, k0 = (int(round(float(x))) for x in semente_ijk)
    if not (0 <= i0 < nx and 0 <= j0 < ny and 0 <= k0 < nz):
        raise ValueError("O ponto está fora do volume.")
    ez, ey, ex = (float(s) for s in espac_zyx)
    hx, hy, hz = (int(round(m / s)) for m, s in zip(meia_caixa_mm, (ex, ey, ez)))
    sl = (slice(max(0, k0 - hz), min(nz, k0 + hz + 1)), slice(max(0, j0 - hy), min(ny, j0 + hy + 1)),
          slice(max(0, i0 - hx), min(nx, i0 + hx + 1)))
    sub = np.asarray(data[sl], np.float32)
    ks, js, is_ = k0 - sl[0].start, j0 - sl[1].start, i0 - sl[2].start
    viz = sub[max(0, ks - 1):ks + 2, max(0, js - 1):js + 2, max(0, is_ - 1):is_ + 2]
    ar = float(np.median(viz))
    hi = float(np.percentile(sub, 99))
    if hi - ar < 1e-3:
        raise ValueError("Este ponto não tem contraste com o que está em volta.")
    cand = sub[sub > ar + 0.1 * (hi - ar)]
    if cand.size < 100:
        raise ValueError("Não achei tecido em volta do ponto. Clique dentro da cavidade de ar.")
    h, e = np.histogram(cand, bins=64)
    tecido = float((e[int(np.argmax(h))] + e[int(np.argmax(h)) + 1]) / 2)
    if tecido - ar < 0.1 * (hi - ar) or sub[ks, js, is_] > ar + 0.35 * (tecido - ar):
        raise ValueError("O ponto não está no ar. Clique dentro da cavidade (escura na janela de osso).")
    rz, ry, rx = _raio_vox(abertura_mm, (ez, ey, ex)) if abertura_mm > 0 else (0, 0, 0)
    vazou = False
    comp = None
    lim = ar
    for frac in (0.5, 0.4, 0.3, 0.2):
        lim = ar + frac * (tecido - ar)
        m = sub < lim
        if rz or ry or rx:
            aberta = dilatar(erodir(m, (rz, ry, rx)), (rz, ry, rx))
        else:
            aberta = m
        rot, _n = rotular(aberta)
        r = int(rot[ks, js, is_])
        if r == 0:
            # a semente caiu na parede da abertura: procura o rótulo mais perto
            cx = rot[max(0, ks - 2):ks + 3, max(0, js - 2):js + 3, max(0, is_ - 2):is_ + 3]
            vals = cx[cx > 0]
            if vals.size == 0:
                continue
            r = int(np.bincount(vals).argmax())
        c = rot == r
        if rz or ry or rx:
            c = dilatar(c, (rz, ry, rx)) & m
        comp = c
        lados = (int(c[:, :, 0].sum()) + int(c[:, :, -1].sum()) + int(c[:, 0, :].sum()) + int(c[:, -1, :].sum()))
        vazou = lados > 8
        if not vazou:
            break
    if comp is None or not comp.any():
        raise ValueError("Não consegui segmentar a cavidade neste ponto.")
    return {"mascara": comp, "offset": (sl[0].start, sl[1].start, sl[2].start), "limiar": float(lim),
            "ar": ar, "tecido": tecido, "vazou": bool(vazou)}


# ---------------------------------------------------------------- via aérea
def curva_de_area(mascara: np.ndarray, espac_zyx) -> np.ndarray:
    """Área da cavidade (mm²) em cada corte axial do recorte."""
    _ez, ey, ex = espac_zyx
    return mascara.reshape(mascara.shape[0], -1).sum(axis=1).astype(float) * float(ey) * float(ex)


def resumo_via_aerea(mascara: np.ndarray, espac_zyx, offset=(0, 0, 0), margem_mm: float = 3.0) -> dict:
    """Volume (mL), área mínima (mm²) e o corte onde ela está, área média e a faixa estreita (cortes com até
    25 % a mais que o mínimo). As pontas do recorte (`margem_mm`) não entram no mínimo."""
    ez = float(espac_zyx[0])
    area = curva_de_area(mascara, espac_zyx)
    vox = float(mascara.sum())
    vol_ml = vox * ez * float(espac_zyx[1]) * float(espac_zyx[2]) / 1000.0
    com = np.nonzero(area > 0)[0]
    if com.size == 0:
        raise ValueError("A via aérea ficou vazia.")
    m = int(round(margem_mm / ez))
    k_ini, k_fim = int(com[0]) + m, int(com[-1]) - m
    if k_fim < k_ini:
        k_ini, k_fim = int(com[0]), int(com[-1])
    janela = area[k_ini:k_fim + 1]
    k_min = k_ini + int(np.argmin(janela))
    a_min = float(area[k_min])
    estreita = np.zeros(len(area), bool)
    estreita[k_ini:k_fim + 1] = janela <= 1.25 * a_min
    return {"volume_ml": vol_ml, "area_min_mm2": a_min, "k_min": k_min + int(offset[0]),
            "area_media_mm2": float(area[com[0]:com[-1] + 1].mean()),
            "extensao_mm": float((com[-1] - com[0] + 1) * ez), "estreita": estreita,
            "k_ini": int(com[0]) + int(offset[0]), "k_fim": int(com[-1]) + int(offset[0])}


def faixa_estreita_mascara(mascara: np.ndarray, estreita: np.ndarray) -> np.ndarray:
    """A parte da via aérea nos cortes estreitos (o 'mapa de cor': vermelho onde fecha)."""
    out = np.zeros_like(mascara)
    out[estreita] = mascara[estreita]
    return out


# ---------------------------------------------------------------- seio maxilar
def analisar_seio(data: np.ndarray, espac_zyx, semente_ijk, meia_caixa_mm=(32.0, 32.0, 32.0)) -> dict:
    """Seio maxilar a partir de um clique no ar do seio: ar (volume), casco (o seio inteiro, com o que o
    velamento tapa) e mucosa (casco − ar, só tecido mole). Estimativa: o fecho do ar enche o que está
    entre as paredes; osso nunca entra na mucosa.

    Devolve ar (máscara+offset), mucosa (máscara no mesmo recorte), volumes, % de velamento e o
    espessamento máximo estimado (mm).
    """
    seg = segmentar_cavidade(data, espac_zyx, semente_ijk, meia_caixa_mm, abertura_mm=1.2)
    ar = seg["mascara"]
    k0, j0, i0 = seg["offset"]
    sub = np.asarray(data[k0:k0 + ar.shape[0], j0:j0 + ar.shape[1], i0:i0 + ar.shape[2]], np.float32)
    ez, ey, ex = (float(s) for s in espac_zyx)
    f = max(1, int(round(0.8 / max(min(ez, ey, ex), 1e-6))))
    pequeno = ar[::f, ::f, ::f]
    sub_p = sub[::f, ::f, ::f]
    # osso: acima do meio caminho entre tecido mole e osso cortical
    t_osso = seg["tecido"] + 0.5 * (float(np.percentile(sub, 99.5)) - seg["tecido"])
    passo_mm = min(ez, ey, ex) * f

    def rv(mm):
        return tuple(max(1, int(round(mm / (s * f)))) for s in (ez, ey, ex))

    # o seio é o que o osso fecha: sela frestas finas da parede (fecho do osso), tira passagens estreitas
    # (óstio) por abertura e fica com o pedaço que contém o ar já achado
    osso = sub_p >= t_osso
    livre = ~erodir(dilatar(osso, rv(1.5)), rv(1.5))
    aberto = dilatar(erodir(livre, rv(2.0)), rv(2.0))
    rot, _n = rotular(aberto)
    semente = np.argwhere(pequeno)
    if semente.size == 0:
        raise ValueError("O seio ficou pequeno demais para medir.")
    rotulos = rot[tuple(semente.T)]
    rotulos = rotulos[rotulos > 0]
    if rotulos.size == 0:
        raise ValueError("Não consegui fechar o seio pelas paredes ósseas.")
    casco = (rot == int(np.bincount(rotulos).argmax())) | pequeno
    lados = (int(casco[:, :, 0].sum()) + int(casco[:, :, -1].sum()) + int(casco[:, 0, :].sum())
             + int(casco[:, -1, :].sum()))
    vazou = seg["vazou"] or lados > 8
    muc_p = casco & ~pequeno & (sub_p < t_osso)
    # espessura máxima ~ 2 × o número de erosões até sumir
    esp_mm, cur = 0.0, muc_p
    for _ in range(40):
        cur = erodir(cur, 1) if cur.any() else cur
        if not cur.any():
            break
        esp_mm += 2 * passo_mm
    muc = np.repeat(np.repeat(np.repeat(muc_p, f, 0), f, 1), f, 2)[:ar.shape[0], :ar.shape[1], :ar.shape[2]]
    pad = [(0, ar.shape[a] - muc.shape[a]) for a in range(3)]
    if any(p[1] for p in pad):
        muc = np.pad(muc, pad)
    muc &= ~ar
    vv = ez * ey * ex / 1000.0
    v_ar, v_muc = float(ar.sum()) * vv, float(muc.sum()) * vv
    total = v_ar + v_muc
    return {"ar": ar, "mucosa": muc, "offset": seg["offset"], "volume_ar_ml": v_ar, "volume_mucosa_ml": v_muc,
            "velamento_pct": 100.0 * v_muc / total if total > 0 else 0.0, "espessamento_max_mm": float(esp_mm),
            "vazou": bool(vazou), "limiar": seg["limiar"]}


# ---------------------------------------------------------------- altura óssea residual
def altura_ossea_residual(data: np.ndarray, grade, ponto_mm, passo_mm: float = 0.25, maximo_mm: float = 40.0,
                          t_ar: float | None = None) -> dict:
    """Altura (mm) do osso acima do ponto da crista até o ar do seio, na vertical do paciente (+z).

    Média de 5 colunas (centro e quatro vizinhas a 0,75 mm) para não depender de um voxel ruidoso. Para no
    primeiro trecho de ar (≥ 0,75 mm seguidos) acima do osso. Devolve {altura_mm, ponto_fim (mm)}."""
    if t_ar is None:
        t_ar, _ = limiares_globais(data)
    P = np.asarray(ponto_mm, float)
    ts = np.arange(-2.0, maximo_mm + 1e-6, passo_mm)
    deslocs = [(0, 0), (0.75, 0), (-0.75, 0), (0, 0.75), (0, -0.75)]
    pts = np.concatenate([P[None, :] + np.array([dx, dy, 0.0])[None, :] + ts[:, None] * np.array([0, 0, 1.0])[None, :]
                          for dx, dy in deslocs])
    ijk = grade.para_ijk(pts).astype(np.float32)
    v = sample_trilinear(data, ijk).reshape(len(deslocs), len(ts))
    conta = (~np.isnan(v)).sum(axis=0)
    perfil = np.where(conta > 0, np.nansum(v, axis=0) / np.maximum(conta, 1), np.nan)
    ok = ~np.isnan(perfil)
    if not ok.any():
        raise ValueError("O ponto está fora do volume.")
    ar = np.where(ok, perfil < t_ar, False)
    ini = int(np.searchsorted(ts, 0.0))
    # precisa começar em osso: se logo em cima do ponto não há tecido, o clique foi fora da crista
    if ar[ini:ini + max(1, int(round(0.75 / passo_mm)))].all():
        raise ValueError("O ponto está no ar. Clique no osso, na crista do rebordo.")
    n_ar = max(1, int(round(0.75 / passo_mm)))
    for i in range(ini, len(ts) - n_ar + 1):
        if ar[i:i + n_ar].all():
            h = float(ts[i])
            return {"altura_mm": h, "ponto_fim": (P + np.array([0, 0, h])).tolist()}
    raise ValueError(f"Não achei o ar do seio nos {maximo_mm:.0f} mm acima do ponto.")


# ---------------------------------------------------------------- ATM
def plano_da_atm(p0, p1) -> dict:
    """Corte perpendicular ao maior eixo do côndilo (a linha p0→p1 desenhada no axial).

    Devolve h (direção horizontal da imagem, no plano axial, perpendicular à linha), v (vertical = cabeça-pés),
    o ponto central e o lado ("D"/"E") — o lado vem do sinal de x do centro em relação à linha média `x_meio`
    que o chamador compara depois (aqui só o ângulo do eixo)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    d[2] = 0.0
    n = np.linalg.norm(d)
    if n < 1.0:
        raise ValueError("Desenhe uma linha mais longa ao longo do côndilo (do polo medial ao lateral).")
    d /= n
    h = np.array([-d[1], d[0], 0.0])                   # perpendicular à linha, no plano axial
    v = np.array([0.0, 0.0, 1.0])
    angulo = float(np.degrees(np.arctan2(d[1], d[0])))
    return {"h": h, "v": v, "normal": d, "centro": (p0 + p1) / 2, "comprimento_mm": float(n), "angulo_graus": angulo}


# ---------------------------------------------------------------- estruturas de risco do implante
def distancia_ao_risco(implante, pontos, raio_mm: float) -> float:
    """Menor distância (mm) entre a superfície do implante e a esfera de risco; negativa se invade."""
    pts = np.asarray(pontos, float).reshape(-1, 3)
    if len(pts) == 0:
        return float("inf")
    eixo = implante.pontos(max(21, int(implante.comprimento * 4)))
    d2 = ((eixo[:, None, :] - pts[None, :, :]) ** 2).sum(-1)
    return float(np.sqrt(d2.min()) - implante.diametro / 2 - raio_mm)
