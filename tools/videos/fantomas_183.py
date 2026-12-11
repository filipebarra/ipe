"""Exames sintéticos (desenhados, não são pacientes) para os vídeos das novidades da 0.100.183.

Cada função grava uma série DICOM numa pasta, com o paciente EXEMPLO^NOVIDADES e um accession próprio:

- PERF183  TC de perfusão de crânio: córtex, substância branca, ventrículos, um território isquêmico (núcleo e
           penumbra) e artéria/seio venoso
- DTI183   RM de difusão com 12 direções: corpo caloso (esquerda-direita), tratos corticoespinhais (cima-baixo)
           e feixes anteroposteriores
- FLX183   RM de contraste de fase (magnitude + fase) com a aorta ascendente e a descendente no ciclo
- ECG183   ECG de 12 derivações (Waveform)
- EMD183   RM de coluna total em três estações sagitais (brilho diferente em cada uma)
- ANG183   angio-TC do abdome: aorta com ramos e ilíacas, coluna com discos e costelas
- COL183   TC de colonografia: o cólon cheio de ar, com pregas, curvando no abdome
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from pydicom.uid import generate_uid

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "tests"))
from dicom_sintetico import gravar_ecg, gravar_serie  # noqa: E402

PACIENTE = ("EXEMPLO^NOVIDADES", "EX183")
RNG = np.random.default_rng(183)


def _hora(seg: float) -> str:
    hh, mm, ss = int(seg // 3600), int(seg % 3600 // 60), seg % 60
    return f"{hh:02d}{mm:02d}{ss:09.6f}"


# ------------------------------------------------------------------------------------------------ crânio
def _cabeca(n: int, px: float):
    """Máscaras de uma cabeça axial (n×n, pixel px mm): crânio, córtex, substância branca, ventrículos."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    cy, cx = n / 2, n / 2
    a, b = 72 / px, 88 / px                        # semieixos em pixels (esquerda-direita, frente-trás)
    r = np.sqrt(((x - cx) / a) ** 2 + ((y - cy) / b) ** 2)
    pele = r < 1.08
    osso = (r >= 0.965) & (r < 1.05)
    cerebro = r < 0.96
    # sulcos: o córtex ondula
    ang = np.arctan2(y - cy, x - cx)
    borda = 0.80 + 0.04 * np.sin(ang * 14)
    branca = r < borda
    cortex = cerebro & ~branca
    rv = np.sqrt(((x - cx) / (0.16 * a)) ** 2 + ((y - cy + 0.05 * b) / (0.45 * b)) ** 2)
    ventr = (rv < 1) & (np.abs(x - cx) > 0.03 * a)
    return dict(pele=pele, osso=osso, cerebro=cerebro, cortex=cortex, branca=branca & ~ventr, ventr=ventr,
                x=x, y=y, cx=cx, cy=cy, a=a, b=b)


