"""CBCT sintética de mandíbula e maxila, para gravar os vídeos da odontologia (0.100.175).

Não é exame de ninguém: é um fantoma desenhado com a anatomia básica — arcada inferior com cortical e medular,
canal mandibular dos dois lados, 14 dentes em cada arcada (esmalte, dentina, polpa, raízes), ramos com côndilos
(ATM), palato, falta do 35 (lugar do implante), seios maxilares com um cisto no direito, via aérea com estreitamento, partes moles. Tem uma coroa
metálica no 36 e um implante no 46, com as listras de endurecimento do feixe feitas por reprojeção (o mesmo
modelo do teste do MAR), para a redução de artefato ter o que mostrar.

Uso:  python tools/videos/fantoma_cbct.py PASTA_DE_SAIDA
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

ESP = 0.4                      # mm, isotrópico
NX = NY = 300                  # 120 × 120 mm
NZ = 200                       # 80 mm
X0 = -(NX - 1) / 2 * ESP       # x: esquerda do paciente positiva (LPS)
Y0 = -(NY - 1) / 2 * ESP + 10  # y: posterior positivo
Z0 = 0.0                       # z: base da mandíbula ~ 4 mm

FALTA = 45                     # dente inferior que falta (lugar do implante)
FDI_INF = [47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37]   # da direita (x negativo) para a esquerda


def arco(theta):
    """Curva da arcada (linha do meio do osso alveolar) no plano axial; theta < 0 é a direita do paciente."""
    x = 27.0 * np.sin(theta)
    y = -24.0 * np.cos(theta) + 2.0
    return x, y


def _thetas_dos_dentes():
    """Ângulos dos 14 dentes, mais estreitos na frente (incisivos) e largos atrás (molares)."""
    larg = np.array([10.5, 11.0, 7.0, 7.0, 7.5, 6.0, 5.5])          # 7,6,5,4,3,2,1 (mm, mesiodistal)
    meio = []
    s = 0.0
    for w in larg[::-1]:                                             # da linha média para trás
        meio.append(s + w / 2)
        s += w
    # comprimento de arco → theta (numérico)
    th = np.linspace(0, 1.9, 4000)
    x, y = arco(th)
    comp = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
    t = np.interp(meio, comp, th)
    lado_d = -t[::-1]                                               # 47..41
    return np.concatenate([lado_d, t]), np.concatenate([larg, larg[::-1]])


def fazer_volume(com_artefato: bool = True) -> np.ndarray:
    xs = X0 + ESP * np.arange(NX)
    ys = Y0 + ESP * np.arange(NY)
    zs = Z0 + ESP * np.arange(NZ)
    X, Y = np.meshgrid(xs, ys)                                       # (ny, nx)
    vol = np.full((NZ, NY, NX), -1000.0, np.float32)

    # distância ao arco e parâmetro (theta) mais próximo, no plano axial
    th = np.linspace(-1.75, 1.75, 900)
    ax, ay = arco(th)
    d2 = (X[..., None] - ax) ** 2 + (Y[..., None] - ay) ** 2
    k = np.argmin(d2, axis=-1)
    dist = np.sqrt(d2[np.arange(NY)[:, None], np.arange(NX)[None, :], k])
    tpix = th[k]
    # sinal: fora do arco (vestibular) positivo
    fora = (np.hypot(X / 27.0, (Y - 2.0) / 24.0) > 1.0)
    dsig = np.where(fora, dist, -dist)

    # cabeça: partes moles (elipse) — o rosto à frente, a nuca atrás
    cab = (X / 52.0) ** 2 + ((Y - 8.0) / 50.0) ** 2 < 1.0
    tdente, larg = _thetas_dos_dentes()
    sinus_c = [(-20.0, 4.0, 72.0), (20.0, 4.0, 72.0)]

    for iz, z in enumerate(zs):
        sl = vol[iz]
        sl[cab] = 40.0
        # mandíbula: z 4–32 (crista alveolar), corpo até |theta| 1.75
        if 4.0 <= z <= 32.0:
            meia = 5.5 - 1.5 * max(0.0, (z - 24.0) / 8.0)               # afina na crista
            osso = np.abs(dsig) < meia
            cort = osso & (np.abs(dsig) > meia - 1.6)
            if z < 5.6:
                cort = osso
            sl[osso] = 450.0
            sl[cort] = 1500.0
            # canal mandibular: tubo a z≈12, posterior (|theta| > 0.75), ~1,4 mm de raio
            # canal mandibular: sobe para o ramo atrás; na frente do forame mentual vira o canal incisivo, fino
            at = np.abs(tpix)
            zc = 9.5 + 3.0 * np.maximum(0.0, at - 0.75)
            rc = np.where(at > 0.75, 1.4, 0.6 + 0.8 * np.clip((at - 0.35) / 0.4, 0, 1))
            m = np.where(at > 0.68, np.sqrt(dsig ** 2 + (z - zc) ** 2), 1e9)
            sl[(m < rc + 0.8) & osso] = 1100.0
            sl[(m < rc) & osso] = 60.0
            # forame mentual: o canal sai para vestibular perto do 34/44
            forame = (np.abs(at - 0.70) < 0.045) & (dsig > 0) & (np.abs(z - 9.8) < 1.3) & osso
            sl[forame] = 60.0
        # ramos e côndilos: placas atrás do corpo, subindo até z ~ 72
        for lado in (-1, 1):
            ex, ey = arco(lado * 1.75)
            if 4.0 <= z <= 68.0:
                cy = ey + 2.0 + 0.12 * (z - 4.0)
                ram = (np.abs(X - ex) < 3.0) & (np.abs(Y - cy) < 12.0 - 4.0 * max(0.0, (z - 45) / 23))
                sl[ram] = 450.0
                sl[ram & ((np.abs(X - ex) > 1.6) | (np.abs(Y - cy) > 10.0 - 4.0 * max(0.0, (z - 45) / 23)))] = 1400.0
                # o canal segue dentro do ramo até o forame mandibular (z ~ 22)
                a0 = np.array([ex, ey, 9.5 + 3.0])
                a1 = np.array([ex, ey + 14.0, 22.0])
                dv = a1 - a0
                q = np.stack([X - a0[0], Y - a0[1], np.full_like(X, z - a0[2])], -1)
                tt = np.clip((q @ dv) / float(dv @ dv), 0, 1)
                dd = np.linalg.norm(q - tt[..., None] * dv, axis=-1)
                dentro = ram | (np.abs(dsig) < 5.5)
                sl[(dd < 2.2) & dentro] = 1100.0
                sl[(dd < 1.4) & dentro] = 60.0
            # côndilo e fossa
            cz, cyc = 71.0, ey + 2.0 + 0.12 * 64.0
            cond = ((X - ex) / 9.0) ** 2 + ((Y - cyc) / 4.5) ** 2 + ((z - cz) / 4.0) ** 2 < 1.0
            sl[cond] = 900.0
            fossa = (((X - ex) / 12.0) ** 2 + ((Y - cyc) / 7.5) ** 2 + ((z - cz - 1.0) / 7.0) ** 2 < 1.0) & ~cond \
                & (z > cz + 1.5)
            sl[fossa & ~(((X - ex) / 11.0) ** 2 + ((Y - cyc) / 6.5) ** 2 + ((z - cz - 1.0) / 6.0) ** 2 < 1.0)] = 1300.0
        # maxila: rebordo z 48–60, palato z 58–62 dentro do arco
        if 50.0 <= z <= 74.0:
            osso = np.abs(dsig + 0.5) < 6.0
            sl[osso] = 500.0
            sl[osso & (np.abs(dsig + 0.5) > 4.6)] = 1400.0
            if 66.0 <= z <= 70.0:
                pal = (np.hypot(X / 27.0, (Y - 2.0) / 24.0) < 1.0) & (Y < 14)
                sl[pal] = 1200.0
        # seios maxilares (com parede) e o cisto no direito
        for (sx, sy, sz) in sinus_c:
            e = ((X - sx) / 13.0) ** 2 + ((Y - sy) / 15.0) ** 2 + ((z - sz) / 11.0) ** 2
            sl[(e < 1.0) & (e > 0.82)] = 1200.0
            sl[e < 0.82] = -1000.0
            if sx < 0:
                c = ((X - sx + 2) / 6.0) ** 2 + ((Y - sy - 2) / 5.0) ** 2 + ((z - 65.5) / 4.0) ** 2 < 1.0
                sl[c & (e < 0.82)] = 25.0
            # espessamento da mucosa no assoalho
            if sz - 11 * 0.9 < z < sz - 11 * 0.75:
                sl[(e < 0.82) & (e > 0.6)] = 35.0
        # via aérea: atrás, com estreitamento perto de z 30
        rr = 7.5 - 3.5 * np.exp(-((z - 30.0) / 8.0) ** 2)
        via = ((X / (rr * 1.6)) ** 2 + ((Y - 34.0) / rr) ** 2) < 1.0
        sl[via] = -1000.0
        # coluna (C2/C3): só um bloco ósseo atrás da via aérea
        col = (X / 9.0) ** 2 + ((Y - 52.0) / 8.0) ** 2 < 1.0
        sl[col] = 700.0
        sl[col & ((X / 7.5) ** 2 + ((Y - 52.0) / 6.5) ** 2 > 1.0)] = 1300.0

        # dentes inferiores (coroa z 32–41, raízes 15–32) e superiores (espelhados em z = 45)
        for (t0, w, num) in zip(tdente, larg, FDI_INF):
            cx, cy = arco(t0)
            tg = np.array([27.0 * np.cos(t0), 24.0 * np.sin(t0)])
            tg /= np.linalg.norm(tg)
            u = (X - cx) * tg[0] + (Y - cy) * tg[1]              # mesiodistal
            v = -(X - cx) * tg[1] + (Y - cy) * tg[0]             # vestibulolingual
            molar = abs(num) % 10 >= 6
            prof = 9.5 if molar else (7.0 if abs(num) % 10 >= 4 else 6.0)
            for sup in (False, True):
                if num == FALTA and not sup:
                    continue                                     # espaço sem dente: lugar do implante
                zz = (90.0 - z) if sup else z                      # espelho: superior em 49–58 (coroa) e 58–75
                if 32.0 <= zz <= 41.0:                           # coroa
                    fz = 0.86 * (1.0 - 0.35 * ((zz - 36.0) / 5.0) ** 2)       # coroas com ameias entre elas
                    cor = (u / (w / 2 * fz)) ** 2 + (v / (prof / 2 * fz)) ** 2 < 1.0
                    den = (u / (w / 2 * fz - 1.2)) ** 2 + (v / (prof / 2 * fz - 1.2)) ** 2 < 1.0
                    sl[cor] = 2600.0
                    sl[den] = 1800.0
                    pol = (u / (w / 6)) ** 2 + (v / (prof / 6)) ** 2 < 1.0
                    if zz < 37.0:
                        sl[pol & den] = 120.0
                elif 18.0 <= zz < 32.0:                          # raízes (duas nos molares)
                    afin = (zz - 18.0) / 14.0
                    rr_ = 1.0 + 1.8 * afin
                    for du in ((-w / 4, w / 4) if molar else (0.0,)):
                        raiz = ((u - du) / rr_) ** 2 + (v / (rr_ * 1.3)) ** 2 < 1.0
                        sl[raiz] = 1650.0
                        sl[raiz & (((u - du) / (rr_ * 0.3)) ** 2 + (v / (rr_ * 0.4)) ** 2 < 1.0)] = 120.0
                        lig = (((u - du) / (rr_ + 0.3)) ** 2 + (v / (rr_ * 1.3 + 0.3)) ** 2 < 1.0) & ~raiz
                        sl[lig & (sl > 300)] = 1300.0        # lâmina dura
        # metal: coroa no 36 e implante no 46
        for num in (36, 46):
            i = FDI_INF.index(num)
            cx, cy = arco(tdente[i])
            if num == 36 and 32.0 <= z <= 41.0:
                sl[((X - cx) / 5.4) ** 2 + ((Y - cy) / 5.0) ** 2 < 1.0] = 9000.0
            if num == 46 and 18.0 <= z <= 41.0:
                if z <= 30.0:
                    sl[(X - cx) ** 2 + (Y - cy) ** 2 < 2.0 ** 2] = 9000.0
                else:
                    sl[((X - cx) / 5.0) ** 2 + ((Y - cy) / 4.6) ** 2 < 1.0] = 2300.0   # coroa de porcelana
                    sl[(X - cx) ** 2 + (Y - cy) ** 2 < 1.2 ** 2] = 9000.0              # pilar

    rng = np.random.default_rng(7)
    if com_artefato:
        from ipe.imaging import dental_mar as M
        geo = M._geometria((NY, NX))
        for iz in range(NZ):
            img = vol[iz] + 1000.0
            met = img > 6000
            if not met.any():
                continue
            S = M.projetar(img, geo)
            traco = M.projetar(met.astype(np.float32), geo)
            art = M.retroprojetar_filtrado(S - 120.0 * traco ** 2 + rng.normal(0, 150, S.shape) * (traco > 0),
                                           geo, img.shape)
            vol[iz] = art - 1000.0
    vol += rng.normal(0, 25, vol.shape).astype(np.float32)
    return np.clip(vol, -1024, 15000)


def gravar(out: Path) -> list[Path]:
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, PYDICOM_IMPLEMENTATION_UID, generate_uid
    vol = fazer_volume()
    out = Path(out) / "CBCT_EXEMPLO"
    out.mkdir(parents=True, exist_ok=True)
    st, se, fr = generate_uid(), generate_uid(), generate_uid()
    hoje = date.today().strftime("%Y%m%d")
    files = []
    for iz in range(NZ):
        meta = FileMetaDataset()
        meta.MediaStorageSOPClassUID = CTImageStorage
        meta.MediaStorageSOPInstanceUID = generate_uid()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        meta.ImplementationClassUID = PYDICOM_IMPLEMENTATION_UID
        ds = Dataset()
        ds.file_meta = meta
        ds.SpecificCharacterSet = "ISO_IR 192"
        ds.SOPClassUID = CTImageStorage
        ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
        ds.PatientName = "EXEMPLO^Odonto"
        ds.PatientID = "EXODONTO1"
        ds.PatientBirthDate = "19800101"
        ds.PatientSex = "O"
        ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = st, se, fr
        ds.StudyDate = ds.SeriesDate = hoje
        ds.StudyTime = "100000"
        ds.AccessionNumber = "ODONTO1"
        ds.StudyDescription = "CBCT MANDÍBULA E MAXILA (FANTOMA)"
        ds.SeriesDescription = "CBCT 0.4 mm"
        ds.StudyID = "1"
        ds.SeriesNumber = 1
        ds.InstanceNumber = iz + 1
        ds.Modality = "CT"
        ds.Manufacturer = "Fantoma"
        ds.ImageType = ["ORIGINAL", "PRIMARY", "AXIAL"]
        ds.ImagePositionPatient = [X0, Y0, Z0 + ESP * iz]
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        ds.SliceLocation = Z0 + ESP * iz
        ds.SliceThickness = ESP
        ds.PixelSpacing = [ESP, ESP]
        ds.RescaleIntercept = -1024
        ds.RescaleSlope = 1
        ds.WindowCenter = 600
        ds.WindowWidth = 3500
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.Rows, ds.Columns = NY, NX
        ds.BitsAllocated = ds.BitsStored = 16
        ds.HighBit = 15
        ds.PixelRepresentation = 0
        ds.PixelData = np.clip(vol[iz] + 1024, 0, 65535).astype(np.uint16).tobytes()
        p = out / f"{iz:04d}.dcm"
        ds.save_as(p, enforce_file_format=True)
        files.append(p)
    return files


if __name__ == "__main__":
    print(len(gravar(Path(sys.argv[1]))), "cortes")
