"""“O que mudou?” — mapa de mudança contra o exame anterior do paciente (0.100.194; Pixel Pandemonium, ECR 2027).

Plano em `claude/plano-pixel-pandemonium.md`. O que esta parte faz, sem Qt:

1. **O par**: o exame anterior do mesmo paciente e, nele, a série mais parecida com a do quadro (descrição,
   plano, espessura, 2D × 3D). O que não bate entre as duas (espessura, plano, campo, aparelho) vira aviso — um
   mapa de mudança entre aquisições diferentes mostra a diferença de aquisição, não doença.
2. **O alinhamento**: o registro rígido do Ipê (6 graus de liberdade, `registro_rigido`). Na coluna e no joelho,
   que dobram entre um exame e outro, o modo **por partes** refaz o registro em blocos de ~80 mm ao longo do eixo
   mais comprido e emenda os blocos com peso em rampa (cada pedaço com o seu alinhamento).
3. **A intensidade**: RM não tem unidade; o anterior é levado à escala do atual pelo ganho (mediana da
   razão voxel a voxel) e pelo deslocamento que sobra — robusto: a mudança de verdade é minoria.
4. **O mapa**: diferença atual − anterior suavizada, dividida pelo desvio esperado em cada voxel — o ruído medido
   no próprio par (1.4826 × MAD) somado ao erro de ~meio voxel nas bordas (|gradiente| × 0.6, o maior dos dois exames): um *z* por voxel. Acima do limiar (padrão 3) é “aumentou”, abaixo de −3 “diminuiu”; regiões
   menores que o volume mínimo saem. “Nova” é a região que aumentou e quase não tinha sinal antes.
5. **O resumo**: cada região com volume, *z*, sinal antes e depois, posição e o lado/altura em palavras.

Funciona igual nos exames “2D” (cortes grossos): tudo é feito na grade do exame atual, corte a corte dele.

Saídas (`gravar`): o anterior registrado como série nova **no exame atual** (mesma geometria e Frame of
Reference, rola junto), uma SEG com “Aumentou / Diminuiu / Nova” e os achados revisáveis (ferramenta
``mudanca``) — que entram no painel de Achados, na exportação e na linha do tempo do paciente.
"""
from __future__ import annotations

import logging
import re
import shutil
import tempfile
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

FERRAMENTA = "mudanca"
TITULO = "O que mudou?"
DESC_SEG = "O que mudou · Ipê"
SERIE_SEG = 986
MARCA_ANTERIOR = "anterior registrado"
LIMIAR_Z = 3.0
MIN_ML = 0.05
BLOCO_MM = 80.0
MAX_REGIOES = 30
BORDA_VOXEL = 0.6               # desalinho admitido nas bordas, em voxels (o desvio esperado soma |gradiente| × isto)
CORES = {"aumentou": (230, 60, 60), "diminuiu": (60, 120, 240), "nova": (255, 150, 0)}
NOMES = {"aumentou": "Aumentou", "diminuiu": "Diminuiu", "nova": "Nova"}
MODOS = {"rigido": "Rígido (o exame inteiro)", "partes": "Por partes (coluna, joelho)"}
_PARTES = re.compile(r"COLUN|SPINE|LOMB|CERVIC|TORAC|DORSA|SACR|JOELH|KNEE|OMBR|SHOULD|QUADR|HIP\b|TORNOZ|ANKLE")


# ------------------------------------------------------------------ o par
def _palavras(texto: str) -> set[str]:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().upper()
    return {w for w in re.split(r"[^A-Z0-9]+", t) if len(w) >= 2 and not w.isdigit() and w not in {"MM", "SE", "DE"}}


def _data(d: str) -> str:
    d = str(d or "")
    return f"{d[6:8]}/{d[4:6]}/{d[:4]}" if len(d) == 8 else d


def _plano(iop) -> str:
    try:
        r, c = np.asarray(iop[:3], float), np.asarray(iop[3:6], float)
        n = np.abs(np.cross(r, c))
        return ("sagital", "coronal", "axial")[int(np.argmax(n))]
    except Exception:  # noqa: BLE001
        return ""


