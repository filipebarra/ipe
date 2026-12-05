"""Canal mandibular em um clique e implante virtual (0.100.167).

**Canal:** o usuário clica dentro do canal (na panorâmica ou num corte transversal). O Ipê monta um bloco do
volume que segue a arcada (colunas = ao longo da arcada, profundidade, altura), procura o "túnel escuro" que
parte do clique e segue nos dois sentidos, por programação dinâmica (caminho de custo mínimo):
- custo baixo onde o voxel é mais escuro que a vizinhança (contraste de gaussianas) e parecido com o do clique;
- penalidade para mudar de profundidade/altura de uma coluna para a seguinte (caminho liso);
- o rastreio para na linha média (cada lado é um canal) e nos limites da arcada traçada.
Não usa IA nem scipy. É uma ajuda: o resultado é conferido e, se preciso, refeito pelos pontos (ferramenta manual).

**Implante:** cilindro (diâmetro, comprimento) com ponta e plataforma em coordenadas do paciente; a distância do
canal ao implante é a menor distância entre o eixo do canal e a superfície do implante.
"""
from __future__ import annotations

import numpy as np

from ipe.imaging.dental import Arcada


def _gauss_kernel(sigma_vox: float) -> np.ndarray:
    r = max(1, int(np.ceil(3 * sigma_vox)))
    x = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-0.5 * (x / max(sigma_vox, 1e-3)) ** 2)
    return (k / k.sum()).astype(np.float32)


def suavizar(a: np.ndarray, sigma_vox: float) -> np.ndarray:
    """Gaussiana separável (bordas repetidas), só numpy."""
    k = _gauss_kernel(sigma_vox)
    r = len(k) // 2
    out = a.astype(np.float32)
    for ax in range(a.ndim):
        pad = [(0, 0)] * a.ndim
        pad[ax] = (r, r)
        p = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        for i, w in enumerate(k):
            sl = [slice(None)] * a.ndim
            sl[ax] = slice(i, i + out.shape[ax])
            acc += w * p[tuple(sl)]
        out = acc
    return out


def _viterbi(custo: np.ndarray, inicio: tuple[int, int], salto: int = 2, lam: float = 0.15) -> list[tuple[int, int]]:
    """custo[col, d, z] (col = 0 é o ponto de partida, andando para a frente). Devolve [(d, z)] por coluna."""
    ncol, nd, nz = custo.shape
    inf = np.float32(1e9)
    acc = np.full((nd, nz), inf, np.float32)
    acc[inicio] = custo[0][inicio]
    voltar = np.zeros((ncol, nd, nz), np.int16)       # código do deslocamento escolhido
    desl = [(a, b) for a in range(-salto, salto + 1) for b in range(-salto, salto + 1)]
    for c in range(1, ncol):
        melhor = np.full((nd, nz), inf, np.float32)
        cod = np.zeros((nd, nz), np.int16)
        for k, (a, b) in enumerate(desl):
            # estado anterior = atual − (a, b)  ->  desloca `acc` por (a, b)
            sh = np.full((nd, nz), inf, np.float32)
            d0, d1 = max(0, a), min(nd, nd + a)
            z0, z1 = max(0, b), min(nz, nz + b)
            sh[d0:d1, z0:z1] = acc[d0 - a:d1 - a, z0 - b:z1 - b]
            v = sh + lam * (abs(a) + abs(b))
            m = v < melhor
            melhor = np.where(m, v, melhor)
            cod = np.where(m, k, cod)
        acc = melhor + custo[c]
        voltar[c] = cod
    d, z = np.unravel_index(int(np.argmin(acc)), acc.shape)
    caminho = [(int(d), int(z))]
    for c in range(ncol - 1, 0, -1):
        a, b = desl[int(voltar[c][d, z])]
        d, z = d - a, z - b
        caminho.append((int(d), int(z)))
    return caminho[::-1]


