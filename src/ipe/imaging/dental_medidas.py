"""Odontologia, etapa 2 do pacote (0.100.173): medidas da ATM e cistos do seio maxilar. Cálculo puro, sem Qt.

**ATM.** Com o clique no centro da cabeça do côndilo, num corte que passa por ele (o corte perpendicular da ATM
ou um sagital), saem raios no plano do corte: superior (para cima), anterior e posterior (a 45° da vertical,
para frente e para trás). Em cada raio: o fim do osso do côndilo e o começo do osso da fossa/eminência; a
distância entre os dois é o **espaço articular** (método de Ikeda e Kawamura, 2009). Também a largura
anteroposterior do côndilo (a corda do osso na horizontal do corte, passando pelo clique). Na CBCT o cinza não é HU:
o limiar é o do próprio exame.

**Cisto do seio.** Clique dentro da lesão (tecido mole, cúpula no seio): crescimento por tecido mole entre o ar
e o osso, numa caixa em volta do clique, cortando as pontes finas com a mucosa (abertura); a lesão é o pedaço
que contém o clique. Volume e os três diâmetros (pelos eixos principais). Estimativa: confere-se no painel
Estruturas.
"""
from __future__ import annotations

import numpy as np

from ipe.imaging.dental_regioes import dilatar, erodir, limiares_globais, rotular
from ipe.imaging.volume import sample_trilinear

ANG_ATM = 45.0          # graus da vertical para os raios anterior e posterior
MAX_RAIO_MM = 15.0      # até onde procurar o osso da fossa
PASSO_RAIO = 0.1        # mm


# ---------------------------------------------------------------- ATM
def direcoes_no_corte(row, col) -> dict:
    """Superior e anterior do paciente projetados no plano do corte (vetores unitários, ortogonais).

    `row`/`col` são as direções (mm) das linhas e colunas do corte. LPS: superior = +z, anterior = −y."""
    row, col = np.asarray(row, float), np.asarray(col, float)
    n = np.cross(row, col)
    n /= np.linalg.norm(n) + 1e-12

    def no_plano(v):
        v = np.asarray(v, float) - (np.asarray(v, float) @ n) * n
        return v / (np.linalg.norm(v) + 1e-12), float(np.linalg.norm(v))

    sup, f_sup = no_plano([0, 0, 1.0])
    if f_sup < 0.5:
        raise ValueError("Use um corte que passe pelo côndilo de cima a baixo (o corte perpendicular da ATM ou um "
                         "sagital), não o axial.")
    ant = np.array([0, -1.0, 0]) - (np.array([0, -1.0, 0]) @ n) * n
    ant -= (ant @ sup) * sup
    if np.linalg.norm(ant) < 0.3:
        raise ValueError("Este corte não mostra frente e trás do côndilo; use o corte perpendicular da ATM.")
    ant /= np.linalg.norm(ant)
    return {"sup": sup, "ant": ant}


def _perfil(data, minv, origem, P0, d, passo=PASSO_RAIO, ate=MAX_RAIO_MM):
    ts = np.arange(0.0, ate + 1e-9, passo)
    P = P0[None, :] + ts[:, None] * d[None, :]
    v = sample_trilinear(data, ((P - origem) @ minv.T).astype(np.float32))
    return ts, v


def _espaco_no_raio(ts, v, t_osso):
    """(fim do côndilo, começo da fossa) em mm ao longo do raio; None se não achou."""
    osso = np.where(np.isnan(v), False, v >= t_osso)
    if not osso[:3].any():
        return None
    fora = np.flatnonzero(~osso)
    if fora.size == 0:
        return None
    a = int(fora[0])                         # saiu do côndilo
    volta = np.flatnonzero(osso[a:])
    if volta.size == 0:
        return None
    b = a + int(volta[0])                    # entrou na fossa
    return float(ts[a]), float(ts[b])


def medir_atm(data: np.ndarray, matriz: np.ndarray, origem, centro_mm, row, col, t_osso: float | None = None) -> dict:
    """Espaços articulares (anterior, superior, posterior) e largura AP do côndilo, em mm.

    `matriz` é a 3 × 3 do volume (índice i, j, k → mm, colunas). Devolve {"espacos": {nome: mm|None},
    "segmentos": {nome: (P_condilo, P_fossa)}, "largura_ap_mm", "limiar"}."""
    if t_osso is None:
        t_ar, t_osso = limiares_globais(data)
        t_osso = float(t_osso)
    minv = np.linalg.inv(np.asarray(matriz, float))
    origem = np.asarray(origem, float)
    C = np.asarray(centro_mm, float)
    dirs = direcoes_no_corte(row, col)
    sup, ant = dirs["sup"], dirs["ant"]
    a = np.radians(ANG_ATM)
    raios = {"anterior": np.cos(a) * sup + np.sin(a) * ant, "superior": sup,
             "posterior": np.cos(a) * sup - np.sin(a) * ant}
    _ts, v0 = _perfil(data, minv, origem, C, sup, ate=0.4)
    if np.nanmax(v0) < t_osso:
        raise ValueError("O clique não está no osso do côndilo. Clique no meio da cabeça do côndilo.")
    espacos, segs = {}, {}
    for nome, d in raios.items():
        ts, v = _perfil(data, minv, origem, C, d)
        r = _espaco_no_raio(ts, v, t_osso)
        if r is None:
            espacos[nome] = None
            continue
        espacos[nome] = r[1] - r[0]
        segs[nome] = ((C + r[0] * d).tolist(), (C + r[1] * d).tolist())
    # largura AP: a corda do osso do côndilo na horizontal do corte, pelo clique
    larg = 0.0
    for s in (1, -1):
        ts, v = _perfil(data, minv, origem, C, s * ant, ate=12.0)
        osso = np.where(np.isnan(v), False, v >= t_osso)
        fora = np.flatnonzero(~osso)
        larg += float(ts[fora[0]]) if fora.size else 12.0
    return {"espacos": espacos, "segmentos": segs, "largura_ap_mm": larg, "limiar": t_osso}