def parametros(repo, serie_uid: str) -> dict:
    """O que importa para parear: descrição, modalidade, plano, espessura, 2D/3D, campo, aparelho, nº de imagens."""
    import pydicom
    meta = repo.series_meta(serie_uid) or {}
    inst = repo.instances_for_series(serie_uid) or []
    p = {"serie": serie_uid, "descricao": meta.get("description") or "", "modalidade": meta.get("modality") or "",
         "n": len(inst), "study_uid": meta.get("study_uid") or ""}
    if inst:
        try:
            ds = pydicom.dcmread(inst[0]["path"], stop_before_pixels=True, force=True)
            p["espessura"] = float(ds.get("SliceThickness") or 0) or None
            p["plano"] = _plano(ds.get("ImageOrientationPatient"))
            p["tipo"] = str(ds.get("MRAcquisitionType") or "").upper()
            p["campo"] = float(ds.get("MagneticFieldStrength") or 0) or None
            p["aparelho"] = " ".join(str(ds.get(k) or "") for k in ("Manufacturer", "ManufacturerModelName")).strip()
            p["derivada"] = "DERIVED" in [str(x).upper() for x in (ds.get("ImageType") or [])]
        except Exception:  # noqa: BLE001
            log.debug("cabeçalho da série %s", serie_uid, exc_info=True)
    return p


def semelhanca(a: dict, b: dict) -> tuple[float, list[str]]:
    """Pontos (quanto maior, mais parecidas) e os avisos do que não bate."""
    if (a.get("modalidade") or "").upper() != (b.get("modalidade") or "").upper():
        return -1.0, ["modalidades diferentes"]
    if b.get("derivada") or b.get("n", 0) < 3:
        return -1.0, []
    wa, wb = _palavras(a.get("descricao", "")), _palavras(b.get("descricao", ""))
    pts = 4.0 * (len(wa & wb) / max(len(wa | wb), 1))
    avisos = []
    if a.get("plano") and b.get("plano"):
        if a["plano"] == b["plano"]:
            pts += 2
        else:
            avisos.append("plano diferente ({} × {})".format(a["plano"], b["plano"]))
    ea, eb = a.get("espessura"), b.get("espessura")
    if ea and eb:
        if abs(ea - eb) <= 0.3 * max(ea, eb):
            pts += 1
        else:
            avisos.append("espessura diferente ({:.1f} × {:.1f} mm)".format(ea, eb))
    ta, tb = a.get("tipo"), b.get("tipo")
    if ta and tb:
        if ta == tb:
            pts += 1
        else:
            avisos.append("{} × {}".format(ta, tb))
    ca, cb = a.get("campo"), b.get("campo")
    if ca and cb and abs(ca - cb) > 0.2:
        avisos.append("campo diferente ({:g} T × {:g} T)".format(ca, cb))
    if a.get("aparelho") and b.get("aparelho") and a["aparelho"] != b["aparelho"]:
        avisos.append("aparelho diferente")
    return pts, avisos


@dataclass
class Par:
    serie_a: str
    serie_b: str
    study_b: str
    data_b: str
    desc_b: str
    pontos: float
    avisos: list = field(default_factory=list)


def anteriores(repo, study_uid: str) -> list:
    """Os outros exames do paciente com a mesma modalidade, do mais recente ao mais antigo, antes deste."""
    info = repo.study_info(study_uid) or {}
    data = str(info.get("study_date") or "")
    mods = set(str(info.get("modalities") or "").replace("\\", "/").split("/")) - {""}
    out = []
    for r in repo.other_studies_same_patient(study_uid):
        if data and r.study_date and str(r.study_date) > data:
            continue
        if mods and not (set(str(r.modalities or "").replace("\\", "/").split("/")) & mods):
            continue
        out.append(r)
    return sorted(out, key=lambda r: str(r.study_date or ""), reverse=True)


def series_parecidas(repo, serie_a: str, study_b: str) -> list[tuple[float, str, list[str]]]:
    """As séries do exame B que servem para comparar com a série A, da mais parecida à menos."""
    pa = parametros(repo, serie_a)
    out = []
    for se in repo.series_for_study(study_b):
        if MARCA_ANTERIOR in (se.description or "") or DESC_SEG in (se.description or ""):
            continue
        pb = parametros(repo, se.series_uid)
        pts, avisos = semelhanca(pa, pb)
        if pts >= 0:
            out.append((pts, se.series_uid, avisos))
    return sorted(out, key=lambda x: -x[0])


def escolher_par(repo, study_uid: str, serie_a: str, study_b: str | None = None) -> Par | None:
    """O par sugerido: o anterior mais recente que tenha uma série parecida (ou o exame B pedido)."""
    candidatos = [study_b] if study_b else [r.study_uid for r in anteriores(repo, study_uid)]
    for sb in candidatos:
        lista = series_parecidas(repo, serie_a, sb)
        if lista and lista[0][0] >= 1.0:
            pts, serie_b, avisos = lista[0]
            info = repo.study_info(sb) or {}
            meta = repo.series_meta(serie_b) or {}
            return Par(serie_a, serie_b, sb, str(info.get("study_date") or ""), meta.get("description") or "",
                       pts, avisos)
    return None