def perfusao(pasta: Path, study: str | None = None) -> str:
    """TC de perfusão: 4 cortes × 36 tempos (1,5 s). Território da ACM esquerda (à direita na imagem) com núcleo
    (fluxo muito baixo) e penumbra (fluxo menor e atrasado)."""
    n, px, nz, T, DT = 128, 1.6, 4, 36, 1.5
    study = study or generate_uid()
    t = np.arange(T) * DT
    xg = np.clip(t - 7.0, 0, None)
    aif = xg ** 3 * np.exp(-xg / 1.6)
    aif = aif / aif.max() * 380

    def tecido(cbf, mtt, atraso=0.0):
        R = np.exp(-t / mtt)
        a = np.interp(t - atraso, t, aif, left=0)
        return cbf * np.convolve(a, R)[:T] * DT

    m = _cabeca(n, px)
    x, y, cx, cy = m["x"], m["y"], m["cx"], m["cy"]
    ang = np.degrees(np.arctan2(y - cy, x - cx))
    territorio = m["cerebro"] & (x > cx + 6) & (ang > -55) & (ang < 40)
    nucleo = territorio & (np.hypot(x - (cx + 0.55 * m["a"]), y - cy) < 0.28 * m["a"])
    penumbra = territorio & ~nucleo
    base = np.full((n, n), -1000.0)
    base[m["pele"]] = 30
    base[m["cerebro"]] = 34
    base[m["cortex"]] = 40
    base[m["ventr"]] = 6
    base[m["osso"]] = 1100
    fatias, pos, extra = [], [], []
    for k in range(T):
        for z in range(nz):
            s = base.copy()
            s[m["cortex"] & ~territorio] += tecido(0.011, 3.8)[k]
            s[m["branca"] & ~territorio] += tecido(0.0045, 5.0)[k]
            s[penumbra & m["cortex"]] += tecido(0.0065, 6.5, 3.0)[k]
            s[penumbra & m["branca"]] += tecido(0.0030, 7.0, 3.0)[k]
            s[nucleo] += tecido(0.0012, 9.0, 4.5)[k]
            s[m["pele"] & ~m["osso"] & ~m["cerebro"]] += tecido(0.004, 4.0)[k]
            # artérias (ACM) e seio sagital superior
            for (ax, ay) in ((cx - 14, cy - 4), (cx + 14, cy - 4), (cx, cy - 30)):
                s[(x - ax) ** 2 + (y - ay) ** 2 < 2.2 ** 2] = 40 + aif[k]
            s[(x - cx) ** 2 + (y - (cy + 0.92 * m["b"] - 3)) ** 2 < 3.0 ** 2] = \
                40 + 0.85 * np.interp(t[k] - 4.5, t, aif, left=0)
            s += RNG.normal(0, 2.0, s.shape)
            fatias.append(np.round(s).astype(np.int16))
            pos.append((-n * px / 2, -n * px / 2, 8.0 * z))
            extra.append({"AcquisitionTime": _hora(36000 + k * DT), "WindowCenter": 40, "WindowWidth": 80})
    gravar_serie(pasta, fatias, study=study, modality="CT", descricao="PERFUSAO CEREBRAL 5mm", numero=4,
                 posicoes=pos, pixel=(px, px), espessura=5.0, patient=PACIENTE, accession="PERF183",
                 study_desc="TC PERFUSAO CRANIO", por_fatia=extra)
    return study


