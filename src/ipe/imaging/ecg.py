"""ECG em DICOM (Waveform) — leitura, papel milimetrado e frequência (0.100.183).

Pedido dele (10/12/2026), depois de ver o Inobitec ("ECG Viewer").

- Lê a Waveform Sequence (ECG de 12 derivações, ECG geral, Holter, hemodinâmica): canais, frequência de
  amostragem, sensibilidade, linha de base e unidade (µV/mV), dados intercalados.
- Desenha no papel do eletrocardiógrafo: grade de 1 e 5 mm, 25 mm/s e 10 mm/mV (ajustáveis), as 12 derivações em
  3 linhas × 4 colunas de 2,5 s, a tira de ritmo de DII com 10 s e o pulso de calibração. O desenho é uma imagem
  com pixel em mm: a régua do Ipê mede em mm (a 25 mm/s, 1 mm = 40 ms; a 10 mm/mV, 1 mm = 0,1 mV).
- Frequência cardíaca e RR pelos picos R de DII (Pan-Tompkins simplificado), para conferência.
O Ipê não interpreta o ECG: mostra e mede.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

ORDEM_12 = ("I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6")
#: o que o diálogo do ECG ajusta (vale para os próximos desenhos)
PARAMETROS = {"velocidade": 25.0, "ganho": 10.0, "filtro": True}
PX_POR_MM = 8


@dataclass
class Canal:
    nome: str
    mv: np.ndarray          # em mV
    fs: float


@dataclass
class ECG:
    canais: list[Canal] = field(default_factory=list)
    descricao: str = ""

    def canal(self, nome: str) -> Canal | None:
        alvo = nome.upper().replace("LEAD", "").strip()
        for c in self.canais:
            if c.nome.upper() == alvo:
                return c
        return None


def _nome(cd) -> str:
    try:
        src = cd.ChannelSourceSequence[0]
        t = str(src.get("CodeMeaning", "") or src.get("CodeValue", ""))
    except (AttributeError, IndexError):
        t = str(cd.get("ChannelLabel", "") or "")
    t = t.replace("Lead", "").replace("lead", "").replace("LEAD", "").strip()
    for n in ORDEM_12:
        if t.upper() == n.upper() or t.upper() == f"-{n.upper()}":
            return n
    return t or "?"


def tem_ecg(ds) -> bool:
    return "WaveformSequence" in ds and "PixelData" not in ds


def ler(ds) -> ECG:
    """Os canais (em mV) do primeiro grupo de multiplexação com derivações."""
    out = ECG(descricao=str(ds.get("SeriesDescription", "") or ds.get("StudyDescription", "") or "ECG"))
    for grp in ds.WaveformSequence:
        n_ch = int(grp.NumberOfWaveformChannels)
        n_am = int(grp.NumberOfWaveformSamples)
        fs = float(grp.SamplingFrequency)
        bits = int(grp.get("WaveformBitsAllocated", 16) or 16)
        interp = str(grp.get("WaveformSampleInterpretation", "SS") or "SS")
        dt = {("SS", 16): "<i2", ("US", 16): "<u2", ("SL", 32): "<i4", ("UL", 32): "<u4", ("SB", 8): "i1",
              ("UB", 8): "u1"}.get((interp, bits), "<i2")
        raw = np.frombuffer(bytes(grp.WaveformData), dtype=dt)[: n_ch * n_am].reshape(n_am, n_ch).astype(np.float64)
        for k, cd in enumerate(grp.ChannelDefinitionSequence):
            sens = float(cd.get("ChannelSensitivity", 1) or 1)
            corr = float(cd.get("ChannelSensitivityCorrectionFactor", 1) or 1)
            base = float(cd.get("ChannelBaseline", 0) or 0)
            uni = ""
            try:
                uni = str(cd.ChannelSensitivityUnitsSequence[0].get("CodeValue", "") or "")
            except (AttributeError, IndexError):
                pass
            v = (raw[:, k] + base) * sens * corr
            if uni.lower() in ("uv", "µv"):
                v = v / 1000.0
            elif uni.lower() in ("v",):
                v = v * 1000.0
            out.canais.append(Canal(_nome(cd), v, fs))
        if out.canais:
            break
    return out


# ------------------------------------------------------------------------------------- filtros e frequência
def _media_movel(x: np.ndarray, n: int) -> np.ndarray:
    n = max(1, int(n))
    if n == 1:
        return x
    k = np.ones(n) / n
    return np.convolve(np.pad(x, (n // 2, n - 1 - n // 2), mode="edge"), k, mode="valid")


def filtrar(x: np.ndarray, fs: float) -> np.ndarray:
    """Tira a linha de base (passa-alta ~0,5 Hz por média móvel de 1,6 s) e suaviza o ruído (~40 Hz)."""
    linha = _media_movel(_media_movel(x, fs * 0.2), fs * 0.6)
    y = x - linha
    return _media_movel(y, max(1, round(fs / 80)))


def picos_r(x: np.ndarray, fs: float) -> np.ndarray:
    """Índices dos picos R (derivada ao quadrado + janela de 150 ms + limiar + refratário de 250 ms)."""
    y = filtrar(x, fs)
    d = np.diff(y, prepend=y[0]) ** 2
    e = _media_movel(d, fs * 0.15)
    lim = 0.3 * float(np.percentile(e, 99.5))
    acima = e > lim
    picos = []
    i, n = 0, len(e)
    ref = int(0.25 * fs)
    while i < n:
        if acima[i]:
            j = i
            while j < n and acima[j]:
                j += 1
            a, b = max(0, i - int(0.08 * fs)), min(n, j + int(0.08 * fs))
            k = a + int(np.argmax(np.abs(y[a:b])))
            if not picos or k - picos[-1] >= ref:
                picos.append(k)
            i = j + 1
        else:
            i += 1
    return np.array(picos, int)


def frequencia(ecg: ECG) -> tuple[float | None, float | None]:
    """(FC em bpm, RR médio em ms) por DII (ou o primeiro canal)."""
    c = ecg.canal("II") or (ecg.canais[0] if ecg.canais else None)
    if c is None or len(c.mv) < c.fs * 2:
        return None, None
    p = picos_r(c.mv, c.fs)
    if len(p) < 2:
        return None, None
    rr = float(np.median(np.diff(p))) / c.fs * 1000.0
    return 60000.0 / rr, rr


# ------------------------------------------------------------------------------------- desenho
def renderizar(ecg: ECG, velocidade: float | None = None, ganho: float | None = None,
               filtro: bool | None = None, px_mm: int = PX_POR_MM) -> np.ndarray:
    """O papel do ECG em RGB (uint8). Pixel = 1/px_mm mm."""
    velocidade = float(velocidade or PARAMETROS["velocidade"])
    ganho = float(ganho or PARAMETROS["ganho"])
    filtro = PARAMETROS["filtro"] if filtro is None else filtro
    doze = all(ecg.canal(n) is not None for n in ORDEM_12)
    seg = 2.5
    linha_mm = 3.0 * ganho + 10.0                       # altura de cada linha (3 mV de faixa)
    margem_mm = 10.0
    if doze:
        largura_mm = margem_mm + 4 * seg * velocidade + 10
        linhas = 4                                      # 3 de derivações + ritmo
    else:
        dur = min(10.0, max(len(c.mv) / c.fs for c in ecg.canais)) if ecg.canais else 10.0
        largura_mm = margem_mm + dur * velocidade + 10
        linhas = max(1, len(ecg.canais))
    altura_mm = linhas * linha_mm + 14
    W, H = int(largura_mm * px_mm), int(altura_mm * px_mm)
    img = np.full((H, W, 3), (255, 250, 248), np.uint8)
    # grade: 1 mm clara, 5 mm forte
    for mm in range(int(largura_mm) + 1):
        x = int(mm * px_mm)
        if x < W:
            img[:, x] = (240, 190, 190) if mm % 5 == 0 else (250, 222, 222)
    for mm in range(int(altura_mm) + 1):
        y = int(mm * px_mm)
        if y < H:
            img[y, :] = np.minimum(img[y, :], np.array((240, 190, 190) if mm % 5 == 0 else (250, 222, 222),
                                                       np.uint8))

    def tracar(y0_mm: float, x0_mm: float, sinal: np.ndarray, fs: float, t0: float, t1: float, nome: str):
        a, b = int(t0 * fs), min(len(sinal), int(t1 * fs))
        if b <= a:
            return
        s = sinal[a:b]
        xs = (x0_mm + (np.arange(len(s)) / fs) * velocidade) * px_mm
        ys = (y0_mm - s * ganho) * px_mm
        _linha(img, xs, ys, (20, 20, 20))
        _texto(img, nome, int(x0_mm * px_mm) + 4, int((y0_mm - 1.2 * ganho) * px_mm))

    def pulso(y0_mm: float):
        x0 = 2.0
        pts_x = np.array([x0, x0 + 1, x0 + 1, x0 + 6, x0 + 6, x0 + 7]) * px_mm
        pts_y = np.array([y0_mm, y0_mm, y0_mm - ganho, y0_mm - ganho, y0_mm, y0_mm]) * px_mm
        _linha(img, pts_x, pts_y, (20, 20, 20))

    proc = {c.nome: (filtrar(c.mv, c.fs) if filtro else c.mv) for c in ecg.canais}
    fs = {c.nome: c.fs for c in ecg.canais}
    if doze:
        grade = (("I", "aVR", "V1", "V4"), ("II", "aVL", "V2", "V5"), ("III", "aVF", "V3", "V6"))
        for r, nomes in enumerate(grade):
            y0 = 8 + r * linha_mm + linha_mm / 2
            pulso(y0)
            for c, n in enumerate(nomes):
                t0 = c * seg
                tracar(y0, margem_mm + c * seg * velocidade, proc[n], fs[n], t0, t0 + seg, n)
        y0 = 8 + 3 * linha_mm + linha_mm / 2
        pulso(y0)
        tracar(y0, margem_mm, proc["II"], fs["II"], 0.0, 4 * seg, "II")
    else:
        for r, c in enumerate(ecg.canais):
            y0 = 8 + r * linha_mm + linha_mm / 2
            pulso(y0)
            tracar(y0, margem_mm, proc[c.nome], c.fs, 0.0, (largura_mm - margem_mm - 10) / velocidade, c.nome)
    _texto(img, f"{velocidade:g} mm/s   {ganho:g} mm/mV" + ("   filtro 0,5-40 Hz" if filtro else ""),
           int(margem_mm * px_mm), H - int(4 * px_mm))
    return img


def _linha(img: np.ndarray, xs: np.ndarray, ys: np.ndarray, cor) -> None:
    """Polilinha de 2 px, vetorizada: cada segmento vira pontos a cada pixel."""
    H, W = img.shape[:2]
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    if len(xs) < 2:
        return
    dx, dy = np.diff(xs), np.diff(ys)
    n = (np.ceil(np.maximum(np.abs(dx), np.abs(dy))).astype(int) + 1)
    seg = np.repeat(np.arange(len(dx)), n)
    inicio = np.repeat(np.cumsum(n) - n, n)
    frac = (np.arange(int(n.sum())) - inicio) / np.repeat(np.maximum(n - 1, 1), n)
    px = np.round(xs[seg] + dx[seg] * frac).astype(int)
    py = np.round(ys[seg] + dy[seg] * frac).astype(int)
    for ox, oy in ((0, 0), (1, 0), (0, 1)):
        qx, qy = px + ox, py + oy
        ok = (qx >= 0) & (qx < W) & (qy >= 0) & (qy < H)
        img[qy[ok], qx[ok]] = cor


_FONTE = {}


def _texto(img: np.ndarray, texto: str, x: int, y: int) -> None:
    """Texto com o QPainter (se houver Qt); sem Qt, nada."""
    try:
        from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
    except ImportError:
        return
    if QGuiApplication.instance() is None:       # sem a aplicação Qt, sem fonte: sai sem texto
        return
    h, w = img.shape[:2]
    q = QImage(img.data, w, h, img.strides[0], QImage.Format_RGB888)
    p = QPainter(q)
    try:
        f = QFont()
        f.setPixelSize(max(12, PX_POR_MM * 3))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(20, 20, 20))
        p.drawText(x, y, texto)
    finally:
        p.end()
