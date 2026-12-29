"""Exportar exames com as marcações para **treinar IA** (0.100.179).

Pedido dele (08/12/2026): um amigo pediu para exportar as segmentações e as medidas para treinar IAs. Escolhas:
NIfTI no formato do **nnU-Net** para os volumes (TC, RM, PET…) e **COCO** para as imagens 2D (mamografia, RX, US).
Máscara ou coordenada? As duas, cada uma onde faz sentido:

- segmentações (as das estruturas, as lesões 3D, as SEG — das IAs também, se quiser) e ROIs (elipse, retângulo,
  polígono) viram **máscara**: o mapa de rótulos do nnU-Net (`labelsTr`) e, no 2D, o polígono/RLE do COCO e um PNG de
  rótulos por imagem;
- o resto (régua, ângulo, Cobb, seta, texto, pontos da ortopedia…) vira **coordenada** em `medidas.json`: os pontos em
  pixel/voxel e em mm (LPS, o sistema do DICOM), com os valores que o Ipê mostra.

A saída:

    <destino>/
      LEIA-ME.md
      casos.csv                              um caso por série exportada
      medidas.json                           as marcações que não são máscara
      nnUNet_raw/Dataset001_Ipe/
        dataset.json                         rótulos, canais, quantos casos
        imagesTr/caso_0001_0000.nii.gz       o volume (valores reais: HU na TC)
        labelsTr/caso_0001.nii.gz            o mapa de rótulos na mesma grade
      volumes_sem_mascara/caso_0002_0000.nii.gz   séries 3D só com medidas (o nnU-Net não aceita caso sem máscara)
      coco/
        annotations.json                     images, annotations (polígono ou RLE + caixa), categories
        images/caso_0003_0001.png
        masks/caso_0003_0001.png             o mapa de rótulos da imagem (0 = fundo)

0.100.180 — **a revisão do médico manda** (pedido dele: melhorar uma IA a partir das próprias recusas). Cada segmento
de uma SEG feita por IA é ligado ao achado de IA revisado (pelo número do segmento e pelo rótulo):

- confirmado ou corrigido → entra como rótulo (verdade);
- descartado → **não** entra como rótulo; vai para `negativos/` (3D, mapa de rótulos na mesma grade) e para
  `coco/annotations_descartadas.json` (2D) — exemplo negativo para quem quiser;
- ainda sugerido (ninguém revisou) → fica fora, a não ser que se peça;
- SEG de IA sem achados para revisar (órgãos do TotalSegmentator, por exemplo) → entra como antes, marcada "sem
  revisão".

`revisao_ia.json` lista cada máscara de IA com o estado, quem revisou, quando, modelo e versão, e para onde foi;
`classificacoes.csv` traz as classificações de exame revisadas (densidade mamária, calcificação vascular): o que a IA
sugeriu e o que o médico deixou.

Nada sai com o nome do paciente: os arquivos se chamam `caso_NNNN`, o NIfTI e o PNG não têm cabeçalho DICOM, e as
tarjas do exame são aplicadas aos PNG. O nome, o ID e os UIDs só vão ao `casos.csv` se a pessoa pedir (e tiver a
permissão de exportar identificado). Sem Qt.
"""
from __future__ import annotations

import csv
import json
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from ipe.exporter.core import Cancelled, ExportItem

log = logging.getLogger(__name__)

#: modalidades que saem como imagens 2D (COCO), mesmo com muitos quadros
MODALIDADES_2D = {"MG", "CR", "DX", "US", "XA", "RF", "IO", "PX", "OT", "SC", "ES", "XC", "GM", "OP", "DOC", "IVUS"}
#: modalidades que não são imagem (objetos que desenham sobre as outras, relatórios…)
NAO_IMAGEM = {"SEG", "SR", "RTSTRUCT", "PR", "KO", "RTPLAN", "RTDOSE", "RTRECORD", "REG", "DOC", "AU", "ECG", "PLAN"}
MIN_CORTES_3D = 5
ROI_KINDS = ("ellipse", "rect", "polygon")
NAO_SAEM = ("tarja", "calibration")
PONTOS_ELIPSE = 64


@dataclass
class Opcoes:
    formato_2d: str = "png8"          # png8 (janela do arquivo) | png16 (valores originais)
    so_marcadas: bool = True          # só as séries/imagens com marcação
    identificar: bool = False         # nome, ID e UIDs no casos.csv
    mascaras_ia: bool = True          # incluir as SEG feitas por IA (algoritmo AUTOMATIC)
    # 0.100.180: a revisão manda
    ia_sugeridas: bool = False        # máscaras de achados de IA ainda não revisados entram como rótulo
    negativos: bool = True            # as descartadas vão para negativos/ e annotations_descartadas.json
    nome: str = "Ipe"                 # DatasetNNN_<nome>
    numero: int = 1
    #: 0.100.183: rótulos fixos das classes de anotação (nome -> número), para o mesmo número em todo dataset
    classes: dict = field(default_factory=dict)


@dataclass
class Resultado:
    dest: Path
    casos_3d: int = 0
    casos_sem_mascara: int = 0
    imagens_2d: int = 0
    anotacoes_coco: int = 0
    medidas: int = 0
    rotulos_3d: dict = field(default_factory=dict)
    rotulos_2d: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    revisao: dict = field(default_factory=dict)       # 0.100.180: destino -> quantas máscaras de IA

    @property
    def images(self) -> int:
        return self.casos_3d + self.casos_sem_mascara + self.imagens_2d