def dti(pasta: Path, study: str | None = None) -> str:
    """RM de DTI: 96×96 × 20 cortes (2 mm, 3 mm), b0 + 12 direções a b = 1000."""
    n, px, nz, dz, B = 96, 2.2, 20, 3.0, 1000.0
    study = study or generate_uid()
    dirs = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, 0, 1], [0, 1, 1],
                     [1, -1, 0], [1, 0, -1], [0, 1, -1], [1, 1, 1], [-1, 1, 1], [1, -1, 1]], float)
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    m = _cabeca(n, px)
    x, y, cx, cy = m["x"], m["y"], m["cx"], m["cy"]
    # campo de direções (por corte z) e FA: 0 = isotrópico
    vol_dir = np.zeros((nz, n, n, 3))
    forte = np.zeros((nz, n, n), bool)
    for z in range(nz):
        # corpo caloso: faixa esquerda-direita no meio, nos cortes 11–14, arqueando para frente/trás
        if 10 <= z <= 14:
            arco = (np.abs(x - cx) < 0.62 * m["a"]) & (np.abs(y - cy - 0.0006 * (x - cx) ** 2 * 6) < 4.5)
            arco &= m["cerebro"]
            vol_dir[z][arco] = (1, 0, 0)
            forte[z] |= arco
        # feixes anteroposteriores (cíngulo / fascículo longitudinal) dos dois lados, cortes 8–16
        if 7 <= z <= 16:
            for lado in (-1, 1):
                ap = (np.abs(x - (cx + lado * 0.42 * m["a"])) < 3.2) & (np.abs(y - cy) < 0.62 * m["b"])
                ap &= ~forte[z]
                vol_dir[z][ap] = (0, 1, 0)
                forte[z] |= ap
        # corticoespinhais: colunas verticais, todos os cortes
        for lado in (-1, 1):
            cs = (np.hypot(x - (cx + lado * 0.22 * m["a"]), y - (cy + 0.12 * m["b"])) < 3.8) & ~forte[z]
            vol_dir[z][cs] = (0, 0.25 * lado, 1)
            forte[z] |= cs
    vol_dir /= np.linalg.norm(vol_dir, axis=-1, keepdims=True).clip(1e-9)
    s0 = np.zeros((n, n))
    s0[m["cerebro"]] = 900
    s0[m["cortex"]] = 1000
    s0[m["ventr"]] = 1800
    s0[m["pele"] & ~m["cerebro"]] = 250
    s0[m["osso"]] = 40
    md = np.where(m["ventr"], 3.0e-3, 0.8e-3)
    fatias, pos, extra = [], [], []
    volumes = [None] + list(dirs)
    for a, g in enumerate(volumes):
        for z in range(nz):
            if g is None:
                s = s0.copy()
            else:
                s = s0 * np.exp(-B * md)
                v = vol_dir[z][forte[z]]
                l1, l2 = 1.7e-3, 0.3e-3
                gv = v @ g
                adc = l2 + (l1 - l2) * gv ** 2
                s[forte[z]] = s0[forte[z]] * np.exp(-B * adc)
            s = np.abs(s + RNG.normal(0, 6, s.shape))
            fatias.append(np.round(s).astype(np.uint16))
            pos.append((-n * px / 2, -n * px / 2, dz * z))
            e = {"DiffusionBValue": 0.0 if g is None else B, "EchoTime": 85.0}
            if g is not None:
                e["DiffusionGradientOrientation"] = [float(c) for c in g]
            extra.append(e)
    gravar_serie(pasta, fatias, study=study, descricao="DTI 12 DIR b1000", numero=8, posicoes=pos,
                 pixel=(px, px), espessura=dz, patient=PACIENTE, accession="DTI183", study_desc="RM CRANIO DTI",
                 por_fatia=extra)
    # uma T1 do mesmo exame, para a tratografia ter onde aparecer
    t1 = []
    for z in range(nz):
        s = np.zeros((n, n))
        s[m["pele"]] = 500
        s[m["osso"]] = 60
        s[m["cerebro"]] = 520
        s[m["branca"]] = 700
        s[m["ventr"]] = 150
        t1.append(np.round(s + RNG.normal(0, 8, s.shape)).clip(0).astype(np.uint16))
    gravar_serie(pasta, t1, study=study, descricao="AX T1", numero=3,
                 posicoes=[(-n * px / 2, -n * px / 2, dz * z) for z in range(nz)], pixel=(px, px), espessura=dz,
                 patient=PACIENTE, accession="DTI183", study_desc="RM CRANIO DTI", forr=None)
    return study