def modo_sugerido(descricao: str, regiao: str = "") -> str:
    t = unicodedata.normalize("NFKD", f"{descricao} {regiao}").encode("ascii", "ignore").decode().upper()
    return "partes" if _PARTES.search(t) else "rigido"


# ------------------------------------------------------------------ o cálculo
@dataclass
class Resultado:
    M: np.ndarray
    qualidade: str
    metrica: str
    valor: float
    modo: str
    partes: int
    anterior: np.ndarray          # o anterior na grade do atual (intensidade original; NaN fora)
    z: np.ndarray
    aumentou: np.ndarray
    diminuiu: np.ndarray
    nova: np.ndarray
    regioes: list = field(default_factory=list)
    fracao: float = 0.0           # parte da região com sinal que mudou
    cobertura: float = 1.0
    ruido: float = 0.0
    avisos: list = field(default_factory=list)
    segundos: float = 0.0
    voxel_ml: float = 0.0


def _na_grade(B, A, M, pesos=None) -> np.ndarray:
    """B (o anterior) amostrado em cada voxel de A pela transformação M (p_A → p_B); NaN fora de B."""
    from ipe.imaging import registro_rigido as RR
    nz, ny, nx = A.shape
    J, I = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij")
    out = np.full((nz, ny, nx), np.nan, np.float32)
    for k in range(nz):
        ijk = np.stack([I.ravel(), J.ravel(), np.full(I.size, k)], axis=1).astype(float)
        pts = A.origin + ijk @ A.matrix().T
        out[k] = RR.amostrar(B, RR.aplicar(M, pts), fora=np.nan).reshape(ny, nx)
    return out


def _eixo_longo(A) -> int:
    """Eixo da grade de A (0 = k, 1 = j, 2 = i) com a maior extensão física."""
    nz, ny, nx = A.shape
    ext = [nz * A.dz, ny * A.dy, nx * A.dx]
    return int(np.argmax(ext))


def _sub(A, eixo: int, a: int, b: int):
    """O pedaço [a, b) de A ao longo do eixo da grade, como Volume (origem ajustada)."""
    from ipe.imaging.volume import Volume
    sl = [slice(None)] * 3
    sl[eixo] = slice(a, b)
    ijk = [0, 0, 0]
    ijk[(2, 1, 0)[eixo]] = a                     # eixo 0 (k) → índice 2 de (i, j, k)
    origem = A.voxel_to_patient(*ijk)
    return Volume(np.ascontiguousarray(A.data[tuple(sl)]), origem, A.row_dir, A.col_dir, A.slice_vec,
                  A.dx, A.dy, None, A.source_path)


def _inicio_para(M: np.ndarray, centro_novo: np.ndarray) -> tuple:
    """Os parâmetros (rx, ry, rz, tx, ty, tz) que dão a mesma M com outro centro de rotação."""
    from ipe.imaging import registro_rigido as RR
    rx, ry, rz = RR.angulos(M)
    R = M[:3, :3]
    t = M[:3, 3] - (centro_novo - R @ centro_novo)
    return (rx, ry, rz, *map(float, t))


def _suavizar(x: np.ndarray, dz_fino: bool) -> np.ndarray:
    """Média 3 × 3 no plano (e entre cortes quando os cortes são finos), sem SciPy; NaN conta como 0."""
    v = np.nan_to_num(x).astype(np.float32)
    w = np.isfinite(x).astype(np.float32)
    eixos = (1, 2, 0) if dz_fino else (1, 2)
    for ax in eixos:
        if v.shape[ax] < 3:
            continue
        v = (np.roll(v, 1, ax) + v + np.roll(v, -1, ax))
        w = (np.roll(w, 1, ax) + w + np.roll(w, -1, ax))
    with np.errstate(invalid="ignore", divide="ignore"):
        out = v / w
    out[~np.isfinite(x)] = np.nan
    return out