class Rotulos:
    """Nome -> número, o mesmo número para o mesmo nome em todo o dataset (sem diferença de maiúsculas)."""

    def __init__(self, fixos: dict | None = None):
        self.ids: dict[str, int] = {}
        self.nomes: dict[int, str] = {}
        self.origem: dict[int, set] = {}
        self.fixos = {" ".join(str(k).split()).casefold(): int(v) for k, v in (fixos or {}).items()}

    def id(self, nome: str, origem: str = "manual") -> int:
        nome = " ".join(str(nome or "").split()) or "estrutura"
        chave = nome.casefold()
        if chave not in self.ids:
            usados = set(self.ids.values()) | set(self.fixos.values())
            n = self.fixos.get(chave) or next(k for k in range(1, len(usados) + 2) if k not in usados)
            self.ids[chave] = n
            self.nomes[n] = nome
        n = self.ids[chave]
        self.origem.setdefault(n, set()).add(origem)
        return n

    def como_dict(self) -> dict:
        return {self.nomes[n]: n for n in sorted(self.nomes)}


# ------------------------------------------------------------------ utilidades
def _progresso(progress, feitos, total, texto=""):
    if progress is not None:
        progress(feitos, total, texto)


def _checar(cancel):
    if cancel is not None and cancel():
        raise Cancelled("Exportação cancelada.")


def _ann(r):
    from ipe.imaging import measure as M
    try:
        return M.Annotation.from_record(r)
    except Exception:  # noqa: BLE001
        return None


def nome_da_roi(a) -> str:
    """O rótulo de uma ROI/lesão: o texto dela, a lesão ligada, ou "ROI"."""
    meta = a.meta or {}
    for x in (a.text, meta.get("lesion_name"), meta.get("rotulo")):
        if x and str(x).strip():
            return str(x).strip().splitlines()[0][:64]
    return "lesão" if a.kind == "seg" else "ROI"


def poligono_da_roi(kind: str, pts: list) -> list[tuple[float, float]]:
    """Os vértices da ROI (em pixels), como o COCO quer: a elipse vira 64 pontos, o retângulo 4."""
    if kind == "rect" and len(pts) >= 2:
        (ax, ay), (bx, by) = pts[:2]
        return [(ax, ay), (bx, ay), (bx, by), (ax, by)]
    if kind == "ellipse" and len(pts) >= 2:
        (ax, ay), (bx, by) = pts[:2]
        cx, cy, rx, ry = (ax + bx) / 2, (ay + by) / 2, abs(bx - ax) / 2, abs(by - ay) / 2
        return [(cx + rx * math.cos(t), cy + ry * math.sin(t))
                for t in np.linspace(0, 2 * math.pi, PONTOS_ELIPSE, endpoint=False)]
    return [(float(x), float(y)) for x, y in pts]


def rle(mascara: np.ndarray) -> dict:
    """RLE não comprimido do COCO (ordem de coluna; começa contando zeros)."""
    v = np.asarray(mascara, bool).ravel(order="F")
    if not v.size:
        return {"size": list(mascara.shape), "counts": []}
    mudancas = np.flatnonzero(v[1:] != v[:-1]) + 1
    limites = np.concatenate([[0], mudancas, [v.size]])
    contagens = np.diff(limites).tolist()
    if v[0]:
        contagens = [0] + contagens
    return {"size": [int(mascara.shape[0]), int(mascara.shape[1])], "counts": [int(c) for c in contagens]}


def caixa(mascara: np.ndarray) -> list[float] | None:
    linhas, colunas = np.flatnonzero(mascara.any(axis=1)), np.flatnonzero(mascara.any(axis=0))
    if not len(linhas):
        return None
    return [float(colunas[0]), float(linhas[0]), float(colunas[-1] - colunas[0] + 1), float(linhas[-1] - linhas[0] + 1)]


def _mm_2d(pts, pos, ori, sp) -> list | None:
    if pos is None or ori is None or not sp:
        return None
    rs, cs = sp
    o = np.asarray(ori, float)
    p0 = np.asarray(pos, float)
    return [[round(float(v), 3) for v in p0 + x * cs * o[:3] + y * rs * o[3:]] for x, y in pts]


def _algoritmo_automatico(ds) -> bool:
    tipos = {str(it.get("SegmentAlgorithmType", "")).upper() for it in (ds.get("SegmentSequence") or [])}
    return bool(tipos) and tipos <= {"AUTOMATIC"}


def _colar(alvo: np.ndarray, m: np.ndarray, r0: int, c0: int, valor: int) -> int:
    """Escreve `valor` onde `m` é verdadeira, com o canto em (r0, c0); devolve quantos pixels entraram."""
    h, w = m.shape
    H, W = alvo.shape
    rr0, cc0, rr1, cc1 = max(r0, 0), max(c0, 0), min(r0 + h, H), min(c0 + w, W)
    if rr1 <= rr0 or cc1 <= cc0:
        return 0
    sub = m[rr0 - r0:rr1 - r0, cc0 - c0:cc1 - c0]
    alvo[rr0:rr1, cc0:cc1][sub] = valor
    return int(sub.sum())


def _reamostrar(m: np.ndarray, forma: tuple[int, int]) -> np.ndarray:
    h, w = m.shape
    H, W = forma
    if (h, w) == (H, W):
        return m
    ri = np.minimum((np.arange(H) * h / H).astype(int), h - 1)
    ci = np.minimum((np.arange(W) * w / W).astype(int), w - 1)
    return m[np.ix_(ri, ci)]