def texto_atm(medidas: dict) -> str:
    """O texto para o laudo, com D × E quando os dois lados foram medidos. `medidas` = {"direita": …, "esquerda": …}."""
    nomes = (("anterior", "anterior"), ("superior", "superior"), ("posterior", "posterior"))
    linhas = []

    def fmt(x):
        return "—" if x is None else f"{x:.1f} mm"

    for lado in ("direita", "esquerda"):
        m = medidas.get(lado)
        if not m:
            continue
        e = m["espacos"]
        linhas.append(f"ATM {lado}: espaço articular " + ", ".join(f"{t} {fmt(e.get(k))}" for k, t in nomes)
                      + f"; largura anteroposterior do côndilo {m['largura_ap_mm']:.1f} mm.")
    d, e = medidas.get("direita"), medidas.get("esquerda")
    if d and e:
        dif = []
        for k, t in nomes:
            a, b = d["espacos"].get(k), e["espacos"].get(k)
            if a is not None and b is not None:
                dif.append(f"{t} {a - b:+.1f} mm")
        if dif:
            linhas.append("Diferença D − E: " + ", ".join(dif) + ".")
    if linhas:
        linhas.append("Medidas no corte do clique (método de Ikeda); na CBCT o cinza não é HU calibrado.")
    return " ".join(linhas)


# ---------------------------------------------------------------- cisto do seio
def cisto_do_seio(data: np.ndarray, espac_zyx, semente_ijk, meia_caixa_mm: float = 22.0) -> dict:
    """Lesão de tecido mole no seio (cisto de retenção / pseudocisto) a partir de um clique dentro dela.

    Devolve {"mascara" (recorte k,j,i), "offset", "volume_ml", "diametros_mm" (3, do maior ao menor), "vazou"}."""
    ez, ey, ex = (float(s) for s in espac_zyx)
    t_ar, t_osso = limiares_globais(data)
    i, j, k = (int(round(v)) for v in semente_ijk)          # voxel (i, j, k), como em segmentar_cavidade
    nz, ny, nx = data.shape
    if not (0 <= k < nz and 0 <= j < ny and 0 <= i < nx):
        raise ValueError("O clique está fora do volume.")
    v0 = float(data[k, j, i])
    if not (t_ar < v0 < t_osso):
        raise ValueError("Clique dentro da lesão (tecido mole dentro do seio), não no ar nem no osso.")
    r = [max(2, int(round(meia_caixa_mm / s))) for s in (ez, ey, ex)]
    k0, j0, i0 = max(0, k - r[0]), max(0, j - r[1]), max(0, i - r[2])
    sub = np.asarray(data[k0:k + r[0] + 1, j0:j + r[1] + 1, i0:i + r[2] + 1], np.float32)
    sk, sj, si = k - k0, j - j0, i - i0
    osso = sub >= t_osso
    ar = sub <= t_ar
    # precisa haver ar do seio perto: senão o clique não está num seio
    perto = np.zeros_like(ar)
    rr = [max(1, int(round(12.0 / s))) for s in (ez, ey, ex)]
    perto[max(0, sk - rr[0]):sk + rr[0] + 1, max(0, sj - rr[1]):sj + rr[1] + 1, max(0, si - rr[2]):si + rr[2] + 1] = True
    if not (ar & perto).any():
        raise ValueError("Não achei o ar do seio perto do clique. Clique na lesão dentro do seio maxilar.")
    mole = ~ar & ~dilatar(osso, tuple(max(1, int(round(0.6 / s))) for s in (ez, ey, ex)))
    # corta as pontes finas (mucosa da parede) e fica com o pedaço do clique
    rab = tuple(max(1, int(round(1.5 / s))) for s in (ez, ey, ex))
    aberto = dilatar(erodir(mole, rab), rab) & mole
    rot, _n = rotular(aberto)
    alvo = int(rot[sk, sj, si])
    if alvo == 0:
        rot, _n = rotular(mole)
        alvo = int(rot[sk, sj, si])
        if alvo == 0:
            raise ValueError("A lesão é fina demais para separar da mucosa; meça pela espessura.")
    m = rot == alvo
    borda = (int(m[0].sum()) + int(m[-1].sum()) + int(m[:, 0].sum()) + int(m[:, -1].sum())
             + int(m[:, :, 0].sum()) + int(m[:, :, -1].sum()))
    vazou = borda > 0.02 * max(1, int(m.sum()))
    pts = np.argwhere(m).astype(float) * np.array([ez, ey, ex])
    if len(pts) >= 3:
        c = pts - pts.mean(axis=0)
        _u, _s, vt = np.linalg.svd(c, full_matrices=False)
        proj = c @ vt.T
        diam = sorted((float(proj[:, a].max() - proj[:, a].min()) + min(ez, ey, ex) for a in range(3)), reverse=True)
    else:
        diam = [min(ez, ey, ex)] * 3
    return {"mascara": m, "offset": (k0, j0, i0), "volume_ml": float(m.sum()) * ez * ey * ex / 1000.0,
            "diametros_mm": diam, "vazou": bool(vazou)}