def _casar(b: np.ndarray, a: np.ndarray, sinal: np.ndarray) -> np.ndarray:
    """Leva b à escala de a. Na RM a diferença entre dois exames da mesma sequência é sobretudo de ganho (multiplicativa):
    ganho = mediana de a ÷ b voxel a voxel na região com sinal (depois do alinhamento os voxels se correspondem, e a
    mudança de verdade é minoria — a mediana não a vê); depois, o deslocamento que sobra (mediana de a − ganho·b).
    Mediana e não reta ajustada: com poucos tecidos (poucos “degraus” de sinal) a reta escorrega e inventa mudança."""
    x, y = b[sinal].astype(np.float64), a[sinal].astype(np.float64)
    ok = (x > 1e-6) & (y > 1e-6)
    if ok.sum() < 50:
        return (b - np.median(x) + np.median(y)).astype(np.float32)
    g = float(np.median(y[ok] / x[ok]))
    d = float(np.median(y - g * x))
    return (g * b + d).astype(np.float32)


def _lugar(p: np.ndarray, centro: np.ndarray, ext: np.ndarray) -> str:
    """Lado, frente/trás e altura em palavras (coordenadas do paciente LPS: +x esquerda, +y posterior, +z cima)."""
    d = (p - centro) / np.maximum(ext, 1.0)
    partes = []
    if abs(d[0]) > 0.08:
        partes.append("à esquerda" if d[0] > 0 else "à direita")
    if abs(d[1]) > 0.12:
        partes.append("posterior" if d[1] > 0 else "anterior")
    if abs(d[2]) > 0.12:
        partes.append("superior" if d[2] > 0 else "inferior")
    return ", ".join(partes) or "central"