def colocar_mascara(alvo: np.ndarray, mf, ipp, ori, sp, valor: int) -> int:
    """Uma `MaskFrame` (SEG) desenhada no mapa de rótulos de um corte/imagem com geometria (ipp, ori, sp)."""
    m = np.asarray(mf.mask, bool)
    if getattr(mf, "alvo", None):
        return _colar(alvo, _reamostrar(m, tuple(mf.alvo)), 0, 0, valor)
    if mf.position is None or ipp is None or ori is None or not sp or mf.spacing is None:
        if m.shape == alvo.shape:
            return _colar(alvo, m, 0, 0, valor)
        return 0
    d = np.asarray(mf.position, float) - np.asarray(ipp, float)
    o = np.asarray(ori, float)
    c0 = float(np.dot(d, o[:3])) / sp[1]
    r0 = float(np.dot(d, o[3:])) / sp[0]
    fr, fc = float(mf.spacing[0]) / sp[0], float(mf.spacing[1]) / sp[1]
    if abs(fr - 1) > 0.02 or abs(fc - 1) > 0.02:
        m = _reamostrar(m, (max(1, int(round(m.shape[0] * fr))), max(1, int(round(m.shape[1] * fc)))))
    return _colar(alvo, m, int(round(r0)), int(round(c0)), valor)


# ------------------------------------------------------------------ o que há em cada exame
@dataclass
class _Exame:
    study_uid: str
    info: dict
    anotacoes: dict            # series_uid -> [registros]
    segs: dict                 # series_uid (origem) -> [(OverlayObject, automatico)]
    achados: dict = field(default_factory=dict)       # (id(obj), segmento) -> achado de IA ligado
    registros: list = field(default_factory=list)     # revisao_ia.json deste exame


# ------------------------------------------------------------------ 0.100.180: a revisão manda
ESTADOS_VALEM = ("confirmado", "corrigido")


def _tokens(txt: str) -> set:
    import re
    return {x.casefold() for x in re.findall(r"[\wÀ-ÿ]+", str(txt or ""))}


def ligar_achados(obj, achados: list[dict], serie_ref: str) -> dict:
    """{segmento: achado}: cada segmento da SEG ligado ao achado de IA do mesmo exame e da mesma série que tem o
    mesmo número de segmento **ou** cujo rótulo (N1, DA, RZ…) ou local aparece no nome do segmento. Só achados com
    segmento (os de resumo não têm máscara)."""
    nomes: dict[int, str] = {}
    for mf in obj.masks:
        if getattr(mf, "segmento", 0):
            nomes.setdefault(int(mf.segmento), mf.label)
    cand = [a for a in achados if int(a.get("segmento") or 0) > 0
            and (not a.get("series_uid") or not serie_ref or a["series_uid"] == serie_ref)]
    out: dict[int, dict] = {}
    for num, nome in nomes.items():
        tk = _tokens(nome)
        low = nome.casefold()

        def casa(a):
            rot = str(a.get("rotulo") or "").casefold()
            loc = str(a.get("local") or "").casefold()
            return (rot and rot in tk) or (loc and loc in low)
        por_nome = [a for a in cand if casa(a)]
        por_num = [a for a in cand if int(a["segmento"]) == num]
        escolha = next((a for a in por_nome if int(a["segmento"]) == num), None)
        if escolha is None and len(por_nome) == 1:
            escolha = por_nome[0]
        if escolha is None and len(por_num) == 1 and not por_nome:
            escolha = por_num[0]
        if escolha is not None:
            out[num] = escolha
    return out


def destino_da_mascara(auto: bool, achado: dict | None, opcoes: Opcoes) -> str:
    """"rotulo" (verdade), "negativo" (descartada pelo médico) ou "fora"."""
    if not auto:
        return "rotulo"
    if achado is None:
        return "rotulo"                               # SEG de IA sem achados para revisar: como antes
    estado = achado.get("estado") or "sugerido"
    if estado in ESTADOS_VALEM:
        return "rotulo"
    if estado == "descartado":
        return "negativo" if opcoes.negativos else "fora"
    return "rotulo" if opcoes.ia_sugeridas else "fora"


def _registro(ex: "_Exame", caso: str, obj, mf, auto: bool, destino: str, res: "Resultado") -> None:
    """Uma linha do revisao_ia.json por segmento de IA (uma vez por caso)."""
    if not auto:
        return
    chave = (caso, id(obj), int(getattr(mf, "segmento", 0) or 0), mf.label)
    if any(r.get("_chave") == chave for r in ex.registros):
        return
    a = ex.achados.get((id(obj), int(getattr(mf, "segmento", 0) or 0)))
    d = {"_chave": chave, "caso": caso, "mascara": mf.label, "seg": obj.label, "destino": destino,
         "estado": (a.get("estado") if a else "sem revisão") or "sugerido"}
    if a:
        d.update(ferramenta=a.get("ferramenta", ""), achado=a.get("rotulo", ""), tipo=a.get("tipo", ""),
                 local=a.get("local", ""), modelo=a.get("modelo", ""), versao=a.get("versao", ""),
                 revisor=a.get("revisor", ""), revisado_em=str(a.get("revisado_em") or ""),
                 nota=a.get("nota", ""), corrigidos=a.get("corrigidos") or {}, posicao_mm=a.get("posicao"))
    ex.registros.append(d)
    res.revisao[destino] = res.revisao.get(destino, 0) + 1


#: classificações de exame revisadas: módulo -> (nome, chave da sugestão da IA, chave do valor do médico)
CLASSIFICACOES = {"densidade": ("Densidade mamária", "nyu", "categoria"),
                  "calc_vascular": ("Calcificação vascular", "sugestao", "grau"),
                  "posicionamento": ("Posicionamento (PGMI)", "pgmi_auto", "nota_medico")}