def _suavizar_eixo(a: np.ndarray, sigma_vox: float, eixo: int) -> np.ndarray:
    k = _gauss_kernel(sigma_vox)
    r = len(k) // 2
    pad = [(0, 0)] * a.ndim
    pad[eixo] = (r, r)
    p = np.pad(a, pad, mode="edge")
    acc = np.zeros_like(a, dtype=np.float32)
    for i, w in enumerate(k):
        sl = [slice(None)] * a.ndim
        sl[eixo] = slice(i, i + a.shape[eixo])
        acc += w * p[tuple(sl)]
    return acc


def tracar_canal(arco: Arcada, semente, meio_altura_mm: float = 18.0, meio_prof_mm: float = 10.0,
                 passo_mm: float = 0.5, raio_busca_mm: float = 4.0) -> np.ndarray:
    """Canal que passa perto de `semente` (ponto do paciente, mm): (N, 3) mm, da direita para a esquerda.

    Passos (0.100.169): (1) o bloco é amostrado fino (0,25 mm) e suavizado antes de descer para a grade de
    0,5 mm, o que tira o ruído do CBCT; (2) o clique é **encostado no canal mais próximo** (até 4 mm): o mínimo
    do contraste "mais escuro que em volta" dentro do osso; (3) o custo exige **osso em volta** (fora do osso,
    ar e partes moles também são escuros) e semelhança com a intensidade do canal achado; (4) caminho de custo
    mínimo nos dois sentidos, parando na linha média; (5) o fim é cortado onde o tubo deixa de ser mais escuro
    que o osso por mais de ~5 mm (forame mentual, canal incisivo, fim do canal).

    Lança ValueError se a arcada é curta demais ou se a região não tem contraste."""
    P0 = np.asarray(semente, float)
    path = arco.path
    c_sem = arco.coluna_mais_proxima(P0)
    lado_direito = c_sem < arco.i_med
    c_ini, c_fim = (0, arco.i_med) if lado_direito else (arco.i_med, len(path) - 1)
    if c_fim - c_ini < 4:
        raise ValueError("A arcada é curta demais para rastrear o canal deste lado.")
    stride = max(1, int(round(passo_mm / arco.step)))
    cols = np.arange(c_ini, c_fim + 1, stride)
    if c_sem not in cols:
        cols = np.unique(np.concatenate([cols, [c_sem]]))
    i_sem = int(np.searchsorted(cols, c_sem))
    rel = P0 - path[c_sem]
    d_sem = float(rel @ arco.out[c_sem])
    z_sem = float(rel @ arco.up)
    hf = 0.25                                                          # grade fina de amostragem
    ds = d_sem + np.arange(-meio_prof_mm, meio_prof_mm + hf / 2, hf)
    zs = z_sem + np.arange(-meio_altura_mm, meio_altura_mm + hf / 2, hf)
    P = (path[cols][:, None, None, :] + ds[None, :, None, None] * arco.out[cols][:, None, None, :]
         + zs[None, None, :, None] * arco.up[None, None, None, :])
    fino_amostra = arco.amostrar(P.reshape(-1, 3)).reshape(len(cols), len(ds), len(zs))
    # suaviza fino (0,5 mm) e desce para a grade de passo_mm
    f = int(round(passo_mm / hf))
    fino_amostra = _suavizar_eixo(_suavizar_eixo(fino_amostra, 0.5 / hf, 1), 0.5 / hf, 2)
    bloco = fino_amostra[:, ::f, ::f]
    ds, zs = ds[::f], zs[::f]
    h = passo_mm
    if float(np.ptp(bloco)) < 1e-3:
        raise ValueError("Não achei o canal aí: a região não tem contraste. Clique dentro do canal, na panorâmica ou num corte.")
    s_ref = max(0.5, 0.7 / h)                                          # ~0,7 mm em voxels da grade
    fino = suavizar(bloco, s_ref)
    largo = suavizar(bloco, max(1.5, 2.8 / h))                         # ~2,8 mm: "o osso em volta"
    dog = fino - largo                                                 # < 0 onde é mais escuro que em volta
    sd = float(np.std(dog)) + 1e-6
    dogn = dog / sd
    esc = float(np.std(fino)) + 1e-6
    id0, iz0 = int(np.argmin(np.abs(ds - d_sem))), int(np.argmin(np.abs(zs - z_sem)))
    # osso: vizinhança larga bem acima do fundo (o fundo é o ar do volume); referência = a do clique
    fundo = float(np.percentile(largo, 5))
    L0 = float(largo[i_sem, id0, iz0])
    teto = float(np.percentile(largo, 95))
    limiar_osso = fundo + 0.45 * (max(L0, teto * 0.7) - fundo)
    fora = np.clip((limiar_osso - largo) / (0.3 * abs(max(L0, teto) - fundo) + 1e-6), 0, 3)
    # (2) encosta o clique no canal mais próximo: mínimo de (dogn + fora) até raio_busca_mm, ±2 mm ao longo da arcada
    rb = raio_busca_mm / h
    dd, zz = np.meshgrid(np.arange(len(ds)) - id0, np.arange(len(zs)) - iz0, indexing="ij")
    dentro = (dd ** 2 + zz ** 2) <= rb ** 2
    j0, j1 = max(0, i_sem - int(round(2.0 / h))), min(len(cols), i_sem + int(round(2.0 / h)) + 1)
    cand = (dogn + 2.0 * fora)[j0:j1] + np.where(dentro, 0.0, 1e6)[None]
    jc, dc, zc = np.unravel_index(int(np.argmin(cand)), cand.shape)
    jc += j0
    if float(cand[jc - j0, dc, zc]) > 0.5:
        raise ValueError("Não achei um canal perto do clique (nada mais escuro que o osso em volta). "
                         "Clique mais perto do canal, num corte transversal, ou use o canal manual.")
    ref = float(fino[jc, dc, zc])
    custo = dogn + 2.0 * fora + 0.3 * np.abs(fino - ref) / esc
    custo = (custo - custo.min()).astype(np.float32)
    frente = _viterbi(custo[jc:], (dc, zc), lam=0.2)
    atras = _viterbi(custo[:jc + 1][::-1], (dc, zc), lam=0.2)[::-1]
    caminho = atras[:-1] + frente
    idx = np.arange(len(caminho))
    ic = len(atras) - 1                                                # posição do clique ajustado no caminho
    # (5) corta onde o tubo deixa de ser mais escuro que o osso (média móvel de ~4,5 mm)
    ruim = np.array([dogn[j, d, z] for j, (d, z) in zip(range(jc - len(atras) + 1, jc + len(frente)), caminho)])
    jan = max(3, int(round(4.5 / h)))
    mm = np.convolve(np.pad(ruim, (jan // 2, jan // 2), mode="edge"), np.ones(jan) / jan, mode="valid")
    boa = mm < 0.0
    ini, fim = ic, ic
    while ini > 0 and boa[ini - 1]:
        ini -= 1
    while fim < len(boa) - 1 and boa[fim + 1]:
        fim += 1
    if fim - ini >= int(round(8.0 / h)):                               # só corta se sobra um trecho de 8 mm ou mais
        caminho = caminho[ini:fim + 1]
        cols_usadas = cols[jc - len(atras) + 1 + ini: jc - len(atras) + 1 + fim + 1]
    else:
        cols_usadas = cols[jc - len(atras) + 1: jc + len(frente)]
    del idx
    pts = np.array([path[c] + ds[d] * arco.out[c] + zs[z] * arco.up for c, (d, z) in zip(cols_usadas, caminho)])
    # suaviza (média móvel curta) para tirar o serrilhado da grade
    k = 5
    if len(pts) > k:
        pad = np.pad(pts, ((k // 2, k // 2), (0, 0)), mode="edge")
        pts = np.stack([np.convolve(pad[:, i], np.ones(k) / k, mode="valid") for i in range(3)], axis=1)
    return pts


# ---------------------------------------------------------------- implante virtual
class Implante:
    """Cilindro de implante: `topo` = plataforma (mm, paciente), `eixo` = unitário do topo para a ponta."""

    def __init__(self, topo, eixo, diametro: float = 4.0, comprimento: float = 10.0, modelo: str = ""):
        self.modelo = str(modelo or "")             # 0.100.174: marca e linha da biblioteca, quando escolhido
        self.topo = np.asarray(topo, float)
        e = np.asarray(eixo, float)
        self.eixo = e / (np.linalg.norm(e) + 1e-12)
        self.diametro = float(diametro)
        self.comprimento = float(comprimento)

    @property
    def ponta(self) -> np.ndarray:
        return self.topo + self.comprimento * self.eixo

    def pontos(self, n: int = 41) -> np.ndarray:
        t = np.linspace(0.0, self.comprimento, n)
        return self.topo[None, :] + t[:, None] * self.eixo[None, :]

    def distancia_ao_caminho(self, caminho, raio_caminho: float = 0.0) -> float:
        """Menor distância (mm) entre a superfície do implante e a parede do canal (eixo + `raio_caminho`);
        negativa se o implante invade o canal."""
        caminho = np.asarray(caminho, float)
        if len(caminho) == 0:
            return float("inf")
        # amostra o eixo do implante e o caminho (já denso) e usa a menor distância entre os dois
        eixo = self.pontos(max(21, int(self.comprimento * 4)))
        d2 = ((eixo[:, None, :] - caminho[None, :, :]) ** 2).sum(-1)
        return float(np.sqrt(d2.min()) - self.diametro / 2 - raio_caminho)

    def como_dict(self) -> dict:
        d = {"topo": self.topo.round(3).tolist(), "eixo": self.eixo.round(5).tolist(),
             "diametro": self.diametro, "comprimento": self.comprimento}
        if self.modelo:
            d["modelo"] = self.modelo
        return d

    @classmethod
    def de_dict(cls, d: dict) -> "Implante":
        return cls(d["topo"], d["eixo"], d.get("diametro", 4.0), d.get("comprimento", 10.0), d.get("modelo", ""))


#: zonas de segurança padrão (mm): menos de 2 mm do canal já é risco (recomendação usual do "2 mm de margem")
MARGEM_SEGURA_MM = 2.0


def estado_da_distancia(d: float, margem: float = MARGEM_SEGURA_MM) -> str:
    """\"invade\" (<0), \"alerta\" (< margem) ou \"ok\"."""
    return "invade" if d < 0 else ("alerta" if d < margem else "ok")


# ---------------------------------------------------------------- presets de janela odontológicos
PRESETS_JANELA = {
    "Osso (W 2000 / L 500)": (2000.0, 500.0),
    "Dente inteiro (W 4000 / L 1000)": (4000.0, 1000.0),
    "Esmalte (W 1500 / L 1500)": (1500.0, 1500.0),
    "Partes moles (W 400 / L 40)": (400.0, 40.0),
    "Seio / via aérea (W 1500 / L −500)": (1500.0, -500.0),
}


# ---------------------------------------------------------------- arcada automática
def _otsu(v: np.ndarray, bins: int = 128) -> float:
    h, e = np.histogram(v, bins=bins)
    h = h.astype(float)
    c = (e[:-1] + e[1:]) / 2
    w0 = np.cumsum(h)
    w1 = w0[-1] - w0
    m0 = np.cumsum(h * c) / np.maximum(w0, 1e-9)
    m1 = (np.sum(h * c) - np.cumsum(h * c)) / np.maximum(w1, 1e-9)
    return float(c[int(np.argmax(w0 * w1 * (m0 - m1) ** 2))])


def _maior_componente(m: np.ndarray) -> np.ndarray:
    """Maior região conexa (8 vizinhos) de uma máscara 2D, por busca em largura."""
    h, w = m.shape
    lab = np.zeros((h, w), np.int32)
    n, melhor, tam = 0, 0, 0
    for y0, x0 in zip(*np.nonzero(m)):
        if lab[y0, x0]:
            continue
        n += 1
        pilha = [(y0, x0)]
        lab[y0, x0] = n
        cont = 0
        while pilha:
            y, x = pilha.pop()
            cont += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        pilha.append((yy, xx))
        if cont > tam:
            melhor, tam = n, cont
    return lab == melhor


def detectar_arcada(pixels: np.ndarray, mm_por_pixel: float, n_pontos: int = 9):
    """Arcada num corte axial que passe pelos dentes/osso alveolar: lista de (coluna, linha) em pixels, de um
    lado ao outro, ou None se não achar um "U".

    Limiar em dois passos (Otsu: ar × tecidos, depois tecidos moles × osso/dentes), maior região conexa, e o
    eixo do "U" pela mediana do raio em cada ângulo em volta do centro de massa."""
    a = np.asarray(pixels, np.float32)
    f = max(1, int(round(1.5 / max(mm_por_pixel, 1e-3))))           # blocos de ~1,5 mm
    h, w = (a.shape[0] // f) * f, (a.shape[1] // f) * f
    if h < 8 or w < 8:
        return None
    g = a[:h, :w].reshape(h // f, f, w // f, f).mean(axis=(1, 3))
    lo, hi = np.percentile(g, 1), np.percentile(g, 99.7)
    if hi - lo < 1e-3:
        return None                                    # imagem sem contraste
    g = np.clip(g, lo, hi)
    t1 = _otsu(g.ravel())
    t2 = _otsu(g[g > t1])
    m = g > t2
    if m.sum() < 30 or not (0.01 < float(m.mean()) < 0.5):
        return None
    m = _maior_componente(m)
    ys, xs = np.nonzero(m)
    cy, cx = ys.mean(), xs.mean()
    ang = np.arctan2(ys - cy, xs - cx)
    rad = np.hypot(ys - cy, xs - cx)
    nb = 72
    b = ((ang + np.pi) / (2 * np.pi) * nb).astype(int) % nb
    r_med = np.full(nb, np.nan)
    for k in range(nb):
        r = rad[b == k]
        if len(r) >= 3:
            r_med[k] = np.median(r)
    ok = ~np.isnan(r_med)
    if ok.sum() < nb // 3:
        return None
    # o "U" é aberto atrás: o maior intervalo de bins sem massa (circular) é a abertura
    vazios = ~ok
    if vazios.any():
        dobro = np.concatenate([vazios, vazios])
        melhor, ini, cont, i0 = 0, 0, 0, 0
        for i, v in enumerate(dobro):
            if v:
                if cont == 0:
                    i0 = i
                cont += 1
                if cont > melhor:
                    melhor, ini = cont, i0
            else:
                cont = 0
        inicio = (ini + melhor) % nb                                # primeiro bin depois da abertura
        ordem = [(inicio + k) % nb for k in range(nb - melhor)]
    else:
        ordem = list(range(nb))
    ordem = [k for k in ordem if ok[k]]
    if len(ordem) < 6:
        return None
    ang_b = (np.array(ordem) + 0.5) / nb * 2 * np.pi - np.pi
    r_b = r_med[ordem]
    idx = np.linspace(0, len(ordem) - 1, n_pontos).round().astype(int)
    px = (cx + r_b[idx] * np.cos(ang_b[idx])) * f + f / 2
    py = (cy + r_b[idx] * np.sin(ang_b[idx])) * f + f / 2
    return list(zip(px.tolist(), py.tolist()))