def calcular(A, B, modo: str = "rigido", limiar: float = LIMIAR_Z, min_ml: float = MIN_ML, metrica: str = "ncc",
             progresso=None, registrar=None, tempo_max: float = 90.0) -> Resultado:
    """O mapa de mudança de B (anterior) para A (atual), na grade de A. `progresso(feito, total, texto)` → False para."""
    from ipe.imaging import registro_rigido as RR
    from ipe.imaging.estruturas import rotular
    registrar = registrar or RR.registrar
    t0 = time.monotonic()

    def passo(feito, total, texto):
        if progresso is not None and progresso(feito, total, texto) is False:
            raise InterruptedError("Interrompido.")
    passo(0, 6, "alinhando os dois exames")
    r = registrar(A, B, metrica, tempo_max=tempo_max)
    M = r.M
    avisos = list(r.avisos)
    passo(1, 6, "trazendo o anterior para a grade do atual")
    ant = _na_grade(B, A, M)
    partes_ok = 0
    if modo == "partes":
        eixo = _eixo_longo(A)
        n = A.shape[eixo]
        mm = (A.dz, A.dy, A.dx)[eixo]
        bloco = max(int(round(BLOCO_MM / max(mm, 0.1))), 8)
        if n > 1.5 * bloco:
            soma = np.zeros(A.shape, np.float32)
            peso = np.zeros(A.shape, np.float32)
            inicios = list(range(0, max(n - bloco, 0) + 1, max(bloco // 2, 1)))
            if inicios[-1] + bloco < n:
                inicios.append(n - bloco)
            for nb, a0 in enumerate(inicios):
                b0 = min(a0 + bloco, n)
                sub = _sub(A, eixo, a0, b0)
                try:
                    centro = RR._cantos(sub).mean(0)
                    rs = registrar(sub, B, metrica, inicio=_inicio_para(M, centro), tempo_max=max(tempo_max / 4, 10))
                    dt = np.linalg.norm(rs.M[:3, 3] - M[:3, 3])
                    giro = abs(np.degrees(np.arccos(np.clip((np.trace(rs.M[:3, :3] @ M[:3, :3].T) - 1) / 2,
                                                            -1, 1))))
                    Mb = rs.M if (dt < 15 and giro < 10) else M
                    partes_ok += Mb is rs.M
                except Exception:  # noqa: BLE001
                    log.debug("bloco %s", nb, exc_info=True)
                    Mb = M
                vb = _na_grade(B, sub, Mb)
                rampa = np.minimum(np.arange(1, b0 - a0 + 1), np.arange(b0 - a0, 0, -1)).astype(np.float32)
                forma = [1, 1, 1]
                forma[eixo] = b0 - a0
                w = np.broadcast_to(rampa.reshape(forma), vb.shape).copy()
                w[~np.isfinite(vb)] = 0
                sl = [slice(None)] * 3
                sl[eixo] = slice(a0, b0)
                soma[tuple(sl)] += np.nan_to_num(vb) * w
                peso[tuple(sl)] += w
                passo(1, 6, f"alinhando por partes ({nb + 1}/{len(inicios)})")
            with np.errstate(invalid="ignore", divide="ignore"):
                ant = np.where(peso > 0, soma / peso, np.nan).astype(np.float32)
        else:
            modo = "rigido"
            avisos.append("região curta para alinhar por partes: alinhamento rígido")
    passo(2, 6, "igualando a intensidade")
    a = A.data.astype(np.float32)
    valido = np.isfinite(ant)
    cobertura = float(valido.mean())
    if valido.sum() < 100:
        raise ValueError("Os dois exames quase não têm região em comum depois do alinhamento.")
    lim_a = max(np.percentile(a[valido], 5), 0.1 * np.percentile(a[valido], 99))
    lim_b = max(np.nanpercentile(ant[valido], 5), 0.1 * np.nanpercentile(ant[valido], 99))
    sinal = valido & ((a > lim_a) | (np.nan_to_num(ant) > lim_b))
    if sinal.sum() < 100:
        raise ValueError("Pouca região com sinal para comparar.")
    bn = np.full(a.shape, np.nan, np.float32)
    ref = sinal & (a > lim_a)
    bn[valido] = _casar(ant[valido], a[valido], ref[valido]) if ref.sum() > 100 else ant[valido]
    passo(3, 6, "medindo o ruído e a diferença")
    d = np.where(sinal, a - bn, np.nan)
    ds = _suavizar(d, A.dz <= 3.0)
    vals = ds[sinal & np.isfinite(ds)]
    med = float(np.median(vals))
    mad = float(np.median(np.abs(vals - med))) * 1.4826
    ruido = max(mad, 1e-6)
    # borda: meio voxel de desalinho já dá diferença grande onde a imagem muda rápido (e os cortes de um exame 2D
    # nunca caem no mesmo lugar). O desvio esperado em cada voxel soma o ruído e |gradiente| × meio voxel.
    gr_a = np.sqrt(sum(g * g for g in np.gradient(np.nan_to_num(a))))
    gr_b = np.sqrt(sum(g * g for g in np.gradient(np.nan_to_num(bn))))
    gr = _suavizar(np.where(sinal, np.maximum(gr_a, gr_b), np.nan), A.dz <= 3.0)
    desvio = np.sqrt(ruido ** 2 + (BORDA_VOXEL * np.nan_to_num(gr)) ** 2)
    z = np.where(np.isfinite(ds), (ds - med) / desvio, 0).astype(np.float32)
    passo(4, 6, "separando as regiões")
    voxel_ml = A.dx * A.dy * A.dz / 1000.0
    min_vox = max(int(np.ceil(min_ml / max(voxel_ml, 1e-9))), 2)
    sobe = (z > limiar) & sinal
    desce = (z < -limiar) & sinal
    aumentou = np.zeros(a.shape, bool)
    diminuiu = np.zeros(a.shape, bool)
    nova = np.zeros(a.shape, bool)
    regioes = []
    pts = np.argwhere(sinal)
    centro_ijk = pts.mean(0)[::-1] if len(pts) else np.array(A.shape[::-1]) / 2
    centro = A.voxel_to_patient(*centro_ijk)
    ext = np.abs(A.matrix() @ (pts.max(0) - pts.min(0))[::-1]) if len(pts) else np.ones(3)
    mediana_a = float(np.percentile(a[sinal], 50))
    for nome, mk in (("aumentou", sobe), ("diminuiu", desce)):
        lab, n = rotular(mk)
        if n == 0:
            continue
        cont = np.bincount(lab.ravel(), minlength=n + 1)
        for rot in np.nonzero(cont >= min_vox)[0]:
            if rot == 0:
                continue
            m = lab == rot
            idx = np.argwhere(m)
            ma, mb = float(a[m].mean()), float(np.nanmean(bn[m]))
            tipo = nome
            if nome == "aumentou" and mb < 0.5 * ma and mb < mediana_a:
                tipo = "nova"
            {"aumentou": aumentou, "diminuiu": diminuiu, "nova": nova}[tipo][m] = True
            c_ijk = idx.mean(0)[::-1]
            p = A.voxel_to_patient(*c_ijk)
            tam = np.abs(A.matrix() @ (idx.max(0) - idx.min(0) + 1)[::-1])
            regioes.append({"tipo": tipo, "ml": float(cont[rot] * voxel_ml), "z": float(z[m].mean()),
                            "zmax": float(np.abs(z[m]).max()), "antes": mb, "depois": ma,
                            "variacao": (ma - mb) / max(abs(mb), 1e-6) * 100.0, "posicao": [float(x) for x in p],
                            "maior_mm": float(tam.max()), "corte": int(round(c_ijk[2])) + 1,
                            "lugar": _lugar(p, centro, ext)})
    regioes.sort(key=lambda x: -x["ml"] * abs(x["z"]))
    fracao = float((aumentou | diminuiu | nova).sum() / max(sinal.sum(), 1))
    if r.qualidade() == "fraca":
        avisos.append("alinhamento fraco: confira os dois exames lado a lado antes de confiar no mapa")
    if cobertura < 0.7:
        avisos.append("os dois exames cobrem regiões diferentes ({:.0%} em comum)".format(cobertura))
    if fracao > 0.15 or len(regioes) > 60:
        avisos.append("muita mudança espalhada ({:.0%} da região com sinal): provável diferença de aquisição "
                      "(aparelho, sequência, contraste), não doença".format(fracao))
    passo(6, 6, "pronto")
    return Resultado(M, r.qualidade(), r.metrica, float(r.valor), modo, partes_ok, ant, z, aumentou, diminuiu, nova,
                     regioes, fracao, cobertura, ruido, avisos, time.monotonic() - t0, voxel_ml)


# ------------------------------------------------------------------ texto e achados
def contagem(res: Resultado) -> dict:
    out = {}
    for t in ("nova", "aumentou", "diminuiu"):
        rs = [x for x in res.regioes if x["tipo"] == t]
        out[t] = (len(rs), sum(x["ml"] for x in rs))
    return out


def frase(res: Resultado, data_b: str) -> str:
    c = contagem(res)
    partes = []
    for t, nome in (("nova", "região(ões) nova(s)"), ("aumentou", "região(ões) com aumento de sinal"),
                    ("diminuiu", "região(ões) com redução de sinal")):
        n, ml = c[t]
        if n:
            partes.append(f"{n} {nome} ({ml:.2f} mL)")
    quando = _data(data_b)
    if not partes:
        return f"Sem mudança acima do limiar desde {quando}."
    return f"Desde {quando}: " + "; ".join(partes) + "."


def itens_para_o_banco(res: Resultado, par: Par, serie_a: str, versao: str, intervalo_dias: int | None,
                       desc_a: str = "") -> list[dict]:
    from ipe.ai import achados as AC
    c = contagem(res)
    nums = {"novas": AC.numero(c["nova"][0], "", "Regiões novas"),
            "aum": AC.numero(c["aumentou"][0], "", "Regiões que aumentaram"),
            "dim": AC.numero(c["diminuiu"][0], "", "Regiões que diminuíram"),
            "ml_novas": AC.numero(round(c["nova"][1], 3), "mL", "Volume novo"),
            "ml_aum": AC.numero(round(c["aumentou"][1], 3), "mL", "Volume que aumentou"),
            "ml_dim": AC.numero(round(c["diminuiu"][1], 3), "mL", "Volume que diminuiu"),
            "fracao": AC.numero(round(res.fracao * 100, 2), "%", "Região com sinal que mudou"),
            "alinhamento": AC.numero(round(res.valor, 3), "", "Alinhamento (correlação)")}
    if intervalo_dias is not None:
        nums["dias"] = AC.numero(int(intervalo_dias), "dias", "Intervalo")
    eleg = "; ".join([f"comparado com {_data(par.data_b)} ({par.desc_b})",
                      f"qualidade do alinhamento {res.qualidade}", MODOS.get(res.modo, res.modo).split(" (")[0].lower()]
                     + list(par.avisos) + list(res.avisos))
    base = {"series_uid": serie_a, "modelo": "Ipê O que mudou", "versao": versao, "elegibilidade": eleg}
    itens = [dict(base, rotulo="R", tipo="O que mudou (resumo)", local=frase(res, par.data_b), numeros=nums)]
    if desc_a:
        itens[0]["tipo"] = f"O que mudou (resumo) · {desc_a}"
    for i, rg in enumerate(res.regioes[:MAX_REGIOES], start=1):
        itens.append(dict(base, rotulo=f"M{i}", tipo=f"Região: {NOMES[rg['tipo']].lower()}",
                          local=f"{rg['lugar']} · corte {rg['corte']}", posicao=rg["posicao"],
                          numeros={"ml": AC.numero(round(rg["ml"], 3), "mL", "Volume"),
                                   "z": AC.numero(round(rg["z"], 1), "", "z médio"),
                                   "var": AC.numero(round(rg["variacao"], 1), "%", "Variação do sinal"),
                                   "maior": AC.numero(round(rg["maior_mm"], 1), "mm", "Maior extensão")}))
    return itens


def intervalo(data_a: str, data_b: str) -> int | None:
    from datetime import datetime
    try:
        return (datetime.strptime(str(data_a), "%Y%m%d") - datetime.strptime(str(data_b), "%Y%m%d")).days
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ gravar
def _recorte(mk: np.ndarray):
    idx = np.argwhere(mk)
    a, b = idx.min(0), idx.max(0) + 1
    return tuple(slice(x, y) for x, y in zip(a, b)), tuple(int(x) for x in a)


def gravar(res: Resultado, A, frames_a, repo, db, storage_root, study_a: str, serie_a: str, par: Par,
           versao: str = "") -> dict:
    """Grava o anterior registrado (série no exame atual), a SEG e os achados. Troca os de uma rodada anterior com o
    mesmo exame de comparação. Devolve {'anterior': uid, 'seg': [uids], 'achados': [ids]}."""
    from types import SimpleNamespace

    from ipe.imaging import registro_saida as SAIDA
    from ipe.imaging.seg_writer import build_seg
    from ipe.importer.scanner import Importer
    storage_root = Path(storage_root)
    desc_ant = f"{par.desc_b[:30]} · {MARCA_ANTERIOR} {_data(par.data_b)}"[:64]
    desc_seg = desc_do_mapa(repo, serie_a)
    for se in repo.series_for_study(study_a):
        if (se.description or "") in (desc_ant, desc_seg):
            try:
                repo.delete_series(se.series_uid, storage_root)
            except Exception:  # noqa: BLE001
                log.exception("trocar a série de uma rodada anterior")
    origem_a = repo.instances_for_series(serie_a)[0]["path"]
    uid_ant, _sops = SAIDA.gravar(db, storage_root, A, np.nan_to_num(res.anterior), origem_a, origem_a, desc_ant, res.M)
    segs = []
    for nome in ("nova", "aumentou", "diminuiu"):
        mk = getattr(res, nome)
        if mk.any():
            fat, off = _recorte(mk)
            segs.append((SimpleNamespace(mask=mk[fat], offset=off), NOMES[nome], CORES[nome]))
    novas = []
    if segs:
        ds = build_seg(A, segs, A.source_path or origem_a, frames=frames_a, series_number=SERIE_SEG,
                       description=desc_seg, algoritmo=("AUTOMATIC", "Ipe O que mudou"))
        tmp = Path(tempfile.mkdtemp(prefix="ipe_mudanca_"))
        try:
            ds.save_as(tmp / "seg.dcm", enforce_file_format=True)
            r = Importer(db, storage_root, copy_to_storage=True, origin="import").import_paths([tmp])
            novas = sorted(getattr(r, "new_series", None) or [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    info = repo.study_info(study_a) or {}
    itens = itens_para_o_banco(res, par, serie_a, versao, intervalo(info.get("study_date"), par.data_b),
                               ((repo.series_meta(serie_a) or {}).get("description") or "").strip())
    ids = repo.gravar_achados(study_a, FERRAMENTA, itens, series_uid=serie_a)
    return {"anterior": uid_ant, "seg": novas, "achados": ids}


def desc_do_mapa(repo, serie_a: str) -> str:
    """Nome da SEG do mapa, uma por série comparada (0.100.197: antes era uma só por exame, e comparar uma segunda
    série apagava o mapa da primeira)."""
    d = ((repo.series_meta(serie_a) or {}).get("description") or "").strip()
    return f"{DESC_SEG} · {d}"[:64] if d else DESC_SEG


def volume_da_serie(repo, serie_uid: str, cache=None):
    """(Volume, quadros) de uma série do banco."""
    from ipe.imaging.series import FrameCache, build_frames
    from ipe.imaging.volume import build_volume
    frames = build_frames(repo.instances_for_series(serie_uid), serie_uid)
    return build_volume(frames, cache or FrameCache(512)), frames


# ------------------------------------------------------------------ em lote (0.100.197)
# Pedido dele: "escolher várias sequências — abre uma aba onde seleciono sequências do 1º, 2º, 3º estudos e tudo é
# comparado". Cada série marcada num exame é comparada com a série marcada mais parecida do exame marcado logo
# antes dele (1º × 2º, 2º × 3º…); com `basal`, também com a do exame mais antigo marcado.
@dataclass
class Tarefa:
    study_a: str
    data_a: str
    par: Par


def series_do_exame(repo, study_uid: str) -> list:
    """As séries que dá para comparar (sem as que o próprio “O que mudou?” e as IAs gravam)."""
    out = []
    for se in repo.series_for_study(study_uid):
        d = se.description or ""
        if MARCA_ANTERIOR in d or d.startswith(DESC_SEG) or str(getattr(se, "modality", "") or "") in ("SEG", "SR",
                                                                                                         "PR", "KO"):
            continue
        out.append(se)
    return out


def exames_do_paciente(repo, study_uid: str) -> list[tuple[str, str]]:
    """[(study_uid, data)] deste exame e dos outros do paciente com a mesma modalidade, do mais recente ao mais
    antigo (inclui os mais novos que este)."""
    info = repo.study_info(study_uid) or {}
    mods = set(str(info.get("modalities") or "").replace("\\", "/").split("/")) - {""}
    out = [(study_uid, str(info.get("study_date") or ""))]
    for r in repo.other_studies_same_patient(study_uid):
        if mods and not (set(str(r.modalities or "").replace("\\", "/").split("/")) & mods):
            continue
        out.append((r.study_uid, str(r.study_date or "")))
    return sorted(out, key=lambda x: x[1], reverse=True)


def mesma_sequencia(a: dict, b: dict, sozinhas: bool = False) -> tuple[float, list[str]] | None:
    """(pontos, avisos) se A e B parecem a mesma sequência — no lote pede ao menos uma palavra da descrição em
    comum (o mesmo plano sozinho juntava T1 com FLAIR), a não ser que cada exame tenha só uma série marcada."""
    pts, avisos = semelhanca(a, b)
    if pts < 1.0:
        return None
    if not sozinhas and not (_palavras(a.get("descricao", "")) & _palavras(b.get("descricao", ""))):
        return None
    return pts, avisos


def _casar_exames(repo, series_a: list[str], series_b: list[str], cache: dict) -> dict[str, tuple]:
    """{serie_a: (pts, serie_b, avisos)} — cada série de B entra num par só, as mais parecidas primeiro."""
    def par_(uid):
        if uid not in cache:
            cache[uid] = parametros(repo, uid)
        return cache[uid]
    sozinhas = len(series_a) == 1 and len(series_b) == 1
    cand = []
    for a in series_a:
        for b in series_b:
            m = mesma_sequencia(par_(a), par_(b), sozinhas)
            if m is not None:
                cand.append((m[0], a, b, m[1]))
    out, usadas = {}, set()
    for pts, a, b, av in sorted(cand, key=lambda x: -x[0]):
        if a in out or b in usadas:
            continue
        out[a] = (pts, b, av)
        usadas.add(b)
    return out


def tarefas_em_lote(repo, marcadas: dict[str, list[str]], datas: dict[str, str] | None = None,
                    basal: bool = False) -> tuple[list[Tarefa], list[tuple[str, str]]]:
    """(tarefas, sem_par[(serie, motivo)]) a partir das séries marcadas por exame."""
    datas = dict(datas or {})
    for st in marcadas:
        if st not in datas:
            datas[st] = str((repo.study_info(st) or {}).get("study_date") or "")
    exames = sorted([st for st, ss in marcadas.items() if ss], key=lambda st: datas.get(st, ""), reverse=True)
    tarefas: list[Tarefa] = []
    sem_par: list[tuple[str, str]] = []
    if len(exames) < 2:
        return tarefas, [(s, "marque séries em pelo menos dois exames") for st in exames for s in marcadas[st]]
    mais_antigo = exames[-1]
    cache: dict = {}
    for i, st in enumerate(exames[:-1]):
        alvos = [exames[i + 1]]
        if basal and mais_antigo not in alvos:
            alvos.append(mais_antigo)
        casados = {sb: _casar_exames(repo, list(marcadas[st]), list(marcadas[sb]), cache) for sb in alvos}
        for serie_a in marcadas[st]:
            achou = False
            for sb in alvos:
                m = casados[sb].get(serie_a)
                if m is None:
                    continue
                pts, serie_b, avisos = m
                meta = repo.series_meta(serie_b) or {}
                tarefas.append(Tarefa(st, datas.get(st, ""), Par(serie_a, serie_b, sb, datas.get(sb, ""),
                                                                 meta.get("description") or "", pts, list(avisos))))
                achou = True
            if not achou:
                sem_par.append((serie_a, "nenhuma série parecida marcada no exame anterior"))
    return tarefas, sem_par