def _ler_exame(repo, study_uid: str, opcoes: Opcoes, res: Resultado) -> _Exame:
    import pydicom

    from ipe.imaging import overlays as OV
    from ipe.imaging.measure import e_rascunho
    info = repo.study_info(study_uid) or {}
    por_serie: dict[str, list] = {}
    for r in repo.annotations_for_studies([study_uid]):
        if r.get("kind") in NAO_SAEM or e_rascunho(r):
            continue
        por_serie.setdefault(r.get("series_uid") or "", []).append(r)
    segs: dict[str, list] = {}
    for s in repo.series_for_study(study_uid):
        mod = (s.modality or "").upper()
        if mod not in ("SEG", "RTSTRUCT"):
            continue
        for inst in repo.instances_for_series(s.series_uid):
            caminho = inst.get("path")
            if not caminho or not Path(caminho).exists():
                continue
            try:
                ds = pydicom.dcmread(caminho, force=True)
                auto = _algoritmo_automatico(ds) if mod == "SEG" else False
                if auto and not opcoes.mascaras_ia:
                    continue
                obj = OV.parse_seg(ds, caminho) if mod == "SEG" else OV.parse_rtstruct(ds)
                ref = obj.series_ref or OV.serie_referenciada(ds)
            except Exception as e:  # noqa: BLE001
                res.warnings.append(f"{s.description or mod}: não li ({e})")
                continue
            if ref:
                segs.setdefault(ref, []).append((obj, auto))
    ex = _Exame(study_uid, info, por_serie, segs)
    # 0.100.180: cada segmento ligado ao achado de IA revisado; uma SEG semiautomática com achados é de IA
    try:
        achados = repo.achados(study_uid) or []
    except Exception:  # noqa: BLE001
        achados = []
    if achados:
        for ref, lista in segs.items():
            for k, (obj, auto) in enumerate(lista):
                lig = ligar_achados(obj, achados, ref) if obj.source == "SEG" else {}
                for num, a in lig.items():
                    ex.achados[(id(obj), num)] = a
                if lig and not auto:
                    if not opcoes.mascaras_ia:
                        lista[k] = None
                    else:
                        lista[k] = (obj, True)
            segs[ref] = [x for x in lista if x is not None]
    return ex


# ------------------------------------------------------------------ medidas (coordenadas)
def _medida(a, caso: str, arquivo: str, mod: str, sp, conv_mm, pontos_chave: str, pontos) -> dict:
    from ipe.imaging import measure as M
    try:
        valores = M.labels(a, None, sp, mod)
    except Exception:  # noqa: BLE001
        valores = []
    d = {"caso": caso, "arquivo": arquivo, "tipo": a.kind, "nome": M.KINDS.get(a.kind, a.kind),
         pontos_chave: pontos, "valores": [str(v) for v in valores]}
    if a.text:
        d["texto"] = a.text
    meta = a.meta or {}
    if meta.get("lesion_name"):
        d["lesao"] = meta["lesion_name"]
    mm = conv_mm()
    if mm is not None:
        d["pontos_mm"] = mm
    return d