def fluxo(pasta: Path, study: str | None = None) -> str:
    """Contraste de fase através do plano, 25 fases: aorta ascendente (sobe) e descendente (desce)."""
    n, px, F, RR, VENC = 128, 1.6, 25, 900.0, 200.0
    study = study or generate_uid()
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    corpo = ((x - 64) / 58) ** 2 + ((y - 66) / 44) ** 2 < 1
    coracao = ((x - 58) / 22) ** 2 + ((y - 72) / 17) ** 2 < 1
    asc = (x - 56) ** 2 + (y - 50) ** 2
    desc = (x - 76) ** 2 + (y - 82) ** 2
    pulm = (x - 44) ** 2 + (y - 52) ** 2
    t = np.arange(F) * RR / F
    sist = np.where(t < 330, np.clip(np.sin(np.pi * t / 330), 0, None) ** 1.5, 0.0)
    regurg = np.where((t > 360) & (t < 650), -0.10 * np.sin(np.pi * (t - 360) / 290), 0.0)
    onda = sist + regurg                                     # fração do pico
    fatias, extra = [], []
    for k in range(F):
        mag = np.zeros((n, n))
        mag[corpo] = 300
        mag[coracao] = 420
        for d2, r in ((asc, 13), (desc, 9), (pulm, 11)):
            mag[d2 < r ** 2] = 500 + 500 * max(onda[k], 0)
        mag += RNG.normal(0, 10, mag.shape)
        v = np.zeros((n, n))
        v[asc < 13 ** 2] = 150 * onda[k] * (1 - asc[asc < 13 ** 2] / 13 ** 2 * 0.6)
        v[desc < 9 ** 2] = -110 * np.clip(np.interp(t[k] - 60, t, onda), -1, 1) * (1 - desc[desc < 9 ** 2] / 81 * 0.6)
        v[pulm < 11 ** 2] = -95 * sist[k] * (1 - pulm[pulm < 121] / 121 * 0.6)
        v += RNG.normal(0, 3, v.shape) * corpo + RNG.normal(0, 60, v.shape) * ~corpo
        v = np.clip(v, -VENC, VENC)
        fatias.append(np.round(mag).clip(0, 4095).astype(np.int32))
        extra.append({"ImageType": ["ORIGINAL", "PRIMARY", "M", "ND"], "TriggerTime": float(t[k])})
        fatias.append(np.round(v / VENC * 2048 + 2048).clip(0, 4095).astype(np.int32))
        extra.append({"ImageType": ["ORIGINAL", "PRIMARY", "P", "ND"], "TriggerTime": float(t[k])})

    def priv(ds, k):
        ds.add_new((0x0051, 0x1014), "LO", "v200through")
        ds.BitsStored, ds.HighBit, ds.NominalInterval = 12, 11, RR
    gravar_serie(pasta, fatias, study=study, modality="MR", descricao="FLOW AORTA VENC200", numero=12,
                 posicoes=[(-n * px / 2, -n * px / 2, 0.0)] * len(fatias), pixel=(px, px), patient=PACIENTE,
                 accession="FLX183", study_desc="RM CARDIACA", por_fatia=extra, extra=priv)
    return study


def ecg(pasta: Path) -> str:
    study = generate_uid()
    gravar_ecg(pasta, study=study, accession="ECG183", fc=68.0)
    return study


def coluna(pasta: Path, study: str | None = None) -> str:
    """RM sagital T2 de coluna total em 3 estações (z de 0 a −720 mm), com ganhos 0,8 / 1,0 / 1,25."""
    study = study or generate_uid()
    H, L, NX = 720, 150, 6                          # altura (mm), profundidade (mm), cortes sagitais
    zz, yy = np.mgrid[0:H, 0:L].astype(np.float32)
    # curva da coluna: lordose cervical, cifose torácica, lordose lombar
    eixo = 78 + 10 * np.sin(zz / H * 2 * np.pi * 1.0 + 0.6)
    img = np.full((H, L), 0.0)
    img[(yy > 12) & (yy < 140)] = 220                               # partes moles
    img[(yy > 12) & (yy < 22)] = 600                                # gordura subcutânea posterior
    corpo_v = (yy > eixo - 14) & (yy < eixo + 14)
    nivel = (zz - 20) % 30
    vert = corpo_v & (nivel > 5) & (zz > 20)
    disco = corpo_v & (nivel <= 5) & (zz > 20)
    img[vert] = 380
    img[disco] = 820
    canal = (yy > eixo - 26) & (yy <= eixo - 14)
    img[canal] = 1000                                                # LCR
    cordao = (yy > eixo - 22) & (yy < eixo - 17) & (zz < 470)
    img[cordao] = 420
    img[(yy < eixo - 30) & (yy > eixo - 44) & ~((zz - 20) % 30 < 12)] = 300   # processos espinhosos
    img[zz < 20] = np.where((yy[zz < 20] > 40) & (yy[zz < 20] < 120), 500, 0)
    forr = generate_uid()
    for n, (j0, j1, ganho) in enumerate(((0, 280, 0.8), (240, 500, 1.0), (460, 720, 1.25)), 1):
        fatias = []
        for k in range(NX):
            a = img[j0:j1] * ganho * (1 - 0.08 * abs(k - NX / 2)) + RNG.normal(0, 12, (j1 - j0, L))
            fatias.append(np.round(a).clip(0).astype(np.uint16))
        pos = [(float(k * 3.0), 0.0, -float(j0)) for k in range(NX)]
        gravar_serie(pasta, fatias, study=study, modality="MR", descricao=f"SAG T2 COLUNA estacao {n}", numero=n,
                     posicoes=pos, orientacao=(0, 1, 0, 0, 0, -1), forr=forr, espessura=3.0, patient=PACIENTE,
                     accession="EMD183", study_desc="RM COLUNA TOTAL")
    return study


