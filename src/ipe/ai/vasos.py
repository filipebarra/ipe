"""Vasos da angio-TC (0.100.184): segmentação aberta do TotalSegmentator, linha central de cada vaso e o maior
diâmetro externo — a base do painel "Angio por vaso" (`ui/viewer/vasos_painel.py`).

Usa só a tarefa `total` (aberta). A artéria pulmonar e as coronárias ficam de fora: no TotalSegmentator v2 a
pulmonar está na tarefa `heartchambers_highres` e as coronárias na `coronary_arteries`, as duas pagas; as
coronárias entram no painel pelo **caminho à mão** (plano em `claude/plano-angio-tc-vasos.md`).

1. As máscaras dos vasos vêm da tarefa `total`.
2. A linha central: a da aorta pelo método de `ai/aorta.py` (raiz → bifurcação); a dos outros por
   `imaging.vaso.linha_do_vaso`, com a ponta **proximal** perto da aorta (ramos arteriais), da cava (veias
   ilíacas e braquiocefálicas) ou, sem referência, a de cima. Depois é recentrada no corte perpendicular da
   máscara (`aorta.recentrar`).
3. Em planos perpendiculares a cada 2 mm, o diâmetro máximo da máscara (parede externa, como na aorta); sai o
   maior de cada vaso e onde ele está. Sem veredito: os números vão como achados, para revisar.
4. Grava: a SEG "Vasos · TotalSegmentator" (série 947, um segmento por vaso), os achados (um por vaso) e as
   linhas centrais em `vasos.<série>` (configuração do banco), que o painel lê.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from ipe.ai import achados as AC

log = logging.getLogger(__name__)

FERRAMENTA = "vasos"
TITULO = "Vasos da angio-TC: linhas centrais e diâmetros"
MARCA = "· TotalSegmentator"
DESC_SEG = f"Vasos {MARCA}"
SERIE_SEG = 947
MIN_CORTES = 30
MODALIDADES = ("CT",)
MOTIVO_MODALIDADE = "Os vasos são traçados na TC."
MODELO = "TotalSegmentator (tarefa total) + linha central e planos perpendiculares"
CHAVE_SAIDA = "vasos"
TIPO = "Vaso: maior diâmetro"

#: (classe do TotalSegmentator, nome em português, sigla, cor, referência da ponta proximal)
VASOS = (
    ("aorta", "Aorta", "AO", (220, 50, 50), None),
    ("brachiocephalic_trunk", "Tronco braquiocefálico", "TBC", (240, 120, 80), "aorta"),
    ("common_carotid_artery_right", "Carótida comum direita", "CCD", (250, 160, 60), "brachiocephalic_trunk"),
    ("common_carotid_artery_left", "Carótida comum esquerda", "CCE", (250, 200, 60), "aorta"),
    ("subclavian_artery_right", "Subclávia direita", "SCD", (200, 90, 160), "brachiocephalic_trunk"),
    ("subclavian_artery_left", "Subclávia esquerda", "SCE", (230, 110, 190), "aorta"),
    ("iliac_artery_right", "Ilíaca direita", "ILD", (240, 80, 120), "aorta"),
    ("iliac_artery_left", "Ilíaca esquerda", "ILE", (250, 110, 150), "aorta"),
    ("superior_vena_cava", "Veia cava superior", "VCS", (70, 110, 220), None),
    ("inferior_vena_cava", "Veia cava inferior", "VCI", (70, 70, 200), None),
    ("brachiocephalic_vein_right", "Veia braquiocefálica direita", "VBD", (90, 140, 230), "superior_vena_cava"),
    ("brachiocephalic_vein_left", "Veia braquiocefálica esquerda", "VBE", (110, 160, 240), "superior_vena_cava"),
    ("portal_vein_and_splenic_vein", "Veias porta e esplênica", "VPE", (120, 90, 220), None),
    ("iliac_vena_right", "Veia ilíaca direita", "VID", (80, 120, 200), "inferior_vena_cava"),
    ("iliac_vena_left", "Veia ilíaca esquerda", "VIE", (100, 140, 210), "inferior_vena_cava"),
)
NOMES = {c: n for c, n, *_ in VASOS}
SIGLAS = {c: s for c, _n, s, *_ in VASOS}
CORES = {c: cor for c, _n, _s, cor, _r in VASOS}
ORGAOS = [c for c, *_ in VASOS]
MIN_VOXELS = 60

CHAVE_AUTO = "vasos.auto"
CHAVE_EXAME_CONTEM = "vasos.exame_contem"
CHAVE_MODALIDADES = "vasos.modalidades"
CHAVE_PRIOR_CT = "vasos.prioridade"
CHAVE_ESPESSURA = "vasos.espessura_max"
CHAVE_MIN_CORTES = "vasos.min_cortes"
CHAVE_DESTINOS = "vasos.destinos"
PADROES = {
    CHAVE_AUTO: False,
    CHAVE_EXAME_CONTEM: "ANGIO|CTA|AORTA|CAROT|VASC|ARTER",
    CHAVE_MODALIDADES: ["CT"],
    CHAVE_PRIOR_CT: "ANGIO|ARTERIAL|CTA|AORTA|STANDARD|STD|SOFT|B30|BR40",
    CHAVE_ESPESSURA: 2.0,
    CHAVE_MIN_CORTES: MIN_CORTES,
    CHAVE_DESTINOS: [],
}
PERFIL = {"modalidades": CHAVE_MODALIDADES, "exame_contem": CHAVE_EXAME_CONTEM, "prior_ct": CHAVE_PRIOR_CT,
          "prior_mr": CHAVE_PRIOR_CT, "espessura": CHAVE_ESPESSURA, "min_cortes": CHAVE_MIN_CORTES,
          "excluir": ("TOPO", "SCOUT", "LOCALIZER", "MIP", "DOSE", "SURVIEW", "PATIENT PROTOCOL", "PULMAO",
                      "LUNG", "OSSO", "BONE", "VR", "3D")}
NOME_CADIA = "Vasos da angio-TC"
TITULO_CADIA = "Vasos da angio-TC: linha central, corte transversal e MPR curvo de cada vaso"
EXPLICACAO_CADIA = ("Na angio-TC: o TotalSegmentator acha a aorta, o tronco braquiocefálico, as carótidas comuns, "
                    "as subclávias, as ilíacas e as veias grandes; o programa traça a linha central de cada um e "
                    "mede o maior diâmetro externo em planos perpendiculares. No painel Angio por vaso, cada vaso "
                    "abre com o axial rotulado, os cortes transversais e o MPR curvo. As coronárias entram por "
                    "caminho marcado à mão.")


def config(settings, chave):
    if chave == CHAVE_MODALIDADES:
        return ["CT"]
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


def tarefas(modalidade: str = "CT", settings=None) -> list[dict]:
    return [{"nome": "total", "roi": list(ORGAOS), "fast": False, "rotulo": "vasos", "vasos": True}]


def chave_linhas(series_uid: str) -> str:
    return f"vasos.{series_uid}"


# ------------------------------------------------------------------ a conta
@dataclass
class VasoMedido:
    classe: str
    nome: str
    sigla: str
    linha: np.ndarray
    comprimento: float
    dmax: float | None = None
    s_dmax: float | None = None
    centro_dmax: list | None = None


@dataclass
class Resultado:
    vasos: dict = field(default_factory=dict)            # classe -> VasoMedido
    calculado: bool = False
    mascaras: dict = field(default_factory=dict)         # classe -> (máscara recortada, offset)
    avisos: list = field(default_factory=list)
    elegibilidade: str = ""
    versao: str = ""
    series_uid: str = ""


def _recorte(m: np.ndarray, vol, folga_mm: float = 30.0):
    ks, js, is_ = (np.nonzero(m.any(axis=a))[0] for a in ((1, 2), (0, 2), (0, 1)))
    folga = [int(np.ceil(folga_mm / e)) for e in (vol.dz, vol.dy, vol.dx)]
    k0, k1 = max(0, ks[0] - folga[0]), min(m.shape[0], ks[-1] + 1 + folga[0])
    j0, j1 = max(0, js[0] - folga[1]), min(m.shape[1], js[-1] + 1 + folga[1])
    i0, i1 = max(0, is_[0] - folga[2]), min(m.shape[2], is_[-1] + 1 + folga[2])
    return m[k0:k1, j0:j1, i0:i1], (int(k0), int(j0), int(i0))


def _linha(classe, m, vol, ms):
    """Linha central (mm, a cada 2 mm) de um vaso, recentrada na máscara."""
    from ipe.ai import aorta as AO
    from ipe.imaging import vaso as VA
    sub, off = _recorte(m, vol)
    sub_f = sub.astype(np.float32)
    if classe == "aorta":
        linha, _s = AO.linha_central(m, vol)
    else:
        ref = dict((c, r) for c, _n, _s2, _cor, r in VASOS).get(classe)
        perto = VA.pontos_mm(ms.get(ref), vol) if ref else None
        if ref and (perto is None or not len(perto)) and ref != "aorta":
            perto = VA.pontos_mm(ms.get("aorta"), vol)
        linha, _s = VA.linha_do_vaso(m, vol, perto_de=perto)
    if len(linha) < 3:
        return np.zeros((0, 3)), sub, off
    if len(linha) >= 6:
        bruta, _s = AO._reamostrar(linha, 4.0)
        if len(bruta) >= 4:
            linha = AO.recentrar(bruta, sub_f, vol, off)
            linha = AO.estender(linha, sub, vol, off)
    linha, _s = AO._reamostrar(linha, 2.0)
    return linha, sub, off


def calcular(t, rotulos: dict, settings=None) -> Resultado:
    from ipe.ai import aorta as AO
    from ipe.ai import cefalometria as CF
    vol = t.vol
    res = Resultado(versao=getattr(t, "versao", ""), series_uid=t.series_uid)
    ms = CF.Mascaras(vol, rotulos)
    desc = t.descricao_serie or t.series_uid[-8:]
    res.elegibilidade = (f"TC, série “{desc}”, {vol.data.shape[0]} cortes de {vol.dz:.2f} mm, "
                         f"pixel {vol.dy:.2f} × {vol.dx:.2f} mm")
    for classe, nome, sigla, _cor, _ref in VASOS:
        m = ms.get(classe)
        if m is None or int(m.sum()) < MIN_VOXELS:
            continue
        try:
            linha, sub, off = _linha(classe, m, vol, ms)
        except Exception:  # noqa: BLE001
            log.exception("linha central de %s", classe)
            continue
        if len(linha) < 3:
            res.avisos.append(f"{nome}: não deu para traçar a linha central")
            continue
        s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(linha, axis=0), axis=1))])
        vm = VasoMedido(classe, nome, sigla, linha, float(s[-1]))
        sub_f = sub.astype(np.float32)
        melhor = None
        for n_p in range(1, len(linha) - 1):
            if s[n_p] < 4.0 or s[n_p] > s[-1] - 4.0:
                continue
            a, b = max(0, n_p - 3), min(len(linha) - 1, n_p + 3)
            mp = AO.medir_plano(sub_f, vol, linha[n_p], linha[b] - linha[a], 45.0 if classe == "aorta" else 25.0,
                                off)
            if mp is None or mp["borda"]:
                continue
            if melhor is None or mp["dmax"] > melhor[0]:
                melhor = (mp["dmax"], float(s[n_p]), [float(x) for x in linha[n_p]])
        if melhor is not None:
            vm.dmax, vm.s_dmax, vm.centro_dmax = melhor
        res.vasos[classe] = vm
        res.mascaras[classe] = (sub, off)
    if not res.vasos:
        res.avisos.append("a IA não achou vasos nesta série")
        return res
    res.calculado = True
    if float(vol.dz) > 2.0:
        res.avisos.append(f"cortes a cada {vol.dz:.1f} mm: o corte transversal perde nitidez; prefira ≤ 1 mm")
    res.avisos.append("diâmetro da parede externa à externa (a máscara pega a parede e o trombo), em plano "
                      "perpendicular à linha central")
    return res


# ------------------------------------------------------------------ saída
def linhas_para_o_banco(res: Resultado) -> dict:
    return {"series_uid": res.series_uid, "versao": res.versao,
            "vasos": [{"classe": v.classe, "nome": v.nome, "sigla": v.sigla, "origem": "IA",
                       "pts": np.round(v.linha, 2).tolist()} for v in res.vasos.values()]}


def itens_para_o_banco(res: Resultado, t, versao: str) -> list[dict]:
    if not res.calculado:
        return []
    eleg = res.elegibilidade + (". Atenção: " + "; ".join(res.avisos) if res.avisos else "")
    itens = []
    for v in res.vasos.values():
        if v.dmax is None:
            continue
        itens.append({"series_uid": t.series_uid, "modelo": MODELO, "versao": versao or res.versao,
                      "elegibilidade": eleg, "rotulo": v.sigla, "tipo": TIPO, "local": v.nome,
                      "posicao": v.centro_dmax,
                      "numeros": {"dmax": AC.numero(round(v.dmax, 1), "mm", "Maior diâmetro externo"),
                                  "s_mm": AC.numero(round(v.s_dmax, 0), "mm", "Distância na linha central"),
                                  "comprimento": AC.numero(round(v.comprimento, 0), "mm", "Comprimento traçado")}})
    return itens


def gravar(t, res: Resultado, versao: str, db, storage_root, repo=None, settings=None) -> dict:
    import shutil
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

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
                log.exception("trocar a SEG dos vasos anterior")
    out = {"series": [], "ferramenta": FERRAMENTA}
    if res.mascaras:
        segs = [(SimpleNamespace(mask=sub, offset=off), NOMES[c], CORES[c]) for c, (sub, off) in res.mascaras.items()
                if sub.any()]
        vol = t.vol
        ds = build_seg(vol, segs, vol.source_path, frames=t.frames, series_number=SERIE_SEG, description=DESC_SEG,
                       algoritmo=("AUTOMATIC", f"TotalSegmentator {versao} + linha central".strip()), anatomia=True)
        tmp = Path(tempfile.mkdtemp(prefix="dv_vasos_"))
        try:
            ds.save_as(tmp / "seg.dcm", enforce_file_format=True)
            r = Importer(db, Path(storage_root), copy_to_storage=True, origin="import").import_paths([tmp])
            out["series"] += sorted(getattr(r, "new_series", None) or [])
            out["seg_sop"] = str(ds.SOPInstanceUID)
            out["seg_path"] = _caminho_do_sop(db, t.study_uid, out["seg_sop"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if res.calculado:
        repo.set_app_setting(chave_linhas(t.series_uid), linhas_para_o_banco(res))
    revisados = {a.get("rotulo") for a in repo.achados(t.study_uid, FERRAMENTA) if a.get("estado") != "sugerido"}
    itens = [x for x in itens_para_o_banco(res, t, versao) if x["rotulo"] not in revisados]
    out["achados"] = repo.gravar_achados(t.study_uid, FERRAMENTA, itens)
    return out


def _f(v, casas=0) -> str:
    return "—" if v is None else f"{float(v):.{casas}f}".replace(".", ",")


def resumo(res: Resultado) -> str:
    if not res.calculado:
        return res.avisos[0] if res.avisos else "não medido"
    return f"{len(res.vasos)} vasos traçados: " + ", ".join(v.sigla for v in res.vasos.values())


def n_itens(res: Resultado) -> int:
    return sum(1 for v in res.vasos.values() if v.dmax is not None) if res.calculado else 0


def mensagem(res: Resultado, minutos: float) -> str:
    from ipe.core.i18n import tr
    if not res.calculado:
        return tr(f"Vasos: {tr(resumo(res))}.")
    msg = tr(f"Vasos prontos em {minutos:.1f} min — {tr(resumo(res))}. Abra Aplicações ▸ Angio por vaso para ver "
             f"cada um (axial, cortes transversais e MPR curvo); os maiores diâmetros estão em Achados de IA.")
    avisos = [a for a in res.avisos if not a.startswith("diâmetro da parede")]
    if avisos:
        msg += "\n\n" + tr(f"Confira: {'; '.join(tr(a) for a in avisos)}.")
    return msg


def frase(a: dict) -> str:
    n = AC.numeros_validos(a)
    d = (n.get("dmax") or {}).get("v")
    return f"{a.get('local', '')}: maior diâmetro externo {_f(d, 1)} mm (perpendicular à linha central)."


def laudo(achados: list[dict]) -> str:
    valem = [a for a in achados if a.get("estado") in AC.VALEM and a.get("tipo") == TIPO]
    return "\n".join(f"- {frase(a)}" for a in valem)