# ------------------------------------------------------------------ 3D
def _caso_3d(repo, ex: _Exame, s, frames, vol, caso: str, raiz: Path, rot: Rotulos, res: Resultado,
             medidas: list, linhas_csv: list, opcoes: Opcoes, nome_ds: str) -> bool:
    from ipe.imaging import estruturas as ES
    from ipe.imaging import nifti as NI
    from ipe.imaging import overlays as OV
    from ipe.imaging import measure as M
    nz, ny, nx = vol.data.shape
    lab = np.zeros((nz, ny, nx), np.uint16)
    corte = {tuple(x): k for k, x in enumerate(vol.origem_sops)}
    ori = np.concatenate([vol.row_dir, vol.col_dir])
    sp = (vol.dy, vol.dx)
    normal = np.cross(vol.row_dir, vol.col_dir)
    d_cortes = np.array([float(np.dot(vol.voxel_to_patient(0, 0, k), normal)) for k in range(nz)])
    presentes: set[int] = set()
    neg = None                                     # 0.100.180: as máscaras de IA que o médico descartou
    neg_presentes: set[int] = set()
    # SEG e RTSTRUCT da série
    for obj, auto in ex.segs.get(s.series_uid, []):
        origem = "ia" if auto else "manual"
        for mf in obj.masks:
            destino = destino_da_mascara(auto, ex.achados.get((id(obj), int(mf.segmento or 0))), opcoes)
            _registro(ex, caso, obj, mf, auto, destino, res)
            if destino == "fora":
                continue
            k = corte.get(tuple(mf.ref)) if mf.ref else None
            if k is None and mf.position is not None:
                dd = float(np.dot(np.asarray(mf.position, float), normal))
                k_ = int(np.argmin(np.abs(d_cortes - dd)))
                k = k_ if abs(d_cortes[k_] - dd) <= max(vol.dz / 2, 0.05) else None
            if k is None:
                continue
            n = rot.id(mf.label, origem)
            if destino == "negativo":
                neg = np.zeros_like(lab) if neg is None else neg
                if colocar_mascara(neg[k], mf, vol.voxel_to_patient(0, 0, k), ori, sp, n):
                    neg_presentes.add(n)
                continue
            if colocar_mascara(lab[k], mf, vol.voxel_to_patient(0, 0, k), ori, sp, n):
                presentes.add(n)
        if obj.planar:
            grade = ES.Grade.do_volume(vol)
            for mv in OV.volumes_dos_contornos(obj.planar):
                e = ES.de_mask_volume(mv, grade, mv.label)
                if not e.vazia:
                    n = rot.id(mv.label, origem)
                    lab[e.cheia(grade)] = n
                    presentes.add(n)
    grade = None
    for r in ex.anotacoes.get(s.series_uid, []):
        a = _ann(r)
        if a is None or not a.points and a.kind != "seg":
            continue
        k = corte.get((a.frame_key[0], int(a.frame_key[1])))
        if a.kind == "seg" and (a.meta or {}).get("mascara3d"):
            try:
                grade = grade or ES.Grade.do_volume(vol)
                mv = OV.MaskVolume.da_meta(a.meta["mascara3d"], (255, 80, 80))
                e = ES.de_mask_volume(mv, grade)
                if not e.vazia:
                    n = rot.id(nome_da_roi(a))
                    lab[e.cheia(grade)] = n
                    presentes.add(n)
            except Exception as err:  # noqa: BLE001
                res.warnings.append(f"{caso}: lesão 3D não convertida ({err})")
            continue
        if k is None:
            continue
        if a.kind in ROI_KINDS:
            r_ = M.roi_mask(a.kind, a.points, (ny, nx))
            if r_ is not None:
                n = rot.id(nome_da_roi(a))
                (sl, m) = r_
                lab[k][sl][m] = n
                presentes.add(n)
                continue
        pontos = [[round(float(x), 2), round(float(y), 2), int(k)] for x, y in a.points]
        medidas.append(_medida(a, caso, "", s.modality, sp,
                               lambda a=a, k=k: [[round(float(v), 3) for v in vol.voxel_to_patient(x, y, k)]
                                                 for x, y in a.points],
                               "pontos_voxel", pontos))
    medidas_do_caso = [m for m in medidas if m["caso"] == caso]
    if not presentes and not medidas_do_caso and not neg_presentes:
        ex.registros[:] = [r for r in ex.registros if r["caso"] != caso]
        return False
    if presentes:
        img = raiz / "nnUNet_raw" / nome_ds / "imagesTr" / f"{caso}_0000.nii.gz"
        NI.gravar_volume(img, vol, descricao=f"Ipe {s.modality}")
        dados = lab if max(presentes) > 255 else lab.astype(np.uint8)
        NI.gravar_volume(raiz / "nnUNet_raw" / nome_ds / "labelsTr" / f"{caso}.nii.gz", vol, dados, "Ipe rotulos")
        res.casos_3d += 1
        arquivo = str(img.relative_to(raiz)).replace("\\", "/")
    else:
        img = raiz / "volumes_sem_mascara" / f"{caso}_0000.nii.gz"
        NI.gravar_volume(img, vol, descricao=f"Ipe {s.modality}")
        res.casos_sem_mascara += 1
        arquivo = str(img.relative_to(raiz)).replace("\\", "/")
    if neg_presentes:
        dados = neg if max(neg_presentes) > 255 else neg.astype(np.uint8)
        NI.gravar_volume(raiz / "negativos" / f"{caso}.nii.gz", vol, dados, "Ipe IA descartada")
    for m in medidas_do_caso:
        m["arquivo"] = arquivo
    linhas_csv.append(_linha_csv(ex, s, caso, "3D", arquivo, nz, [rot.nomes[n] for n in sorted(presentes)],
                                 len(medidas_do_caso), opcoes))
    return True


# ------------------------------------------------------------------ 2D
def _png(caminho: Path, arr: np.ndarray) -> None:
    from PIL import Image
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if arr.dtype == np.uint16:
        a = np.ascontiguousarray(arr.astype("<u2"))
        Image.frombytes("I;16", (a.shape[1], a.shape[0]), a.tobytes()).save(caminho)
    else:
        Image.fromarray(arr).save(caminho)


def _pixels_2d(img, formato: str) -> tuple[np.ndarray, dict]:
    """(array para o PNG, informações da conversão)."""
    from ipe.imaging.windowing import auto_window, to_display
    if img.is_color:
        return np.ascontiguousarray(img.pixels.astype(np.uint8)), {"cor": True}
    if formato == "png16":
        p = np.asarray(img.pixels, np.float64)
        desloc = 0.0
        lo = float(np.nanmin(p)) if p.size else 0.0
        if lo < 0:
            desloc = float(-math.floor(lo))
        q = np.clip(np.rint(p + desloc), 0, 65535).astype(np.uint16)
        return q, {"bits": 16, "deslocamento": desloc,
                   "monocromo1": img.header.get("_monochrome1") == "1"}
    w, l = img.window or auto_window(img.pixels)
    return np.ascontiguousarray(to_display(img, w, l)), {"bits": 8, "janela": [float(w), float(l)]}


