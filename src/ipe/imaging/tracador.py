"""O traçador do PET (0.100.192): confirmado pelo médico, pelo cabeçalho, pela descrição ou pela imagem.

O nome do radiofármaco (0018,0031) é **opcional** no DICOM (tipo 3, dentro da Radiopharmaceutical Information
Sequence) e muitos aparelhos não o preenchem — ou deixam o de um protocolo reaproveitado. O radionuclídeo (tipo 2)
costuma vir, mas não basta: Ga-68 é PSMA-11 ou DOTATOC; F-18 é FDG, PSMA, NOTA-octreotida, FES ou florbetabeno.

A ordem de confiança:
1. **confirmado** pelo médico (janela PET ou antes de rodar a carga tumoral) — fica guardado no exame;
2. **cabeçalho** (nome ou código do radiofármaco);
3. **descrição** do exame e da série ("PET COM PSMA", "PET-CT FDG");
4. **biodistribuição** na imagem, pelos órgãos da TC: cérebro muito acima do fígado = FDG; baço muito acima do fígado
   = análogo de somatostatina (DOTA); parótidas e submandibulares muito acima do fígado = PSMA.

Sem confirmação, quando a imagem é clara e discorda do cabeçalho ou da descrição, vale a imagem — com aviso em
destaque ("traçador a conferir"); o radionuclídeo serve de conferência (F-18 não é DOTATOC; Ga-68 não é FDG).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import numpy as np

log = logging.getLogger(__name__)

NOMES = {"fdg": "FDG", "psma": "PSMA", "psma1007": "PSMA-1007 (¹⁸F)",
         "sstr": "análogo de somatostatina (DOTA)", "fes": "FES (estradiol)", "amiloide": "amiloide",
         "outro": "outro traçador"}
CURTOS = {"fdg": "FDG", "psma": "PSMA", "psma1007": "PSMA-1007", "sstr": "DOTA (SSTR)", "fes": "FES",
          "amiloide": "Amiloide", "outro": "Outro traçador"}
#: na janela: "psma" é o PSMA-11, o DCFPyL e os outros de excreção urinária; o PSMA-1007 (¹⁸F) tem excreção
#: hepatobiliar e fundo alto no fígado — limiar próprio na carga tumoral (0.100.193)
ORDEM = ("fdg", "psma", "psma1007", "sstr", "fes", "amiloide", "outro")
PADROES = (
    ("psma1007", r"PSMA.?1007|RADELUMIN"),
    ("psma", r"PSMA|\bPYL|DCFPYL|GOZETOTID|PIFLUFOLASTAT|ILUCCIX|LOCAMETZ|POSLUMA|FLOTUFOLASTAT"),
    ("sstr", r"DOTA|TATE\b|TOC\b|NOC\b|SSTR|SOMATOST|NETSPOT|DETECTNET|EDOTREOTID|OCTREO"),
    ("fes", r"\bFES\b|FLUOROESTRAD|FLUOESTRAD|ESTRADIOL|CERIANNA"),
    ("amiloide", r"FLORBETAB|FLORBETAP|FLUTEMET|AMYVID|NEURACEQ|VIZAMYL|AMILOID|AMYLOID|\bPIB\b"),
    ("fdg", r"FDG|FLUORODEOX|FLUDEOX|DEOXYGLUC|GLICOSE|GLUCOSE"),
)
#: o radionuclídeo que cada traçador pode ter (vazio = qualquer)
NUCLIDEOS = {"fdg": {"F18"}, "fes": {"F18"}, "amiloide": {"F18", "C11"}, "psma": {"F18", "GA68"}, "psma1007": {"F18"},
             "sstr": {"GA68", "F18", "CU64"}}
FONTES = {"confirmado": "confirmado no exame", "cabecalho": "cabeçalho do PET", "descricao": "descrição do exame",
          "imagem": "biodistribuição na imagem", "padrao": "sem informação (contas de FDG)"}


def _sem_acento(s) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(s or "")) if unicodedata.category(c) != "Mn").upper()


def _virgula(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def do_texto(texto: str) -> str:
    t = _sem_acento(texto)
    for nome, pad in PADROES:
        if re.search(pad, t):
            return nome
    return ""


def textos_do_radiofarmaco(ds) -> list[str]:
    out = []
    try:
        for it in ds.get("RadiopharmaceuticalInformationSequence", []) or []:
            out.append(str(it.get("Radiopharmaceutical", "") or ""))
            for c in it.get("RadiopharmaceuticalCodeSequence", []) or []:
                out.append(str(c.get("CodeMeaning", "") or ""))
    except Exception:  # noqa: BLE001
        log.debug("radiofármaco do cabeçalho", exc_info=True)
    return [x for x in out if x.strip()]


def do_cabecalho(ds) -> str:
    """Só pelo radiofármaco (nome ou código) — o que o aparelho diz que injetou."""
    return do_texto(" ".join(textos_do_radiofarmaco(ds)))


def da_descricao(ds, descricao_exame: str = "") -> str:
    return do_texto(" ".join([str(ds.get("StudyDescription", "") or ""), str(ds.get("SeriesDescription", "") or ""),
                              descricao_exame or ""]))


def radionuclideo(ds) -> str:
    """"F18", "GA68", "C11", "CU64" ou "" — pelo código, pelo texto ou pela meia-vida."""
    textos, meia = [], None
    try:
        for it in ds.get("RadiopharmaceuticalInformationSequence", []) or []:
            for c in it.get("RadionuclideCodeSequence", []) or []:
                textos += [str(c.get("CodeMeaning", "") or ""), str(c.get("CodeValue", "") or "")]
            textos.append(str(it.get("Radiopharmaceutical", "") or ""))
            if it.get("RadionuclideHalfLife") not in (None, ""):
                meia = float(it.get("RadionuclideHalfLife"))
    except Exception:  # noqa: BLE001
        log.debug("radionuclídeo do cabeçalho", exc_info=True)
    t = _sem_acento(" ".join(textos)).replace("-", "").replace("^", "").replace(" ", "")
    for nome, pads in (("F18", ("F18", "18F", "FLUORINE18", "FLUOR18", "C111A1")),
                       ("GA68", ("GA68", "68GA", "GALLIUM68", "GALIO68", "C131A3")),
                       ("CU64", ("CU64", "64CU", "COPPER64")), ("C11", ("C11", "11C", "CARBON11"))):
        if any(p in t for p in pads):
            return nome
    if meia:
        for nome, ref in (("F18", 6586.2), ("GA68", 4062.6), ("C11", 1223.1), ("CU64", 45720.0)):
            if abs(meia - ref) / ref < 0.03:
                return nome
    return ""


def compativel(tracador: str, nuclideo: str) -> bool:
    return not nuclideo or not NUCLIDEOS.get(tracador) or nuclideo in NUCLIDEOS[tracador]


# ------------------------------------------------------------------ biodistribuição
SALIVARES = ("parotid_gland_left", "parotid_gland_right", "submandibular_gland_left", "submandibular_gland_right")
MIN_VOXELS = 20


def _media(suv: np.ndarray, org: dict, nomes) -> float | None:
    m = None
    for n in nomes:
        if n in org:
            m = org[n] if m is None else (m | org[n])
    if m is None or int(m.sum()) < MIN_VOXELS:
        return None
    return float(np.mean(suv[m]))


def da_biodistribuicao(suv: np.ndarray, org: dict) -> tuple[str, str, bool]:
    """(traçador, explicação, forte) pela captação dos órgãos (máscaras da TC na grade do PET); ("", motivo, False)
    se não der. "Forte" = margem larga, que vale mais que o cabeçalho e a descrição (o baço do FDG depois de G-CSF
    pode passar do fígado, mas raramente de 2,5 vezes; sem o cérebro no campo, o FDG não se reconhece pela imagem)."""
    fig = _media(suv, org, ("liver",))
    if not fig or fig <= 0.2:
        return "", "sem o fígado para comparar", False
    cer = _media(suv, org, ("brain",))
    bac = _media(suv, org, ("spleen",))
    sal = _media(suv, org, SALIVARES)
    rc, rb, rs = (None if x is None else x / fig for x in (cer, bac, sal))

    def f(x):
        return f"{x:.1f}".replace(".", ",")
    # 0.100.193: frases curtas, sem listas aninhadas (traduzem inteiras para o inglês e o espanhol)
    if rc is not None and rc >= 2.5:
        return "fdg", f"cérebro {f(rc)} × o fígado", rc >= 3.0
    if rb is not None and rb >= 1.8 and (rs is None or rs < 1.5 or rb > rs):
        return "sstr", f"baço {f(rb)} × o fígado", rb >= 2.5 and (rs is None or rs < 1.5)
    if rs is not None and rs >= 1.5 and (rb is None or rb < 1.8):
        return "psma", f"glândulas salivares {f(rs)} × o fígado", rs >= 2.0 and (rb is None or rb < 1.5)
    return "", "biodistribuição sem padrão claro", False


# ------------------------------------------------------------------ guardado no exame
def confirmado(repo, study_uid: str) -> str:
    from ipe.ai import biometria as B
    v = str(B.guardado(repo, study_uid).get("tracador") or "")
    return v if v in NOMES else ""


def confirmar(repo, study_uid: str, tracador: str, quem: str = "") -> None:
    """Grava o traçador confirmado no exame (junto da altura, do peso e da glicemia; o arquivo não muda). Vazio apaga."""
    from ipe.ai import biometria as B
    g = dict(B.guardado(repo, study_uid))
    g["tracador"] = tracador if tracador in NOMES else None
    g["tracador_por"] = quem if tracador in NOMES else None
    if repo is not None and study_uid:
        repo.guardar_biometria(study_uid, g)


# ------------------------------------------------------------------ a decisão
@dataclass
class Escolha:
    tracador: str
    fonte: str                                # confirmado / cabecalho / descricao / imagem / padrao
    avisos: list = field(default_factory=list)
    conferir: bool = False                    # as fontes discordam (e ninguém confirmou)
    nuclideo: str = ""
    palpites: dict = field(default_factory=dict)   # fonte -> traçador (o que cada uma disse)
    explicacao: str = ""
    ligante: str = ""                         # 0.100.193: "1007" = ¹⁸F-PSMA-1007 (o traçador fica "psma")

    @property
    def nome(self) -> str:
        if self.tracador == "psma" and self.ligante == "1007":
            return NOMES["psma1007"]
        return NOMES.get(self.tracador, self.tracador)

    def normalizar(self) -> "Escolha":
        """"psma1007" vira traçador "psma" com ligante "1007" (o resto do Ipê só conhece "psma")."""
        if self.tracador == "psma1007":
            self.tracador, self.ligante = "psma", "1007"
        return self

    def texto(self) -> str:
        return f"traçador {self.nome} ({FONTES.get(self.fonte, self.fonte)})"


def descricao_do_exame(repo, study_uid: str) -> str:
    try:
        return str((repo.study_info(study_uid) or {}).get("description") or "")
    except Exception:  # noqa: BLE001
        return ""


def palpites(repo, study_uid: str, ds) -> dict:
    """O que cada fonte (menos a imagem) diz: {"confirmado": ..., "cabecalho": ..., "descricao": ...}."""
    return {"confirmado": confirmado(repo, study_uid) if repo is not None else "",
            "cabecalho": do_cabecalho(ds) if ds is not None else "",
            "descricao": da_descricao(ds, descricao_do_exame(repo, study_uid)) if ds is not None else
            do_texto(descricao_do_exame(repo, study_uid))}


def previa(repo, study_uid: str, ds) -> Escolha:
    """Antes de ter a imagem (para escolher o que pedir ao TotalSegmentator e para a janela de confirmação)."""
    p = palpites(repo, study_uid, ds)
    nuc = radionuclideo(ds) if ds is not None else ""
    for fonte in ("confirmado", "cabecalho", "descricao"):
        if p.get(fonte):
            return Escolha(p[fonte], fonte, nuclideo=nuc, palpites=p).normalizar()
    return Escolha("", "padrao", nuclideo=nuc, palpites=p)


def resolver(repo, study_uid: str, ds, suv=None, org=None) -> Escolha:
    """A decisão final, com a imagem quando há órgãos."""
    e = previa(repo, study_uid, ds)
    p = dict(e.palpites)
    img, explic, forte = "", "", False
    if suv is not None and org:
        try:
            img, explic, forte = da_biodistribuicao(suv, org)
        except Exception:  # noqa: BLE001
            log.exception("biodistribuição do traçador")
    p["imagem"] = img
    e.palpites, e.explicacao = p, explic
    if e.fonte == "confirmado":
        if img and img != e.tracador and e.tracador in ("fdg", "psma", "sstr"):
            e.avisos.append(f"o traçador confirmado é {NOMES[e.tracador]}, mas a biodistribuição lembra "
                            f"{NOMES[img]} ({explic})")
        return e
    if img and e.tracador and e.tracador != img:
        e.conferir = True
        if forte:
            e.avisos.insert(0, f"TRAÇADOR A CONFERIR: o {FONTES[e.fonte]} diz {NOMES[e.tracador]}, a "
                               f"biodistribuição na imagem diz {NOMES[img]} ({explic}) — usei {NOMES[img]}, "
                               "confirme o traçador na janela PET e refaça a conta")
            e.tracador, e.fonte = img, "imagem"
        else:
            e.avisos.insert(0, f"TRAÇADOR A CONFERIR: o {FONTES[e.fonte]} diz {NOMES[e.tracador]}, mas a "
                               f"biodistribuição lembra {NOMES[img]} ({explic}) — usei {NOMES[e.tracador]}, "
                               "confirme o traçador na janela PET e refaça a conta")
    elif img and not e.tracador:
        e.tracador, e.fonte = img, "imagem"
        e.avisos.insert(0, f"traçador presumido pela imagem: {NOMES[img]} ({explic}) — confirme na janela PET")
    elif not e.tracador:
        e.tracador, e.fonte = "fdg", "padrao"
        e.avisos.insert(0, "TRAÇADOR A CONFERIR: o traçador não está no cabeçalho nem na descrição e a imagem não "
                           f"decidiu ({explic or 'sem órgãos'}) — contas de FDG, confirme o traçador na janela PET")
        e.conferir = True
    # 0.100.193: PSMA sem o ligante dito — o fígado no nível das parótidas (ou acima) lembra o ¹⁸F-PSMA-1007
    if e.tracador == "psma" and not e.ligante and e.fonte != "confirmado" and suv is not None and org:
        fig, sal = _media(suv, org, ("liver",)), _media(suv, org, SALIVARES)
        if fig and sal and fig >= 0.8 * sal and e.nuclideo != "GA68":
            e.ligante = "1007"
            e.avisos.append(f"o fígado (SUV médio {_virgula(fig)}) está no nível das glândulas salivares "
                            f"({_virgula(sal)}): lembra o ¹⁸F-PSMA-1007 — limiar dele, confirme o traçador na "
                            "janela PET")
    chave_nuc = "psma1007" if e.tracador == "psma" and e.ligante == "1007" else e.tracador
    if e.nuclideo and not compativel(chave_nuc, e.nuclideo):
        e.avisos.insert(0, f"TRAÇADOR A CONFERIR: {NOMES[e.tracador]} não combina com o radionuclídeo do "
                           f"cabeçalho ({e.nuclideo})")
        e.conferir = True
    return e