def _angio_volume():
    """(z, y, x) a 1,5 mm: aorta abdominal com tronco celíaco, mesentérica, renais e ilíacas; coluna e costelas."""
    nz, ny, nx = 150, 150, 170
    z, y, x = np.mgrid[0:nz, 0:ny, 0:nx].astype(np.float32)
    d = np.full((nz, ny, nx), -1000.0, np.float32)
    corpo = ((x - 85) / 78) ** 2 + ((y - 72) / 58) ** 2 < 1
    d[corpo] = 45
    gordura = corpo & ~(((x - 85) / 70) ** 2 + ((y - 72) / 50) ** 2 < 1)
    d[gordura] = -90
    # coluna: corpos vertebrais com cortical, separados por discos; arco posterior
    rv = np.hypot(x - 85, y - 98)
    nivel = z % 18
    corpo_v = rv < 13
    d[corpo_v & (nivel > 3)] = 260
    d[corpo_v & (nivel > 3) & (rv > 10.5)] = 1000
    d[corpo_v & (nivel <= 3)] = 80
    arco = (np.abs(x - 85) < 10) & (y > 108) & (y < 128) & (nivel > 5) & (nivel < 15)
    d[arco & ~((np.abs(x - 85) < 4) & (y < 117))] = 800
    for lado in (-1, 1):                                            # processos transversos
        tp = (np.abs(x - 85 - lado * 18) < 7) & (np.abs(y - 102) < 3) & (nivel > 7) & (nivel < 12)
        d[tp] = 850
    # costelas nos cortes de cima (z < 55)
    for z0 in range(4, 56, 18):
        for lado in (-1, 1):
            th = np.linspace(-0.2, 2.1, 160)
            for tt in th:
                cxr = 85 + lado * (20 + 55 * np.sin(tt))
                cyr = 100 - 50 * (1 - np.cos(tt))
                zc = z0 + 6 * tt
                i0, j0, k0 = int(zc), int(cyr), int(cxr)
                if 0 <= i0 < nz - 3 and 0 <= j0 < ny - 3 and 0 <= k0 < nx - 3:
                    d[i0:i0 + 5, j0:j0 + 4, k0:k0 + 4] = 950
    # aorta: tubo anterior à coluna, até a bifurcação em z = 115; ilíacas abrindo
    contraste = 360.0
    ra = np.hypot(x - 85, y - 74)
    d[(ra < 9) & (z < 115)] = contraste
    d[(ra >= 8) & (ra < 9) & (z > 60) & (z < 70) & (x < 80)] = 900       # placa calcificada
    for lado in (-1, 1):
        cxi = 85 + lado * (z - 113) * 0.55
        ri = np.hypot(x - cxi, y - 76 - (z - 113) * 0.15)
        d[(ri < 6) & (z >= 113)] = contraste
        # renais: saem para os lados em z ≈ 48
        rr = np.hypot(z - 48, y - 76)
        d[(rr < 3.2) & (np.sign(x - 85) == lado) & (np.abs(x - 85) > 8) & (np.abs(x - 85) < 52)] = contraste
        rim = (((x - 85 - lado * 58) / 13) ** 2 + ((y - 90) / 18) ** 2 + ((z - 50) / 28) ** 2) < 1
        d[rim & (d < 100)] = 170
    # tronco celíaco e mesentérica superior: para frente e para baixo
    for zc, comp in ((30, 26), (42, 70)):
        for s in np.linspace(0, 1, 90):
            yc = 66 - 22 * min(s * 3, 1)
            zt = zc + comp * max(0, s - 0.33)
            ii, jj = int(zt), int(yc)
            if 0 <= ii < nz - 3:
                m = (np.abs(z[ii - 3:ii + 4] - zt) < 3.5)
                sl = d[max(ii - 3, 0):ii + 4]
                q = np.hypot(x[0] - 85, y[0] - jj) < 3.4
                sl[:, q] = np.where(m[:, q], contraste, sl[:, q])
    for ax in range(3):                                              # volume parcial (borda suave)
        d = (np.roll(d, 1, ax) + d + np.roll(d, -1, ax)) / 3
    d += RNG.normal(0, 4, d.shape).astype(np.float32)
    return d