def _serie_2d(repo, ex: _Exame, s, frames, caso_base: str, raiz: Path, rot: Rotulos, coco: dict,
              res: Resultado, medidas: list, linhas_csv: list, opcoes: Opcoes, cancel) -> int:
    from ipe.exporter import tarjas as TJ
    from ipe.imaging import measure as M
    from ipe.imaging.series import read_frame
    por_quadro: dict[tuple, list] = {}
    for r in ex.anotacoes.get(s.series_uid, []):
        a = _ann(r)
        if a is not None and a.points:
            por_quadro.setdefault((a.frame_key[0], int(a.frame_key[1])), []).append(a)
    mascaras: dict[tuple, list] = {}
    for obj, auto in ex.segs.get(s.series_uid, []):
        for mf in obj.masks:
            destino = destino_da_mascara(auto, ex.achados.get((id(obj), int(mf.segmento or 0))), opcoes)
            _registro(ex, caso_base, obj, mf, auto, destino, res)
            if mf.ref and destino != "fora":
                mascaras.setdefault((str(mf.ref[0]), int(mf.ref[1] or 0)), []).append(
                    (mf, "ia" if auto else "manual", destino))
    tarjas = TJ.de_registros(repo.annotations_for_series([s.series_uid]))
    feitas = 0
    for n_img, f in enumerate(frames, 1):
        _checar(cancel)
        chave = (f.sop_uid, int(f.frame_index or 0))
        anns, mfs = por_quadro.get(chave, []), mascaras.get(chave, [])
        if opcoes.so_marcadas and not anns and not mfs:
            continue
        try:
            img = read_frame(f)
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"{Path(f.path).name}: {e}")
            continue
        arr, conv = _pixels_2d(img, opcoes.formato_2d)
        h, w = arr.shape[:2]
        n_quadros = int(getattr(f, "n_frames", 0) or 1)
        for x0, y0, x1, y1 in TJ.retangulos(tarjas, f.sop_uid, h, w, max(n_quadros, chave[1] + 1)).get(chave[1], []):
            arr[y0:y1, x0:x1] = 0
        nome = f"{caso_base}_{n_img:04d}"
        rel_img = f"coco/images/{nome}.png"
        mapa = np.zeros((h, w), np.uint16)
        sp = img.pixel_spacing
        anots = []
        descartadas = []
        for mf, origem, destino in mfs:
            n = rot.id(mf.label, origem)
            unica = np.zeros((h, w), np.uint16)
            if colocar_mascara(unica, mf, f.position, f.orientation, sp, 1):
                m = unica > 0
                bb = caixa(m)
                an = {"category_id": n, "segmentation": rle(m), "area": int(m.sum()), "bbox": bb,
                      "iscrowd": 0, "ipe_origem": origem}
                if destino == "negativo":           # 0.100.180: descartada pelo médico: fora do mapa e das anotações
                    an["ipe_estado"] = "descartado"
                    descartadas.append(an)
                    continue
                mapa[m] = n
                anots.append(an)
        for a in anns:
            if a.kind in ROI_KINDS:
                r_ = M.roi_mask(a.kind, a.points, (h, w))
                if r_ is None:
                    continue
                n = rot.id(nome_da_roi(a))
                sl, m = r_
                mapa[sl][m] = n
                poli = poligono_da_roi(a.kind, a.points)
                xs, ys = [p[0] for p in poli], [p[1] for p in poli]
                anots.append({"category_id": n,
                              "segmentation": [[round(float(v), 2) for p in poli for v in p]],
                              "area": int(m.sum()),
                              "bbox": [round(min(xs), 2), round(min(ys), 2), round(max(xs) - min(xs), 2),
                                       round(max(ys) - min(ys), 2)],
                              "iscrowd": 0, "ipe_tipo": a.kind})
                continue
            medidas.append(_medida(a, nome, rel_img, s.modality, sp,
                                   lambda a=a: _mm_2d(a.points, f.position, f.orientation, sp),
                                   "pontos_px", [[round(float(x), 2), round(float(y), 2)] for x, y in a.points]))
        _png(raiz / rel_img, arr)
        img_id = len(coco["images"]) + 1
        coco["images"].append({"id": img_id, "file_name": f"{nome}.png", "width": int(w), "height": int(h),
                               "ipe": {"caso": caso_base, "modalidade": s.modality, "imagem": n_img,
                                       "espacamento_mm": list(sp) if sp else None, **conv}})
        for an in anots:
            an["id"] = len(coco["annotations"]) + 1
            an["image_id"] = img_id
            coco["annotations"].append(an)
        for an in descartadas:
            lista_d = coco.setdefault("_descartadas", [])
            an["id"] = len(lista_d) + 1
            an["image_id"] = img_id
            lista_d.append(an)
        if mapa.any():
            _png(raiz / "coco" / "masks" / f"{nome}.png", mapa if mapa.max() > 255 else mapa.astype(np.uint8))
        res.imagens_2d += 1
        res.anotacoes_coco += len(anots)
        feitas += 1
    if not feitas:
        ex.registros[:] = [r for r in ex.registros if r["caso"] != caso_base]
    if feitas:
        nomes = sorted({rot.nomes[a["category_id"]] for a in coco["annotations"]
                        if coco["images"][a["image_id"] - 1]["ipe"]["caso"] == caso_base})
        linhas_csv.append(_linha_csv(ex, s, caso_base, "2D", "coco/images/", feitas, nomes,
                                     sum(1 for m in medidas if m["caso"].startswith(caso_base + "_")), opcoes))
    return feitas


# ------------------------------------------------------------------ tabela de casos
COLUNAS_CSV = ["caso", "tipo", "modalidade", "descricao_serie", "imagens", "rotulos", "medidas", "arquivo"]
COLUNAS_ID = ["paciente", "id_paciente", "data_exame", "study_uid", "series_uid"]


def _linha_csv(ex: _Exame, s, caso, tipo, arquivo, n, rotulos, n_medidas, opcoes: Opcoes) -> list:
    linha = [caso, tipo, s.modality or "", s.description or "", n, " | ".join(rotulos), n_medidas, arquivo]
    if opcoes.identificar:
        linha += [ex.info.get("patient_name", ""), ex.info.get("patient_id", ""), ex.info.get("study_date", ""),
                  ex.study_uid, s.series_uid]
    return linha


