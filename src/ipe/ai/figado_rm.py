"""Gordura e ferro hepáticos na RM (0.99.49) — pedido dele em 04/11/2026: *"quero também medir o ferro e
a gordura hepática na ressonância"*.

**O que o acervo mostrou** (RM ABDOME TOTAL de 04/11, GE Optima MR450w, 1,5 T):
- **IDEAL IQ**: o aparelho já grava os mapas — "FatFrac: IDEAL IQ (R2*)" (ImageType DERIVED\\PRIMARY\\
  DIXON\\FAT_FRACTION) e "R2*: IDEAL IQ (R2*)" (…\\R2_STAR_MAP), 32 cortes de 16 mm a cada 8 mm, pixel
  1,56 mm. O mapa de gordura vem **em porcentagem** (a gordura subcutânea dá 91–100; o ar, ruído de −100 a
  200); o de R2* em **s⁻¹** (tecido magro ≈ 47 s⁻¹).
- **Dupla eco** "3D Ax IN/OUT": as duas ecos na **mesma série**, TE 2,08 ms (fora de fase) e 4,17 ms (em
  fase); e o LAVA Flex com "InPhase:" e "OutPhase:" em séries separadas.

**O que o programa faz** — o fígado vem do TotalSegmentator (`total_mr`, fígado e baço, e
`liver_segments_mr` para os segmentos de Couinaud), rodado numa série anatômica axial do exame; a máscara é
levada, ponto a ponto pela posição no paciente, para a grade de cada mapa:

| medida | de onde | conta |
|---|---|---|
| **PDFF** (fração de gordura pela densidade de prótons) | mapa de fração de gordura do aparelho (IDEAL IQ, mDIXON Quant, LiverLab) | mediana, média e p25–p75 no fígado (a borda, 1 voxel, fica de fora); por segmento |
| **R2\\*** e T2\\* | mapa de R2\\* (ou de T2\\*, convertido: R2\\* = 1000/T2\\*) | mediana no fígado e no baço |
| **ferro estimado** | R2\\* a 1,5 T | LIC ≈ 0,0254 · R2\\* + 0,202 mg Fe/g (Wood et al., Blood 2005) |
| **ferro a 3 T** (0.99.50) | R2\\* a 3 T | R2\\* ÷ 2,05 = equivalente a 1,5 T (fígado, Alam et al., JCMR 2016), depois Wood |
| **grau** (0.99.50) | LIC | 3,2–7 leve, 7–15 moderada, > 15 grave (mg Fe/g) — texto de referência |
| **fração de sinal de gordura** | dupla eco em fase / fora de fase | (EF − FF) / (2 · EF) com as médias do fígado; **não é PDFF** |

Referências, como texto ao lado do número (nunca veredito): PDFF ≥ 6,4% grau ≥ 1, ≥ 17,4% grau ≥ 2,
≥ 22,1% grau 3 — limiares de alta especificidade em DHGNA (Tang et al., Radiology 2015). Na dupla eco,
em fase com sinal **menor** que fora de fase sugere ferro (a queda de T2\\* entre 2 e 4 ms) — e o ferro
faz a fração de sinal de gordura sair menor que a real.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from ipe.ai import achados as AC

log = logging.getLogger(__name__)

FERRAMENTA = "figado_rm"
TITULO = "Gordura e ferro hepáticos na RM (IA)"
MARCA = "· TotalSegmentator"
DESC_SEG = f"Fígado na RM {MARCA}"
SERIE_SEG = 983
MIN_CORTES = 20
MODALIDADES = ("MR",)
MOTIVO_MODALIDADE = "A gordura e o ferro hepáticos por esta ferramenta são medidos na RM."
MODELO = "TotalSegmentator total_mr + liver_segments_mr; mapas do aparelho"
CHAVE_SAIDA = "figado_rm"
TIPO_GORDURA = "Gordura hepática (PDFF)"
TIPO_FERRO = "Ferro hepático (R2*)"
TIPO_DIXON = "Gordura hepática (dupla eco)"
TIPO_RIGIDEZ = "Rigidez hepática (elastografia por RM)"
#: 0.100.94: a imagem de conferência da ROI automática da elastografia
DESC_RIGIDEZ = "Rigidez hepática: ROI automática"
SERIE_RIGIDEZ = 984

#: Wood et al., Blood 2005;106:1460 — R2* (s⁻¹) a 1,5 T → concentração hepática de ferro (mg Fe/g de peso seco)
WOOD_A, WOOD_B = 0.0254, 0.202
#: Alam et al., J Cardiovasc Magn Reson 2016;18:40 — no fígado o R2* a 3 T foi 105% maior que a 1,5 T (ajuste
#: linear, R² 0,993); os autores sugerem dividir o R2* de 3 T por ~2 para chegar ao equivalente a 1,5 T.
ALAM_FATOR = 2.05
#: Hankins et al., Blood 2009;113:4853 — regressão R2*-MRI × biópsia a 1,5 T (inclinação 28,02, intercepto −454,85, com
#: a concentração em µg Fe/g); em mg Fe/g de peso seco: LIC = 0,02802 · R2* − 0,45485 (R2* em s⁻¹)
HANKINS_A, HANKINS_B = 0.02802, -0.45485
#: faixas de sobrecarga pelo LIC (mg Fe/g de peso seco) — Abdom Radiol 2022 (doi 10.1007/s00261-022-03762-4)
LIC_GRAUS = ((15.0, "sobrecarga grave (> 15)"), (7.0, "sobrecarga moderada (7–15)"),
             (3.2, "sobrecarga leve (3,2–7)"))
LIC_REF = "LIC < 1,8 normal, 3,2–7 leve, 7–15 moderada, > 15 mg Fe/g grave"
#: 0.100.87: limite superior do normal do LIC (mg Fe/g de peso seco) — o mesmo usado na calibração de Wood
LIC_NORMAL = 1.8
#: graus histológicos da esteatose pelo PDFF — limiares de Tang et al. (Radiology 2015)
PDFF_GRAUS = ((22.1, 3, "acentuada"), (17.4, 2, "moderada"), (6.4, 1, "leve"))
#: PDFF a partir do qual se fala em esteatose (≥ 5% dos hepatócitos com gordura, o critério histológico)
PDFF_ESTEATOSE = 5.0
PDFF_REF = "PDFF ≥ 6,4% grau ≥ 1, ≥ 17,4% grau ≥ 2, ≥ 22,1% grau 3 (Tang et al., Radiology 2015)"

_FF_DESC = ("FATFRAC", "FAT FRAC", "FAT FRACTION", "FAT_FRACTION", "PDFF", "FF MAP", "FATFRACTION", "FAT%")
_R2_DESC = ("R2*", "R2STAR", "R2 STAR", "R2_STAR")
_T2_DESC = ("T2*", "T2STAR", "T2 STAR", "T2_STAR")

SEGMENTOS = {f"liver_segment_{k}": f"S{k}" for k in range(1, 9)}

# Configurações ▸ CAD/IA
CHAVE_AUTO = "figado_rm.auto"
CHAVE_EXAME_CONTEM = "figado_rm.exame_contem"
CHAVE_MODALIDADES = "figado_rm.modalidades"
CHAVE_PRIOR_CT = "figado_rm.prioridade"
CHAVE_ESPESSURA = "figado_rm.espessura_max"
CHAVE_MIN_CORTES = "figado_rm.min_cortes"
CHAVE_DESTINOS = "figado_rm.destinos"
CHAVE_SEGMENTOS = "figado_rm.segmentos"
#: 0.100.126: fórmula do ferro (LIC) que vale nos números e na classificação: 0 = pelo campo do aparelho
#: (1,5 T: Wood; 3 T: Hankins), 1 = sempre Wood, 2 = sempre Hankins. As duas são sempre calculadas e mostradas.
CHAVE_FERRO_FORMULA = "figado_rm.ferro_formula"
PADROES = {
    CHAVE_AUTO: False,
    CHAVE_EXAME_CONTEM: "ABD|ABDOME|ABDOMEN|ABDOMINAL|FIGADO|HEPAT|FERRO|LIVER|COLANGIO",
    CHAVE_MODALIDADES: ["MR"],
    CHAVE_PRIOR_CT: "WATER: 3D AX|WATER|LAVA|VIBE|MDIXON|DIXON|IN PHASE|INPHASE|T1|AX",
    CHAVE_ESPESSURA: 6.0,
    CHAVE_MIN_CORTES: MIN_CORTES,
    CHAVE_DESTINOS: [],
    CHAVE_SEGMENTOS: 1.0,
}
PERFIL = {"modalidades": CHAVE_MODALIDADES, "exame_contem": CHAVE_EXAME_CONTEM, "prior_ct": CHAVE_PRIOR_CT,
          "prior_mr": CHAVE_PRIOR_CT, "espessura": CHAVE_ESPESSURA, "min_cortes": CHAVE_MIN_CORTES,
          "excluir": ("FATFRAC", "FAT FRAC", "R2*", "T2*", "ADC", "DWI", "DIFUS", "FAT:", "ORIG ", "PELVE", "PELVIS",
                      "TOUCH", "STGRY", "ATTEN", "WAVE", "ST8K", "ST20K", "MRE", "ELASTO")}
NOME_CADIA = "Gordura, ferro e rigidez hepáticos (RM)"
TITULO_CADIA = ("Gordura (PDFF), ferro (R2*) e rigidez (elastografia) do fígado na RM — TotalSegmentator + mapas do "
                "aparelho")
EXPLICACAO_CADIA = ("Na RM de abdome: acha o fígado e o baço (e os segmentos de Couinaud) numa série axial e mede "
                    "nos mapas do aparelho — fração de gordura (IDEAL IQ, mDIXON Quant, LiverLab) e R2* —, com a "
                    "estimativa de ferro a 1,5 T; com a dupla eco em fase / fora de fase, a fração de sinal de "
                    "gordura; com a elastografia (MR-Touch e afins), a rigidez numa ROI automática — o fígado a ≥ 5 mm da "
                    "borda, dentro da confiança do aparelho e sem os vasos grandes —, com a imagem de conferência. Os "
                    "números aparecem em Aplicações ▸ Achados de IA, para conferir antes do laudo.")
OPCOES = ((CHAVE_SEGMENTOS, "Por segmento de Couinaud (1 = sim, 0 = não):", 0.0, 1.0, "",
           "Roda também a tarefa liver_segments_mr e dá a gordura de cada segmento (uns minutos a mais)."),
          (CHAVE_FERRO_FORMULA, "Fórmula do ferro (LIC):", 0.0, 2.0, "",
           "0 = pelo campo do aparelho (1,5 T Wood, 3 T Hankins); 1 = sempre Wood; 2 = sempre Hankins. As duas "
           "aparecem nos resultados; esta escolha vale para o LIC principal e a classificação."),)
CHAVES_GORDURA = ("pdff_mediana", "pdff_media", "pdff_p25", "pdff_p75", "pdff_segmentos", "voxels", "classificacao")
CHAVES_FERRO = ("r2_mediana", "t2_ms", "r2_15", "lic", "lic_formula", "lic_wood", "lic_hankins", "lic_grau", "campo_t",
                "baco_r2", "r2_p25", "r2_p75", "classificacao")
CHAVES_DIXON = ("ff_sinal", "ef", "ff", "razao_ef_ff")
CHAVES_RIGIDEZ = ("kpa_media", "kpa_mediana", "kpa_p25", "kpa_p75", "area_cm2", "cortes", "fracao_confiavel",
                  "heterogeneidade", "faixa", "outra_aquisicao", "classificacao")
CHAVES = CHAVES_GORDURA + CHAVES_FERRO + CHAVES_DIXON + CHAVES_RIGIDEZ


def config(settings, chave):
    if chave == CHAVE_MODALIDADES:
        return ["MR"]
    if settings is None:
        return PADROES.get(chave)
    try:
        v = settings.get(chave, PADROES.get(chave))
    except Exception:  # noqa: BLE001
        v = PADROES.get(chave)
    return PADROES.get(chave) if v is None else v


def exame_serve(info: dict, settings=None) -> bool:
    from ipe.ai import totalseg as TS
    return TS.exame_serve(info, settings, PERFIL, config)


def escolher_serie(repo, study_uid: str, settings=None):
    from ipe.ai import totalseg as TS
    return TS.escolher_serie(repo, study_uid, settings, PERFIL, config, min_absoluto=MIN_CORTES)


def ja_feita(repo, study_uid: str) -> bool:
    from ipe.ai import totalseg as TS
    return TS.ja_segmentado(repo, study_uid, DESC_SEG)


def tarefas(modalidade: str = "MR", settings=None) -> list[dict]:
    out = [{"nome": "total_mr", "roi": ["liver", "spleen"], "rotulo": "fígado e baço", "figado_rm": True}]
    if float(config(settings, CHAVE_SEGMENTOS) or 0) >= 0.5:
        out.append({"nome": "liver_segments_mr", "rotulo": "segmentos do fígado (Couinaud)", "figado_rm": True})
    return out


# ------------------------------------------------------------------ achar as séries
def _sem_acento(t: str) -> str:
    from ipe.ai.totalseg import _sem_acento as f
    return f(t)


def _cabecalho(repo, series_uid: str):
    import pydicom
    inst = repo.instances_for_series(series_uid)
    if not inst:
        return None
    try:
        return pydicom.dcmread(inst[len(inst) // 2]["path"], stop_before_pixels=True, force=True)
    except Exception:  # noqa: BLE001
        return None


#: 0.100.86: imagens do Dixon que **não** são mapa ("WATER: IDEAL IQ (R2*)" — o "(R2*)" é o nome da sequência)
_NAO_MAPA_IT = ("WATER", "FAT", "IN_PHASE", "OUT_PHASE", "INPHASE", "OUTPHASE", "OPP_PHASE")
_NAO_MAPA_DESC = ("WATER", "FAT", "INPHASE", "IN PHASE", "OUTPHASE", "OUT PHASE", "OPPOSED", "AGUA")


def _mapa_pela_imagetype(image_type) -> str | None:
    """"ff"/"r2"/"t2", "" (é imagem do Dixon, não mapa) ou None (a ImageType não diz)."""
    partes = [str(x).upper().strip() for x in (image_type or [])]
    it = " ".join(partes)
    if "FAT_FRACTION" in it or "FATFRACTION" in it or "PDFF" in it:
        return "ff"
    if "R2_STAR" in it or "R2STAR" in it:
        return "r2"
    if "T2_STAR" in it or "T2STAR" in it:
        return "t2"
    if "DIXON" in partes and any(x in _NAO_MAPA_IT for x in partes):
        return ""
    return None


def tipo_do_mapa(descricao: str, image_type) -> str:
    """"ff", "r2", "t2" ou "" — pela ImageType (o arquivo manda) e, sem ela, pela descrição.

    0.100.86: "WATER: IDEAL IQ (R2*)" e "FAT: IDEAL IQ (R2*)" eram lidas como mapa de R2* (o "(R2*)" é o nome da
    sequência IDEAL IQ) — e, vindo depois do mapa verdadeiro, tomavam o lugar dele: o "R2*" era o sinal da água."""
    pela_it = _mapa_pela_imagetype(image_type)
    if pela_it is not None:
        return pela_it
    import re
    d = _sem_acento(descricao or "")
    if ":" in d:
        d = d.split(":", 1)[0]              # GE: "<tipo>: <sequência>"
    if any(p in d for p in _FF_DESC):
        return "ff"
    unidade_ms = "(MS)" in d.replace(" ", "")
    d = re.sub(r"\(.*?\)", " ", d)            # "(R2*)": o nome da sequência, não o tipo
    if any(d.strip().startswith(p) for p in _NAO_MAPA_DESC):
        return ""
    junto = d.replace(" ", "")
    if any(p.replace(" ", "") in junto for p in _R2_DESC):
        return "r2"
    if any(p.replace(" ", "") in junto for p in _T2_DESC) and ("MAP" in d or unidade_ms):
        return "t2"
    return ""


def mapas_do_exame(repo, study_uid: str) -> dict:
    """{"ff": series_uid, "r2"/"t2": series_uid}. 0.100.86: de cada tipo, o que a ImageType confirma e, entre
    esses, o de mais cortes (o R2* do IDEAL IQ cobre o fígado; o do STARMAP, 3 cortes) — antes, o último da lista."""
    melhor: dict[str, tuple] = {}
    for s in repo.series_for_study(study_uid):
        if (s.modality or "").upper() != "MR":
            continue
        ds = _cabecalho(repo, s.series_uid)
        it = ds.get("ImageType") if ds is not None else None
        tipo = tipo_do_mapa(s.description or "", it)
        if not tipo:
            continue
        try:
            n = len(repo.instances_for_series(s.series_uid))
        except Exception:  # noqa: BLE001
            n = 0
        nota = (_mapa_pela_imagetype(it) is not None, n)
        if tipo not in melhor or nota > melhor[tipo][0]:
            melhor[tipo] = (nota, s.series_uid)
    out = {k: v[1] for k, v in melhor.items()}
    if "r2" in out:
        out.pop("t2", None)
    return out


def dupla_eco(repo, study_uid: str):
    """(frames fora de fase, frames em fase, descrição) ou None.

    Preferência: a série com as **duas ecos juntas** (dupla eco verdadeira); senão o par "InPhase:" /
    "OutPhase:" da mesma aquisição. Fora de fase é a eco mais curta."""
    import pydicom

    from ipe.imaging.series import build_frames
    series = [s for s in repo.series_for_study(study_uid) if (s.modality or "").upper() == "MR"]
    for s in series:
        d = _sem_acento(s.description or "")
        if not ("IN/OUT" in d or "IN-OUT" in d or "DUAL ECHO" in d or "DUALECHO" in d or "IN OUT" in d):
            continue
        inst = repo.instances_for_series(s.series_uid)
        tes: dict[float, list] = {}
        for i in inst:
            try:
                te = float(pydicom.dcmread(i["path"], stop_before_pixels=True, force=True,
                                           specific_tags=["EchoTime"]).EchoTime)
            except Exception:  # noqa: BLE001
                continue
            tes.setdefault(round(te, 2), []).append(i)
        if len(tes) == 2:
            curta, longa = sorted(tes)
            return (build_frames(tes[curta], s.series_uid), build_frames(tes[longa], s.series_uid),
                    f"{s.description} (TE {curta:g} e {longa:g} ms)")
    pares = {}
    for s in series:
        d = _sem_acento(s.description or "")
        if d.startswith("ORIG "):
            continue
        for chave, papel in (("INPHASE:", "ef"), ("IN PHASE:", "ef"), ("OUTPHASE:", "ff"), ("OUT PHASE:", "ff"),
                             ("OPPOSED", "ff")):
            if d.startswith(chave) or (chave == "OPPOSED" and chave in d):
                resto = d.split(":", 1)[-1].strip()
                pares.setdefault(resto, {})[papel] = s
    for resto, par in pares.items():
        if "ef" in par and "ff" in par:
            ef = build_frames(repo.instances_for_series(par["ef"].series_uid), par["ef"].series_uid)
            ff = build_frames(repo.instances_for_series(par["ff"].series_uid), par["ff"].series_uid)
            return ff, ef, f"{par['ff'].description} / {par['ef'].description}"
    return None


# ------------------------------------------------------------------ amostrar a máscara noutra grade
def _amostrar(vol_mascara, mascara: np.ndarray, vol_alvo) -> np.ndarray:
    """A máscara (grade de `vol_mascara`) levada para a grade de `vol_alvo`, pelo vizinho mais próximo,
    ponto a ponto na posição do paciente. Corte a corte: o LAVA do acervo tem 126 × 512 × 512."""
    nz, ny, nx = vol_alvo.data.shape
    mz, my, mx = mascara.shape
    jj, ii = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij")
    base = np.stack([ii.ravel(), jj.ravel(), np.zeros(ii.size)]).astype(float)
    inv = np.linalg.inv(vol_mascara.matrix())
    M = vol_alvo.matrix()
    o_alvo, o_masc = np.asarray(vol_alvo.origin, float), np.asarray(vol_mascara.origin, float)
    out = np.zeros((nz, ny, nx), bool)
    zs = np.nonzero(mascara.any(axis=(1, 2)))[0]
    if not len(zs):
        return out
    for k in range(nz):
        base[2] = k
        q = inv @ (o_alvo[:, None] + M @ base - o_masc[:, None])
        qk = np.rint(q[2]).astype(int)
        if qk.max() < zs[0] or qk.min() > zs[-1]:
            continue
        qi, qj = np.rint(q[0]).astype(int), np.rint(q[1]).astype(int)
        ok = (qi >= 0) & (qi < mx) & (qj >= 0) & (qj < my) & (qk >= 0) & (qk < mz)
        fatia = np.zeros(ny * nx, bool)
        fatia[ok] = mascara[qk[ok], qj[ok], qi[ok]]
        out[k] = fatia.reshape(ny, nx)
    return out


def _ero2(m: np.ndarray, n: int = 1) -> np.ndarray:
    """Erosão só no plano de cada corte: os mapas têm cortes grossos (16 mm no IDEAL IQ do acervo) e
    erodir na direção do corte apagaria o fígado inteiro."""
    from ipe.ai.composicao import _ero2 as e
    return np.stack([e(s, n) for s in m]) if m.ndim == 3 else e(m, n)


def grau_do_ferro(lic: float | None) -> str:
    """Faixa de referência do LIC (texto ao lado do número, nunca veredito)."""
    if lic is None:
        return ""
    for limite, txt in LIC_GRAUS:
        if lic >= limite:
            return txt
    if lic >= LIC_NORMAL:
        return "acima do normal (1,8–3,2), abaixo da sobrecarga leve"
    return "normal (< 1,8)"


def grau_da_gordura(pdff: float | None) -> int | None:
    """Grau histológico estimado (0–3) pelos limiares de Tang et al. (Radiology 2015)."""
    if pdff is None:
        return None
    for limite, g, _nome in PDFF_GRAUS:
        if pdff >= limite:
            return g
    return 0


def classificar_gordura(pdff: float | None) -> str:
    """A classificação sugerida pelo PDFF (texto curto; o médico confirma ou corrige)."""
    if pdff is None:
        return ""
    g = grau_da_gordura(pdff)
    if g:
        return {1: "Esteatose leve (grau 1)", 2: "Esteatose moderada (grau 2)", 3: "Esteatose acentuada (grau 3)"}[g]
    if pdff >= PDFF_ESTEATOSE:
        return "Esteatose discreta (5–6,4%, abaixo do grau 1)"
    return "Sem esteatose (PDFF < 5%)"


def classificar_ferro(lic: float | None) -> str:
    if lic is None:
        return ""
    if lic >= 15.0:
        return "Sobrecarga de ferro grave"
    if lic >= 7.0:
        return "Sobrecarga de ferro moderada"
    if lic >= 3.2:
        return "Sobrecarga de ferro leve"
    if lic >= LIC_NORMAL:
        return "Ferro acima do normal, abaixo da sobrecarga leve"
    return "Sem sobrecarga de ferro"


DICAS = {
    "esteatose": "PDFF ≥ 5% é o limiar usual de esteatose na RM: corresponde ao critério histológico de 5% ou mais dos "
                 "hepatócitos com gordura.",
    "tang": "Grau histológico estimado pelo PDFF, com os limiares de alta especificidade de Tang et al. (Radiology "
            "2015): < 6,4% grau 0; 6,4–17,4% grau 1; 17,4–22,1% grau 2; ≥ 22,1% grau 3. Estimativa, não "
            "substitui a biópsia.",
    "lic": "Concentração de ferro estimada pelo R2*. Wood et al. (Blood 2005): LIC = 0,0254 · R2* + 0,202 mg Fe/g de "
           "peso seco, a 1,5 T (a 3 T, R2* ÷ 2,05 antes — Alam et al., JCMR 2016). Hankins et al. (Blood 2009): "
           "LIC = 0,02802 · R2* − 0,45485, no R2* do aparelho. As duas aparecem; a que vale na classificação vem "
           "do campo do exame (1,5 T Wood, 3 T Hankins) ou da escolha nas Configurações. Faixas: < 1,8 normal; "
           "3,2–7 leve; 7–15 moderada; > 15 grave.",
    "rigidez": "Faixas da elastografia por RM 2D a 60 Hz (Venkatesh, Yin & Ehman, JMRI 2013): < 2,5 kPa normal; "
               "2,5–2,9 normal ou inflamação; 2,9–3,5 fibrose estágio 1–2; 3,5–4,0 estágio 2–3; 4,0–5,0 estágio 3–4; "
               "> 5,0 estágio 4 ou cirrose. Inflamação, congestão, colestase e jejum curto também aumentam a "
               "rigidez — texto de referência.",
    "r2": "R2* do fígado a 1,5 T: o normal costuma ficar abaixo de ~70 s⁻¹ (T2* acima de ~14 ms). O do baço ajuda a "
          "ver o padrão: alto no baço junto com o fígado lembra o padrão reticuloendotelial (transfusões); só o "
          "fígado, o parenquimatoso (hemocromatose) — texto de referência.",
}


def _valor(a: dict, k: str):
    return (AC.numeros_validos(a).get(k) or {}).get("v")


def resultado_do_achado(a: dict) -> str | None:
    """A classificação sugerida (o que o médico escreveu na correção, ou refeita pelos números que valem)."""
    if "classificacao" in (a.get("corrigidos") or {}):
        return str(a["corrigidos"]["classificacao"] or "").strip() or None
    if a.get("tipo") == TIPO_GORDURA:
        v = _valor(a, "pdff_mediana")
        return classificar_gordura(float(v)) if isinstance(v, (int, float)) else None
    if a.get("tipo") == TIPO_FERRO:
        v = _valor(a, "lic")
        return classificar_ferro(float(v)) if isinstance(v, (int, float)) else None
    if a.get("tipo") == TIPO_RIGIDEZ:
        from ipe.ai import elastografia_rm as EL
        v = _valor(a, "kpa_media")
        return EL.classificar(float(v)) if isinstance(v, (int, float)) else None
    return None


def escalas_do_achado(a: dict) -> list[tuple[str, str, str]]:
    """(escala, valor, dica) — a tabela da classificação, como a das calcificações vasculares da mama."""
    out = []
    if a.get("tipo") == TIPO_GORDURA:
        v = _valor(a, "pdff_mediana")
        if not isinstance(v, (int, float)):
            return []
        num = f"{float(v):.1f}".replace(".", ",")
        out.append(("Esteatose (PDFF ≥ 5%)", ("Sim — PDFF {}%" if v >= PDFF_ESTEATOSE else "Não — PDFF {}%").format(num),
                    DICAS["esteatose"]))
        g = grau_da_gordura(float(v))
        nomes = {0: "0 — sem esteatose relevante", 1: "1 — leve", 2: "2 — moderada", 3: "3 — acentuada"}
        out.append(("Grau estimado (Tang 2015, 0–3)", nomes[g], DICAS["tang"]))
    elif a.get("tipo") == TIPO_FERRO:
        lic, r2, r15, baco = (_valor(a, k) for k in ("lic", "r2_mediana", "r2_15", "baco_r2"))
        if isinstance(lic, (int, float)):
            qual = _valor(a, "lic_formula")
            out.append(("Ferro estimado (LIC)", f"{float(lic):.2f}".replace(".", ",") + " mg Fe/g — "
                        + grau_do_ferro(float(lic)) + (f" ({qual})" if qual else ""), DICAS["lic"]))
            lw, lh, campo = (_valor(a, k) for k in ("lic_wood", "lic_hankins", "campo_t"))
            partes = [f"{nome} {float(v):.2f}".replace(".", ",") for nome, v in (("Wood", lw), ("Hankins", lh))
                      if isinstance(v, (int, float))]
            if len(partes) == 2:
                out.append(("LIC pelas duas fórmulas", " · ".join(partes) + " mg Fe/g"
                            + (f" ({campo})" if campo else ""), DICAS["lic"]))
        if isinstance(r2, (int, float)):
            txt = f"fígado {float(r2):.0f} s⁻¹"
            if isinstance(r15, (int, float)):
                txt += f" ({float(r15):.0f} a 1,5 T)"
            if isinstance(baco, (int, float)):
                txt += f" · baço {float(baco):.0f} s⁻¹"
            out.append(("R2*", txt, DICAS["r2"]))
    elif a.get("tipo") == TIPO_RIGIDEZ:
        from ipe.ai import elastografia_rm as EL
        v = _valor(a, "kpa_media")
        if isinstance(v, (int, float)):
            out.append(("Rigidez (2D, 60 Hz)", f"{float(v):.2f}".replace(".", ",") + " kPa — " + EL.faixa(float(v)),
                        DICAS["rigidez"]))
    return out


def lic_wood(r2: float, campo: float | None) -> float | None:
    """LIC (mg Fe/g) pela calibração de Wood: R2* a 1,5 T (a 3 T, ÷ ALAM_FATOR antes). None se o campo não serve."""
    r15, _como = r2_para_15t(r2, campo)
    return None if r15 is None else round(WOOD_A * r15 + WOOD_B, 2)


def lic_hankins(r2: float, campo: float | None) -> float | None:
    """LIC (mg Fe/g) pela calibração de Hankins, no R2* do aparelho (1,5 T ou 3 T); None se o campo não é 1,5 nem 3 T.
    Não vai abaixo de zero (o intercepto é negativo: R2* baixo daria LIC negativo)."""
    if campo is None or not (abs(campo - 1.5) < 0.2 or abs(campo - 3.0) < 0.3):
        return None
    return round(max(HANKINS_A * r2 + HANKINS_B, 0.0), 2)


def formula_do_ferro(campo: float | None, escolha: float | int | None = 0) -> str:
    """"wood" ou "hankins": 0 = pelo campo (1,5 T Wood, 3 T Hankins); 1 = Wood; 2 = Hankins."""
    e = int(escolha or 0)
    if e == 1:
        return "wood"
    if e == 2:
        return "hankins"
    return "hankins" if campo is not None and abs(campo - 3.0) < 0.3 else "wood"


def r2_para_15t(r2: float, campo: float | None) -> tuple[float | None, str]:
    """(R2* equivalente a 1,5 T, ou None; de onde veio). 1,5 T: o próprio; 3 T: ÷ ALAM_FATOR."""
    if campo is None:
        return None, "sem a intensidade do campo no arquivo"
    if abs(campo - 1.5) < 0.2:
        return r2, "1,5 T"
    if abs(campo - 3.0) < 0.3:
        return r2 / ALAM_FATOR, "3 T"
    return None, f"campo de {campo:g} T".replace(".", ",")


#: 0.100.86: troca água-gordura do Dixon — a fração vira 100 − a verdadeira (num exame do acervo, 10% no fígado
#: e 92–98% nos cortes da cúpula). Fígado com mais de 60% de gordura é raro; voxels acima disso, quando o resto do
#: fígado está bem abaixo, saem da conta (com aviso).
TROCA_LIMIAR = 60.0
#: R2* (1,5 T) a partir do qual o aviso sobre o PDFF aparece (T2* ≈ 2,5 ms)
R2_ALTO = 400.0
TROCA_RESTO = 35.0


def sem_troca(v: np.ndarray, forcar: bool = False) -> tuple[np.ndarray, float]:
    """(valores sem os da troca água-gordura, fração tirada)."""
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    if not len(v):
        return v, 0.0
    alto = v > TROCA_LIMIAR
    frac = float(alto.mean())
    if alto.all():
        return v, 0.0
    if forcar or (0.02 <= frac <= 0.5 and float(np.median(v[~alto])) < TROCA_RESTO):
        return v[~alto], (frac if not forcar else 0.0)
    return v, 0.0


def _stats(v: np.ndarray) -> dict:
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    if not len(v):
        return {}
    return {"mediana": float(np.median(v)), "media": float(v.mean()), "p25": float(np.percentile(v, 25)),
            "p75": float(np.percentile(v, 75)), "n": int(len(v))}


# ------------------------------------------------------------------ a conta
@dataclass
class Resultado:
    gordura: dict = field(default_factory=dict)
    ferro: dict = field(default_factory=dict)
    dixon: dict = field(default_factory=dict)
    centro: list | None = None
    avisos_gordura: list = field(default_factory=list)
    avisos_ferro: list = field(default_factory=list)
    avisos_dixon: list = field(default_factory=list)
    elegibilidade: str = ""
    campo: float | None = None
    versao: str = ""
    series_uid: str = ""
    series_mapas: dict = field(default_factory=dict)
    mascaras: dict = field(default_factory=dict)
    rigidez: dict = field(default_factory=dict)
    avisos_rigidez: list = field(default_factory=list)
    #: [(RGB, caminho de uma imagem do elastograma, título)] — a conferência da ROI, gravada como captura
    rigidez_previas: list = field(default_factory=list)


def _volume(t, frames):
    from ipe.imaging.volume import build_volume
    return build_volume(frames, t.cache)


def _frames(t, series_uid):
    from ipe.imaging.series import build_frames
    return build_frames(t.repo.instances_for_series(series_uid), series_uid)


def calcular(t, rotulos: dict, settings=None) -> Resultado:
    from ipe.ai import cefalometria as CF
    vol = t.vol
    res = Resultado(versao=getattr(t, "versao", ""), series_uid=t.series_uid)
    ms = CF.Mascaras(vol, rotulos)
    figado, baco = ms.get("liver"), ms.get("spleen")
    res.elegibilidade = (f"RM, fígado achado na série “{t.descricao_serie or t.series_uid[-8:]}” "
                         f"({vol.data.shape[0]} cortes)")
    ds0 = _cabecalho(t.repo, t.series_uid)
    try:
        res.campo = float(ds0.get("MagneticFieldStrength")) if ds0 is not None else None
    except (TypeError, ValueError):
        res.campo = None
    if figado is None:
        res.avisos_gordura.append("a IA não achou o fígado nesta série")
        return res
    kk, jj, ii = np.argwhere(figado).mean(axis=0)
    res.centro = [float(x) for x in vol.voxel_to_patient(ii, jj, kk)]
    res.mascaras = {"liver": figado}
    if baco is not None:
        res.mascaras["spleen"] = baco
    segs = {SEGMENTOS[n]: ms.get(n) for n in SEGMENTOS if ms.get(n) is not None}
    for nome, m in segs.items():
        res.mascaras[nome] = m
    mapas = mapas_do_exame(t.repo, t.study_uid)
    res.series_mapas = dict(mapas)
    # ---------------- gordura
    if "ff" in mapas:
        try:
            vff = _volume(t, _frames(t, mapas["ff"]))
            dados = np.asarray(vff.data, float)
            escala = 1.0
            if float(np.percentile(dados, 99.5)) > 300:          # 0–1000 (por mil): Siemens/Philips
                escala = 0.1
                res.avisos_gordura.append("mapa em 0–1000: lido como décimos de porcento")
            m = _ero2(_amostrar(vol, figado, vff), 1)
            if m.sum() < 20:
                m = _amostrar(vol, figado, vff)
            valores, trocados = sem_troca(dados[m] * escala)
            st = _stats(valores)
            if trocados:
                res.avisos_gordura.append(
                    f"{trocados:.0%} dos voxels do fígado com fração acima de {TROCA_LIMIAR:g}% e o resto bem abaixo: "
                    "parece troca água-gordura do Dixon (comum na cúpula, perto do pulmão, e com muito ferro) — "
                    "ficaram fora da conta; confira o mapa")
            if st:
                res.gordura = {
                    "pdff_mediana": AC.numero(round(st["mediana"], 1), "%", "PDFF (mediana)"),
                    "pdff_media": AC.numero(round(st["media"], 1), "%", "PDFF (média)"),
                    "pdff_p25": AC.numero(round(st["p25"], 1), "%", "PDFF p25"),
                    "pdff_p75": AC.numero(round(st["p75"], 1), "%", "PDFF p75"),
                    "voxels": AC.numero(st["n"], "", "Voxels medidos"),
                }
                por_seg = []
                for nome, mk in segs.items():
                    ms_ = _ero2(_amostrar(vol, mk, vff), 1)
                    s2 = _stats(sem_troca(dados[ms_] * escala, trocados > 0)[0]) if ms_.sum() >= 5 else {}
                    if s2:
                        por_seg.append(f"{nome} {s2['mediana']:.1f}".replace(".", ","))
                res.gordura["classificacao"] = AC.numero(classificar_gordura(st["mediana"]), "",
                                                         "Classificação sugerida")
                if por_seg:
                    res.gordura["pdff_segmentos"] = AC.numero(" · ".join(por_seg), "%", "PDFF por segmento")
                res.avisos_gordura.append(f"referência: {PDFF_REF} — texto de referência, não diagnóstico")
        except Exception as e:  # noqa: BLE001
            log.exception("PDFF")
            res.avisos_gordura.append(f"não deu para ler o mapa de gordura: {e}")
    # ---------------- ferro
    chave_r = "r2" if "r2" in mapas else ("t2" if "t2" in mapas else "")
    if chave_r:
        try:
            vr = _volume(t, _frames(t, mapas[chave_r]))
            dados = np.asarray(vr.data, float)
            if chave_r == "t2":
                with np.errstate(divide="ignore"):
                    dados = np.where(dados > 0, 1000.0 / dados, np.nan)
                res.avisos_ferro.append("mapa de T2* convertido: R2* = 1000 / T2*")
            m = _ero2(_amostrar(vol, figado, vr), 1)
            if m.sum() < 20:
                m = _amostrar(vol, figado, vr)
            st = _stats(dados[m])
            if st:
                r2 = st["mediana"]
                res.ferro = {
                    "r2_mediana": AC.numero(round(r2, 1), "s⁻¹", "R2* (mediana)"),
                    "t2_ms": AC.numero(round(1000.0 / r2, 1) if r2 > 0 else None, "ms", "T2*"),
                    "r2_p25": AC.numero(round(st["p25"], 1), "s⁻¹", "R2* p25"),
                    "r2_p75": AC.numero(round(st["p75"], 1), "s⁻¹", "R2* p75"),
                }
                r15, como = r2_para_15t(r2, res.campo)
                lw, lh = lic_wood(r2, res.campo), lic_hankins(r2, res.campo)
                qual = formula_do_ferro(res.campo, config(settings, CHAVE_FERRO_FORMULA))
                lic = lh if qual == "hankins" else lw
                if lic is None:           # a fórmula pedida não serve a este campo: usa a outra
                    lic, qual = (lw, "wood") if lw is not None else (lh, "hankins")
                if res.campo is not None:
                    res.ferro["campo_t"] = AC.numero(f"{res.campo:g} T".replace(".", ","), "",
                                                     "Campo do aparelho (DICOM)")
                if lic is not None:
                    if como == "3 T":
                        res.ferro["r2_15"] = AC.numero(round(r15, 1), "s⁻¹", "R2* equivalente a 1,5 T")
                    if lw is not None:
                        res.ferro["lic_wood"] = AC.numero(lw, "mg Fe/g", "LIC — Wood (2005)")
                    if lh is not None:
                        res.ferro["lic_hankins"] = AC.numero(lh, "mg Fe/g", "LIC — Hankins (2009)")
                    res.ferro["lic_formula"] = AC.numero("Hankins" if qual == "hankins" else "Wood", "",
                                                         "Fórmula do LIC principal")
                    res.ferro["lic"] = AC.numero(lic, "mg Fe/g", "Ferro estimado (LIC)")
                    res.ferro["lic_grau"] = AC.numero(grau_do_ferro(lic), "", "Faixa do LIC")
                    res.ferro["classificacao"] = AC.numero(classificar_ferro(lic), "", "Classificação sugerida")
                    if como == "3 T":
                        res.avisos_ferro.append("exame a 3 T: Wood com o R2* ÷ 2,05 (equivalente a 1,5 T, Alam et al., "
                                                "JCMR 2016); Hankins no R2* do aparelho")
                    if qual == "hankins":
                        res.avisos_ferro.append("ferro (LIC) pela calibração de Hankins et al. (Blood 2009): "
                                                "LIC = 0,02802 · R2* − 0,45485 mg Fe/g de peso seco, no R2* do aparelho")
                    else:
                        res.avisos_ferro.append("ferro (LIC) pela calibração de Wood et al. (Blood 2005): "
                                                "LIC = 0,0254 · R2* (1,5 T) + 0,202 mg Fe/g de peso seco")
                    res.avisos_ferro.append("estimativa, não diagnóstico; referência: " + LIC_REF)
                else:
                    res.avisos_ferro.append(f"sem ferro estimado (LIC): {como} — as calibrações valem a 1,5 T e a 3 T")
                if r15 is not None and r15 >= R2_ALTO and res.gordura:
                    res.avisos_gordura.append(f"R2* alto ({r2:.0f} s⁻¹): com muito ferro o sinal cai antes das ecos do "
                                              "Dixon e o PDFF fica menos confiável (ruído e troca água-gordura)")
                if baco is not None:
                    mb = _ero2(_amostrar(vol, baco, vr), 1)
                    sb = _stats(dados[mb]) if mb.sum() >= 5 else {}
                    if sb:
                        res.ferro["baco_r2"] = AC.numero(round(sb["mediana"], 1), "s⁻¹", "R2* do baço")
        except Exception as e:  # noqa: BLE001
            log.exception("R2*")
            res.avisos_ferro.append(f"não deu para ler o mapa de R2*: {e}")
    # ---------------- dupla eco
    try:
        par = dupla_eco(t.repo, t.study_uid)
    except Exception:  # noqa: BLE001
        log.exception("dupla eco")
        par = None
    if par is not None:
        try:
            f_ff, f_ef, desc = par
            vff_, vef_ = _volume(t, f_ff), _volume(t, f_ef)
            m = _ero2(_amostrar(vol, figado, vef_), 1)
            if m.sum() >= 20 and vff_.data.shape == vef_.data.shape:
                ef = float(np.asarray(vef_.data, float)[m].mean())
                fo = float(np.asarray(vff_.data, float)[m].mean())
                fs = (ef - fo) / (2 * ef) * 100.0 if ef > 0 else None
                res.dixon = {
                    "ff_sinal": AC.numero(round(fs, 1) if fs is not None else None, "%",
                                          "Fração de sinal de gordura (dupla eco)"),
                    "ef": AC.numero(round(ef, 0), "", "Sinal em fase"),
                    "ff": AC.numero(round(fo, 0), "", "Sinal fora de fase"),
                    "razao_ef_ff": AC.numero(round(ef / fo, 2) if fo > 0 else None, "", "Em fase / fora de fase"),
                }
                res.avisos_dixon.append(f"da série {desc}: fração de sinal, não PDFF — não corrige T1 nem T2*")
                if fs is not None and fs < 0:
                    res.avisos_dixon.append("em fase com sinal menor que fora de fase: sugere ferro (e o ferro "
                                            "esconde a gordura nesta conta)")
        except Exception as e:  # noqa: BLE001
            log.exception("dupla eco")
            res.avisos_dixon.append(f"não deu para ler a dupla eco: {e}")
    # ---------------- rigidez (elastografia), 0.100.94
    try:
        _rigidez(t, vol, figado, res)
    except Exception as e:  # noqa: BLE001
        log.exception("elastografia")
        res.avisos_rigidez.append(f"não deu para ler a elastografia: {e}")
    if not (res.gordura or res.ferro or res.dixon or res.rigidez):
        res.avisos_gordura.append("o exame não tem mapa de fração de gordura, mapa de R2*/T2*, dupla eco em "
                                  "fase / fora de fase nem elastografia")
    return res


def _magnitude_da_elastografia(t, series_uid: str, v_el) -> np.ndarray | None:
    """A magnitude da aquisição de elastografia na grade do elastograma: a média das imagens ≥ 0 (as de fase vão de
    −π a π) de cada posição, casada pelo corte mais perto."""
    import pydicom
    if not series_uid:
        return None
    por_pos: dict[float, list] = {}
    normal = np.asarray(v_el.slice_vec, float)
    normal = normal / (np.linalg.norm(normal) or 1.0)
    for i in t.repo.instances_for_series(series_uid):
        try:
            ds = pydicom.dcmread(i["path"], force=True)
            a = ds.pixel_array.astype(float)
            if a.min() < 0 or a.shape != v_el.data.shape[1:]:
                continue
            pos = float(np.dot(np.asarray(ds.ImagePositionPatient, float), normal))
        except Exception:  # noqa: BLE001
            continue
        por_pos.setdefault(round(pos, 1), []).append(a)
    if not por_pos:
        return None
    chaves = np.array(sorted(por_pos))
    out = np.zeros(v_el.data.shape, float)
    for k in range(v_el.data.shape[0]):
        p = float(np.dot(np.asarray(v_el.voxel_to_patient(0, 0, k), float), normal))
        j = int(np.argmin(np.abs(chaves - p)))
        if abs(chaves[j] - p) < max(1.0, v_el.dz / 2):
            out[k] = np.mean(por_pos[float(chaves[j])], axis=0)
    return out


def _rigidez(t, vol, figado, res: Resultado) -> None:
    """Rigidez hepática da elastografia por RM, com a máscara do fígado desta mesma conta (`ai.elastografia_rm`)."""
    from ipe.ai import elastografia_rm as EL
    aqs = EL.aquisicoes(t.repo, t.study_uid, _cabecalho)
    if not aqs:
        return
    medidas = []
    for aq in aqs:
        vols = []
        for uid in aq["elastogramas"]:
            try:
                vols.append((uid, _volume(t, _frames(t, uid))))
            except Exception:  # noqa: BLE001
                log.warning("elastograma %s", uid, exc_info=True)
        vols = [(u, v) for u, v in vols if v.data.shape == vols[0][1].data.shape] if vols else []
        if not vols:
            continue
        # o mascarado (confiança) é o que tem mais zeros onde o outro tem valor; o inteiro, o outro
        if len(vols) >= 2:
            a, b = np.asarray(vols[0][1].data, float), np.asarray(vols[1][1].data, float)
            if ((a <= 0) & (b > 0)).sum() >= ((b <= 0) & (a > 0)).sum():
                masc, inteiro = vols[0], vols[1]
            else:
                masc, inteiro = vols[1], vols[0]
            dados_int = np.asarray(inteiro[1].data, float)
        else:
            masc, dados_int = vols[0], None
            res.avisos_rigidez.append("só um elastograma: a confiança sai dos zeros dele")
        v_el = masc[1]
        dados_m = np.asarray(v_el.data, float)
        valido = EL.confianca(dados_m, dados_int)
        rig = dados_int if dados_int is not None else dados_m
        fig = _amostrar(vol, figado, v_el)
        mag = _magnitude_da_elastografia(t, aq.get("origem"), v_el)
        m = EL.medir(rig, valido, fig, float(v_el.dx), mag)
        m["descricao"] = aq.get("descricao") or "elastografia"
        m["caminho"] = v_el.source_path
        m["_vol"] = (rig, valido, fig)
        medidas.append(m)
    boas = [m for m in medidas if m.get("cortes")]
    if not boas:
        res.avisos_rigidez.append("na elastografia, nenhum corte com fígado suficiente dentro da área de confiança")
        return
    # 0.100.176 (pedido dele: "tem como calcular em ambas? Não tenho um padrão"): cada aquisição sai com todos os
    # números (média, mediana, p25–p75, área, cortes, confiança, faixa), lado a lado, nas chaves aq1_…, aq2_…, na
    # ordem das séries. As chaves sem prefixo (kpa_media…) continuam valendo para a classificação, as tabelas e o
    # resumo, e são as da aquisição com mais fígado medível — está dito no rótulo de cada uma.
    ordem = list(boas)
    m = max(boas, key=lambda x: x["area_cm2"])
    duas = len(boas) > 1
    sufixo = f" — {m['descricao']}" if duas else ""
    res.rigidez = {
        "kpa_media": AC.numero(m["kpa_media"], "kPa", "Rigidez (média ponderada pela área)" + sufixo),
        "kpa_mediana": AC.numero(m["kpa_mediana"], "kPa", "Rigidez (mediana)" + sufixo),
        "kpa_p25": AC.numero(m["kpa_p25"], "kPa", "Rigidez p25" + sufixo),
        "kpa_p75": AC.numero(m["kpa_p75"], "kPa", "Rigidez p75" + sufixo),
        "area_cm2": AC.numero(m["area_cm2"], "cm²", "Área medida (soma dos cortes)" + sufixo),
        "cortes": AC.numero(m["cortes"], "", "Cortes com ROI" + sufixo),
        "fracao_confiavel": AC.numero(round(100 * m["fracao_confiavel"]), "%", "Fígado dentro da confiança" + sufixo),
        "heterogeneidade": AC.numero("heterogênea" if m.get("heterogeneo") else "homogênea", "",
                                     f"Heterogeneidade (CV entre cortes {m['cv_cortes']:.2f}; IQR/mediana "
                                     f"{m['iqr_rel']:.2f})".replace(".", ",")),
        "faixa": AC.numero(EL.faixa(m["kpa_media"]), "", "Faixa de referência" + sufixo),
        "classificacao": AC.numero(EL.classificar(m["kpa_media"]), "", "Classificação sugerida" + sufixo),
    }
    if duas:
        res.rigidez["aquisicoes"] = AC.numero(len(ordem), "", "Aquisições medidas (cada uma com os seus números)")
        for n, o in enumerate(ordem, 1):
            d = o["descricao"]
            res.rigidez.update({
                f"aq{n}_nome": AC.numero(d, "", f"Aquisição {n}"),
                f"aq{n}_kpa_media": AC.numero(o["kpa_media"], "kPa", f"{d}: rigidez média"),
                f"aq{n}_kpa_mediana": AC.numero(o["kpa_mediana"], "kPa", f"{d}: mediana"),
                f"aq{n}_kpa_p25": AC.numero(o["kpa_p25"], "kPa", f"{d}: p25"),
                f"aq{n}_kpa_p75": AC.numero(o["kpa_p75"], "kPa", f"{d}: p75"),
                f"aq{n}_area_cm2": AC.numero(o["area_cm2"], "cm²", f"{d}: área medida"),
                f"aq{n}_cortes": AC.numero(o["cortes"], "", f"{d}: cortes com ROI"),
                f"aq{n}_fracao_confiavel": AC.numero(round(100 * o["fracao_confiavel"]), "%",
                                                     f"{d}: fígado dentro da confiança"),
                f"aq{n}_faixa": AC.numero(EL.faixa(o["kpa_media"]), "", f"{d}: faixa de referência"),
            })
        dif = abs(ordem[0]["kpa_media"] - ordem[1]["kpa_media"])
        res.avisos_rigidez.append(
            "as duas aquisições foram medidas, cada uma com os seus números ("
            + "; ".join(f"{o['descricao']}: {o['kpa_media']:.2f} kPa".replace(".", ",") for o in ordem)
            + f"; diferença {dif:.2f} kPa)".replace(".", ",") + f"; a classificação usa a de mais fígado medível "
            f"({m['descricao']})")
    for o in ordem:
        res.avisos_rigidez.append(f"{o['descricao']}: média de cada corte "
                                  + ", ".join(f"{c['kpa_media']:.1f}".replace(".", ",") for c in o["por_corte"])
                                  + " kPa")
        if o["fracao_confiavel"] < EL.CONFIANCA_MINIMA:
            res.avisos_rigidez.append(f"{o['descricao']}: só {o['fracao_confiavel']:.0%} do fígado ficou dentro da "
                                      "área de confiança — onda fraca ou movimento, confira")
        if o.get("heterogeneo"):
            res.avisos_rigidez.append(f"{o['descricao']}: rigidez heterogênea entre cortes ou dentro do fígado — a ROI "
                                      "pequena à mão pode dar outro número; a média ponderada usa todo o fígado medível")
    res.avisos_rigidez.append("ROI automática: fígado do TotalSegmentator a ≥ 5 mm da borda, dentro da confiança do "
                              "aparelho, sem os vasos grandes; referência: " + EL.REF + " — texto de referência, não "
                              "diagnóstico")
    for o in boas:
        rig, valido, fig = o.pop("_vol")
        try:
            res.rigidez_previas.append((EL.imagem_de_conferencia(rig, valido, fig, o["roi"], o, o["descricao"]),
                                        o["caminho"], o["descricao"]))
        except Exception:  # noqa: BLE001
            log.exception("imagem de conferência da elastografia")


def itens_para_o_banco(res: Resultado, t, versao: str) -> list[dict]:
    base = {"series_uid": t.series_uid, "modelo": MODELO, "versao": versao or res.versao, "posicao": res.centro,
            "local": "fígado"}
    out = []
    for rot, tipo, nums, avisos in (("PDFF", TIPO_GORDURA, res.gordura, res.avisos_gordura),
                                    ("R2*", TIPO_FERRO, res.ferro, res.avisos_ferro),
                                    ("Dixon", TIPO_DIXON, res.dixon, res.avisos_dixon),
                                    ("MRE", TIPO_RIGIDEZ, res.rigidez, res.avisos_rigidez)):
        if nums:
            out.append({**base, "rotulo": rot, "tipo": tipo, "numeros": nums,
                        "elegibilidade": res.elegibilidade + (". Atenção: " + "; ".join(avisos) if avisos else "")})
    return out


def gravar(t, res: Resultado, versao: str, db, storage_root, repo=None, settings=None) -> dict:
    import shutil
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

    from ipe.ai import cefalometria as CF
    from ipe.ai.totalseg_saida import _caminho_do_sop
    from ipe.db.repository import Repository
    from ipe.imaging.seg_writer import build_seg
    from ipe.importer.scanner import Importer
    repo = repo or Repository(db)
    for se in repo.series_for_study(t.study_uid):
        if (se.description or "") == DESC_SEG:
            try:
                repo.delete_series(se.series_uid, Path(storage_root))
            except Exception:  # noqa: BLE001
                log.exception("trocar a SEG do fígado na RM anterior")
    out = {"series": [], "ferramenta": FERRAMENTA}
    cores = {"liver": (170, 90, 60), "spleen": (140, 80, 200)}
    nomes = {"liver": "Fígado", "spleen": "Baço"}
    segs = []
    for nome, mk in res.mascaras.items():
        if mk is None or not mk.any():
            continue
        fat, off = CF._recorte(mk)
        cor = cores.get(nome, (230, 200, 90))
        segs.append((SimpleNamespace(mask=mk[fat], offset=off), nomes.get(nome, f"Segmento {nome}"), cor))
    if segs:
        vol = t.vol
        ds = build_seg(vol, segs, vol.source_path, frames=t.frames, series_number=SERIE_SEG, description=DESC_SEG,
                       algoritmo=("AUTOMATIC", f"TotalSegmentator {versao} total_mr".strip()), anatomia=True)
        tmp = Path(tempfile.mkdtemp(prefix="dv_figrm_"))
        try:
            ds.save_as(tmp / "seg.dcm", enforce_file_format=True)
            r = Importer(db, Path(storage_root), copy_to_storage=True, origin="import").import_paths([tmp])
            out["series"] += sorted(getattr(r, "new_series", None) or [])
            out["seg_sop"] = str(ds.SOPInstanceUID)
            out["seg_path"] = _caminho_do_sop(db, t.study_uid, out["seg_sop"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if res.rigidez_previas:
        from ipe.imaging.derived import save_secondary_capture
        for se in repo.series_for_study(t.study_uid):
            if (se.description or "").startswith(DESC_RIGIDEZ):
                try:
                    repo.delete_series(se.series_uid, Path(storage_root))
                except Exception:  # noqa: BLE001
                    log.exception("trocar a conferência da elastografia anterior")
        for n, (rgb, caminho, desc) in enumerate(res.rigidez_previas):
            try:
                uid, _sops = save_secondary_capture(rgb, caminho, db, Path(storage_root),
                                                    description=f"{DESC_RIGIDEZ} ({desc})"[:64],
                                                    series_number=SERIE_RIGIDEZ + n,
                                                    parametros="ROI automática da rigidez hepática")
                out["series"].append(uid)
            except Exception:  # noqa: BLE001
                log.exception("gravar a conferência da elastografia")
    out["achados"] = repo.gravar_achados(t.study_uid, FERRAMENTA, itens_para_o_banco(res, t, versao))
    try:                                   # 0.100.102: o resumo em imagem (OT), como o da mamografia
        from ipe.ai import figado_resumo as FR
        uid = FR.gravar(repo, db, storage_root, t.study_uid)
        if uid:
            out["series"].append(uid)
    except Exception:  # noqa: BLE001
        log.exception("gravar o resumo do fígado")
    return out


def resumo(res: Resultado) -> str:
    partes = []
    if res.gordura:
        partes.append(f"PDFF {AC._fmt(res.gordura['pdff_mediana'])}")
    if res.ferro:
        partes.append(f"R2* {AC._fmt(res.ferro['r2_mediana'])}"
                      + (f" (ferro ≈ {AC._fmt(res.ferro['lic'])})" if "lic" in res.ferro else ""))
    if res.dixon and res.dixon["ff_sinal"]["v"] is not None:
        partes.append(f"fração de sinal (dupla eco) {AC._fmt(res.dixon['ff_sinal'])}")
    if res.rigidez:
        if "aq1_kpa_media" in res.rigidez:
            k, aq = 1, []
            while f"aq{k}_kpa_media" in res.rigidez:
                aq.append(f"{res.rigidez[f'aq{k}_nome']['v']} {AC._fmt(res.rigidez[f'aq{k}_kpa_media'])}")
                k += 1
            partes.append("rigidez " + " · ".join(aq))
        else:
            partes.append(f"rigidez {AC._fmt(res.rigidez['kpa_media'])}")
    return "; ".join(partes) or "nada medido"


def n_itens(res: Resultado) -> int:
    return int(bool(res.gordura)) + int(bool(res.ferro)) + int(bool(res.dixon)) + int(bool(res.rigidez))


def mensagem(res: Resultado, minutos: float) -> str:
    msg = (f"Fígado na RM pronto em {minutos:.1f} min — {resumo(res)}. Os números estão em Aplicações ▸ Achados "
           f"de IA, para conferir antes do laudo; a máscara do fígado está na série “{DESC_SEG}”.")
    avisos = res.avisos_gordura + res.avisos_ferro + res.avisos_dixon + res.avisos_rigidez
    if avisos:
        msg += "\n\nConfira: " + "; ".join(avisos) + "."
    if res.rigidez:                                          # 0.100.184: a rigidez ainda não foi validada
        from ipe.ai import validacao as VAL
        from ipe.core.i18n import tr
        msg += "\n\n" + tr("Rigidez (elastografia): ainda não validada.")
    return msg


def frase(a: dict) -> str:
    n = AC.numeros_validos(a)

    def v(k, casas=1):
        x = (n.get(k) or {}).get("v")
        if x is None:
            return None
        return f"{float(x):.{casas}f}".replace(".", ",") if isinstance(x, (int, float)) else str(x)
    if a.get("tipo") == TIPO_GORDURA:
        txt = f"Fração de gordura hepática (PDFF) mediana de {v('pdff_mediana')}%"
        if v("pdff_p25") and v("pdff_p75"):
            txt += f" (intervalo interquartil {v('pdff_p25')}–{v('pdff_p75')}%)"
        cl = resultado_do_achado(a)
        if cl:                                   # 0.100.87: a classificação (a sugerida ou a corrigida)
            txt += f" — {cl[0].lower() + cl[1:]}"
        return txt + "."
    if a.get("tipo") == TIPO_FERRO:
        txt = f"R2* hepático mediano de {v('r2_mediana', 0)} s⁻¹ (T2* {v('t2_ms')} ms)"
        if v("r2_15", 0):
            txt += f", equivalente a {v('r2_15', 0)} s⁻¹ a 1,5 T"
        if v("lic", 2):
            txt += f", concentração de ferro estimada em {v('lic', 2)} mg Fe/g"
            if v("lic_grau"):
                txt += f" ({v('lic_grau')})"
        if v("baco_r2", 0):
            txt += f"; R2* do baço {v('baco_r2', 0)} s⁻¹"
        return txt + "."
    if a.get("tipo") == TIPO_RIGIDEZ:
        if v("aq1_kpa_media", 2) and v("aq2_kpa_media", 2):        # 0.100.176: as duas aquisições, lado a lado
            partes = []
            k = 1
            while v(f"aq{k}_kpa_media", 2):
                partes.append(f"{v(f'aq{k}_kpa_media', 2)} kPa na {v(f'aq{k}_nome')} (mediana "
                              f"{v(f'aq{k}_kpa_mediana', 2)} kPa; {v(f'aq{k}_cortes', 0)} cortes, "
                              f"{v(f'aq{k}_area_cm2', 0)} cm² de fígado medível)")
                k += 1
            txt = "Rigidez hepática média na elastografia por RM de " + " e de ".join(partes)
        else:
            txt = (f"Rigidez hepática média na elastografia por RM de {v('kpa_media', 2)} kPa (mediana "
                   f"{v('kpa_mediana', 2)} kPa; {v('cortes', 0)} cortes, {v('area_cm2', 0)} cm² de fígado medível)")
        cl = resultado_do_achado(a)
        if cl:
            txt += f" — {cl[0].lower() + cl[1:]}"
        return txt + "."
    return (f"Fração de sinal de gordura hepática na dupla eco (em fase / fora de fase) de {v('ff_sinal')}%, "
            "sem correção de T2*.")