def angio(pasta: Path, study: str | None = None) -> str:
    study = study or generate_uid()
    d = _angio_volume()
    px = 1.5
    fatias = [np.round(d[k]).astype(np.int16) for k in range(d.shape[0])]
    pos = [(-d.shape[2] * px / 2, -d.shape[1] * px / 2, -1.5 * k) for k in range(d.shape[0])]
    gravar_serie(pasta, fatias, study=study, modality="CT", descricao="ANGIO AORTA 1.5mm", numero=3,
                 posicoes=pos, pixel=(px, px), espessura=1.5, patient=PACIENTE, accession="ANG183",
                 study_desc="ANGIO-TC DE AORTA ABDOMINAL",
                 por_fatia=[{"WindowCenter": 150, "WindowWidth": 600}] * len(fatias))
    return study


def colon(pasta: Path, study: str | None = None) -> str:
    """Cólon com ar: tubo de ~22 mm curvando em S, com pregas semilunares a cada ~18 mm."""
    study = study or generate_uid()
    nz, ny, nx, px = 160, 128, 128, 1.0
    z, y, x = np.mgrid[0:nz, 0:ny, 0:nx].astype(np.float32)
    d = np.full((nz, ny, nx), -1000.0, np.float32)
    corpo = ((x - 64) / 60) ** 2 + ((y - 64) / 50) ** 2 < 1
    d[corpo] = 35
    cx = 64 + 26 * np.sin(z / 40.0)
    cy = 64 + 14 * np.cos(z / 33.0)
    r = np.hypot(x - cx, y - cy)
    ang = np.arctan2(y - cy, x - cx)
    # pregas: o raio diminui em anéis, cada uma num lado (semilunares)
    prega = np.exp(-(((z % 18) - 9) / 1.6) ** 2) * (0.5 + 0.5 * np.cos(ang - (z // 18) * 2.1))
    raio = 11.5 - 5.5 * prega
    d[corpo & (r < raio)] = -980
    d[corpo & (r >= raio) & (r < raio + 2.5)] = 55                    # parede
    for ax in range(3):
        d = (np.roll(d, 1, ax) + d + np.roll(d, -1, ax)) / 3
    d += RNG.normal(0, 5, d.shape).astype(np.float32)
    fatias = [np.round(d[k]).astype(np.int16) for k in range(nz)]
    pos = [(-nx * px / 2, -ny * px / 2, -1.0 * k) for k in range(nz)]
    gravar_serie(pasta, fatias, study=study, modality="CT", descricao="COLONOGRAFIA SUPINO 1mm", numero=2,
                 posicoes=pos, pixel=(px, px), espessura=1.0, patient=PACIENTE, accession="COL183",
                 study_desc="COLONOGRAFIA POR TC",
                 por_fatia=[{"WindowCenter": -300, "WindowWidth": 1500}] * nz)
    return study


def gravar_todos(pasta: Path) -> Path:
    import pydicom
    pasta = Path(pasta)
    perfusao(pasta / "perf")
    dti(pasta / "dti")
    fluxo(pasta / "fluxo")
    ecg(pasta / "ecg")
    coluna(pasta / "coluna")
    angio(pasta / "angio")
    colon(pasta / "colon")
    for f in (pasta / "ecg").rglob("*.dcm"):
        ds = pydicom.dcmread(f)
        ds.PatientName, ds.PatientID = PACIENTE
        ds.save_as(f, enforce_file_format=True)
    return pasta


if __name__ == "__main__":
    print(gravar_todos(Path(sys.argv[1])))