def _leia_me(res: Resultado, nome_ds: str) -> str:
    return f"""# Dataset exported by Ipê / Dataset exportado pelo Ipê

Exported on {datetime.now().strftime("%Y-%m-%d %H:%M")}.

## English
- `nnUNet_raw/{nome_ds}/` — nnU-Net v2 layout: `imagesTr/<case>_0000.nii.gz` (real values, e.g. HU for CT) and
  `labelsTr/<case>.nii.gz` (label map on the same grid). Label numbers are in `dataset.json`.
  Point `nnUNet_raw` at this folder and run `nnUNetv2_plan_and_preprocess -d {nome_ds[7:10]}`.
- `volumes_sem_mascara/` — 3D series that only have measurements (no mask); referenced by `medidas.json`.
- `coco/annotations.json` — COCO for 2D images (`coco/images/`): polygons for ROIs, uncompressed RLE for masks.
  `coco/masks/` has one label-map PNG per image (0 = background, numbers = category ids).
- `medidas.json` — everything that is not a mask (rulers, angles, arrows, text, orthopedic points): points in
  pixels/voxels (x = column, y = row, k = slice index) and in mm (DICOM patient coordinates, LPS), with the values
  Ipê displays.
- `casos.csv` — one row per exported series.
- AI masks follow the radiologist's review: confirmed/corrected findings are labels; rejected ones are **not**
  labels and go to `negativos/<case>.nii.gz` (3D) and `coco/annotations_descartadas.json` (2D) as negatives;
  unreviewed suggestions are left out unless asked. `revisao_ia.json` lists every AI mask with its review state,
  reviewer, date, model/version and where it went; `classificacoes.csv` has reviewed exam-level classifications
  (breast density, vascular calcification): the AI suggestion and the radiologist's final value.
- No patient names in file names, NIfTI or PNG; burned-in text masks ("tarjas") were applied to the PNGs.
  Check images with burned-in text before sharing.

## Português
- `nnUNet_raw/{nome_ds}/` — formato do nnU-Net v2: `imagesTr/<caso>_0000.nii.gz` (valores reais, HU na TC) e
  `labelsTr/<caso>.nii.gz` (mapa de rótulos na mesma grade). Os números dos rótulos estão no `dataset.json`.
- `volumes_sem_mascara/` — séries 3D que só têm medidas (sem máscara); o `medidas.json` aponta para elas.
- `coco/annotations.json` — COCO das imagens 2D (`coco/images/`): polígono nas ROIs, RLE nas máscaras.
  `coco/masks/` tem um PNG de rótulos por imagem (0 = fundo; números = ids das categorias).
- `medidas.json` — o que não é máscara (régua, ângulo, seta, texto, pontos da ortopedia): pontos em pixel/voxel
  (x = coluna, y = linha, k = corte) e em mm (coordenadas do paciente do DICOM, LPS), com os valores que o Ipê mostra.
- `casos.csv` — uma linha por série exportada.
- As máscaras de IA seguem a revisão do médico: achado confirmado ou corrigido é rótulo; descartado **não** é rótulo
  e vai para `negativos/<caso>.nii.gz` (3D) e `coco/annotations_descartadas.json` (2D), como exemplo negativo;
  sugestão ainda não revisada fica fora, a não ser que se peça. `revisao_ia.json` lista cada máscara de IA com o
  estado, quem revisou, quando, modelo e versão, e para onde foi; `classificacoes.csv` traz as classificações de
  exame revisadas (densidade mamária, calcificação vascular): o que a IA sugeriu e o que o médico deixou.
- Sem nome do paciente nos arquivos, no NIfTI ou no PNG; as tarjas do exame foram aplicadas aos PNG.
  Confira imagens com texto gravado antes de compartilhar.

Resumo / summary: {res.casos_3d} volume(s) com máscara, {res.casos_sem_mascara} sem máscara,
{res.imagens_2d} imagem(ns) 2D, {res.anotacoes_coco} anotação(ões) COCO, {res.medidas} medida(s).
Máscaras de IA / AI masks: {res.revisao.get("rotulo", 0)} como rótulo, {res.revisao.get("negativo", 0)} como negativo,
{res.revisao.get("fora", 0)} fora (não revisadas).
"""


def _classificacoes(repo, study_uid: str, casos: list[str]) -> list[list]:
    """As classificações do exame revisadas pelo médico (aceito = igual à IA; editado = outra)."""
    out = []
    for mod, (nome, k_ia, k_fim) in CLASSIFICACOES.items():
        try:
            r = repo.revisao_ia(study_uid, mod)
        except Exception:  # noqa: BLE001
            r = None
        if not r or (r.get("estado") or "auto") == "auto":
            continue
        try:
            d = json.loads(r.get("dados") or "{}")
        except ValueError:
            continue
        if not d.get(k_fim):
            continue
        q = r.get("quando")
        out.append([" ".join(casos), nome, d.get(k_ia) or "", d.get(k_fim) or "", r.get("estado") or "",
                    r.get("usuario") or "", q.strftime("%Y-%m-%d %H:%M") if hasattr(q, "strftime") else str(q or "")])
    return out


# ------------------------------------------------------------------ principal
def exportar(repo, items: list[ExportItem], dest, opcoes: Opcoes | None = None, progress=None,
             cancel=None) -> Resultado:
    from ipe.imaging.series import FrameCache, build_frames
    from ipe.imaging.volume import VolumeError, build_volume
    opcoes = opcoes or Opcoes()
    raiz = Path(dest)
    raiz.mkdir(parents=True, exist_ok=True)
    res = Resultado(raiz)
    nome_ds = f"Dataset{max(1, min(999, int(opcoes.numero))):03d}_" + (
        "".join(ch for ch in (opcoes.nome or "Ipe") if ch.isalnum()) or "Ipe")
    rot3d, rot2d = Rotulos(opcoes.classes), Rotulos(opcoes.classes)
    coco = {"info": {"description": "Ipê", "version": "1.0", "year": datetime.now().year, "contributor": "Ipê",
                     "date_created": datetime.now().isoformat(timespec="seconds")},
            "licenses": [], "images": [], "annotations": [], "categories": []}
    medidas: list[dict] = []
    linhas_csv: list[list] = []
    registros: list[dict] = []                     # 0.100.180: revisao_ia.json
    classif: list[list] = []                       # 0.100.180: classificacoes.csv
    estudos: dict[str, set | None] = {}
    for it in items:
        if it.series_uids:
            atual = estudos.get(it.study_uid, set())
            estudos[it.study_uid] = None if atual is None else atual | set(it.series_uids)
        else:
            estudos[it.study_uid] = None
    total = len(estudos)
    n_caso = 0
    modalidades_3d: list[str] = []
    cache = FrameCache(max_mb=512)
    for i_ex, (study_uid, querer) in enumerate(estudos.items(), 1):
        _checar(cancel)
        _progresso(progress, i_ex - 1, total, f"Exame {i_ex} de {total}")
        try:
            ex = _ler_exame(repo, study_uid, opcoes, res)
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"exame {i_ex}: {e}")
            continue
        primeiro_caso = n_caso + 1
        for s in repo.series_for_study(study_uid):
            _checar(cancel)
            mod = (s.modality or "").upper()
            if mod in NAO_IMAGEM or (querer is not None and s.series_uid not in querer):
                continue
            tem_marca = bool(ex.anotacoes.get(s.series_uid)) or bool(ex.segs.get(s.series_uid))
            if opcoes.so_marcadas and not tem_marca:
                continue
            try:
                frames = build_frames(repo.instances_for_series(s.series_uid), s.series_uid)
            except Exception as e:  # noqa: BLE001
                res.errors.append(f"{s.description or mod}: {e}")
                continue
            if not frames:
                continue
            n_caso += 1
            caso = f"caso_{n_caso:04d}"
            vol = None
            if mod not in MODALIDADES_2D and len(frames) >= MIN_CORTES_3D:
                try:
                    vol = build_volume(frames, cache)
                except VolumeError as e:
                    res.warnings.append(f"{caso} ({s.description or mod}): não forma volume ({e}); sai como 2D")
            try:
                if vol is not None:
                    if _caso_3d(repo, ex, s, frames, vol, caso, raiz, rot3d, res, medidas, linhas_csv, opcoes,
                                nome_ds):
                        modalidades_3d.append(mod)
                    else:
                        n_caso -= 1
                else:
                    if not _serie_2d(repo, ex, s, frames, caso, raiz, rot2d, coco, res, medidas, linhas_csv,
                                     opcoes, cancel):
                        n_caso -= 1
            except Cancelled:
                raise
            except Exception as e:  # noqa: BLE001
                log.exception("dataset: série %s", s.series_uid)
                res.errors.append(f"{caso} ({s.description or mod}): {e}")
            finally:
                if hasattr(cache, "clear"):
                    cache.clear()
        registros.extend({k: v for k, v in r.items() if k != "_chave"} for r in ex.registros)
        casos_do_exame = [f"caso_{k:04d}" for k in range(primeiro_caso, n_caso + 1)]
        if casos_do_exame:
            classif.extend(_classificacoes(repo, study_uid, casos_do_exame))
    # arquivos do dataset
    res.medidas = len(medidas)
    res.rotulos_3d, res.rotulos_2d = rot3d.como_dict(), rot2d.como_dict()
    if res.casos_3d:
        canal = modalidades_3d[0] if modalidades_3d else "CT"
        if len(set(modalidades_3d)) > 1:
            res.warnings.append("o nnU-Net espera uma modalidade só por dataset; vieram "
                                + ", ".join(sorted(set(modalidades_3d))))
        ds_json = {"channel_names": {"0": "CT" if canal == "CT" else canal},
                   "labels": {"background": 0, **res.rotulos_3d},
                   "numTraining": res.casos_3d, "file_ending": ".nii.gz", "name": nome_ds,
                   "description": "Exportado pelo Ipê", "reference": "Ipê",
                   "ipe_origem_dos_rotulos": {rot3d.nomes[n]: sorted(rot3d.origem.get(n, ())) for n in rot3d.nomes}}
        p = raiz / "nnUNet_raw" / nome_ds / "dataset.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(ds_json, ensure_ascii=False, indent=2), encoding="utf-8")
    if coco["images"]:
        coco["categories"] = [{"id": n, "name": rot2d.nomes[n], "supercategory": "ipe",
                               "ipe_origem": sorted(rot2d.origem.get(n, ()))} for n in sorted(rot2d.nomes)]
        descartadas = coco.pop("_descartadas", [])
        p = raiz / "coco" / "annotations.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(coco, ensure_ascii=False), encoding="utf-8")
        if descartadas:                            # 0.100.180: o mesmo COCO, só com o que o médico descartou
            (raiz / "coco" / "annotations_descartadas.json").write_text(json.dumps(
                {**coco, "annotations": descartadas}, ensure_ascii=False), encoding="utf-8")
    (raiz / "medidas.json").write_text(json.dumps({"versao": 1, "sistema_mm": "LPS (DICOM)", "medidas": medidas},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    with open(raiz / "casos.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(COLUNAS_CSV + (COLUNAS_ID if opcoes.identificar else []))
        w.writerows(linhas_csv)
    if registros:
        (raiz / "revisao_ia.json").write_text(json.dumps({"versao": 1, "mascaras": registros}, ensure_ascii=False,
                                                         indent=1, default=str), encoding="utf-8")
    if classif:
        with open(raiz / "classificacoes.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["casos", "classificacao", "sugestao_ia", "valor_final", "estado", "revisor", "quando"])
            w.writerows(classif)
    (raiz / "LEIA-ME.md").write_text(_leia_me(res, nome_ds), encoding="utf-8")
    _progresso(progress, total, total, "Pronto")
    if not res.images:
        res.warnings.insert(0, "Nenhuma série com marcação (segmentação, ROI ou medida) foi encontrada."
                            if opcoes.so_marcadas else "Nenhuma imagem exportada.")
    return res
