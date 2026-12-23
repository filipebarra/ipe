"""Linha do tempo do paciente: os números das IAs de todos os exames dele, lado a lado (0.100.194; Pixel Pandemonium).

Plano em `claude/plano-pixel-pandemonium.md`. Junta o que as IAs **já gravaram** (não roda nada), pelo mesmo caminho da
exportação dos resultados (`automation/exportar_ias.coletar`): os achados revisáveis de cada ferramenta (com os
números corrigidos pelo médico por cima) e as medidas da mamografia. Cada número de resumo vira um **biomarcador**
(ferramenta + nome + unidade) com um ponto por exame.

Entram os números do achado-resumo (rótulo "T", "R", sem rótulo…) e os de ferramentas com um achado só; os de cada
lesão/foco (L1, P1, F1, M1…) ficam de fora — eles mudam de nome entre exames e são do painel de Achados.

Para cada biomarcador:
- **variação** em relação ao ponto anterior e à base (o primeiro);
- **mudança relevante** (marcada para conferir) pela regra da área: PET ±30% (como o PERCIST/RECIP), contagem que
  sobe (lesão/foco novo), volumes cerebrais ±5% ao ano, o resto ±20%;
- **não comparável**: traçador diferente no PET, referências (fígado/pool) que mudaram mais que o dobro, ou achado
  descartado pelo médico.

Sem Qt.
"""
from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from datetime import datetime

log = logging.getLogger(__name__)

_POR_ITEM = re.compile(r"^(?:[A-Z]{1,3}\d+|\d+) · ")
_SEM_NUMERO = ("Revisão", "Local", "Achado", "Location", "Review")
_MODULOS = ("aorta", "calcio", "genant", "medula", "picai", "prostata", "vasos", "autopet", "brats", "carga_pet",
            "composicao", "enfisema", "figado_lesoes", "figado_rm", "flames", "nodulos", "synthsr")


def titulos_de_fabrica() -> dict:
    """{ferramenta: título} das IAs que gravam achados (o TITULO de cada módulo) e do “O que mudou?”."""
    import importlib
    from ipe.imaging import mudanca as MU
    out = {MU.FERRAMENTA: MU.TITULO}
    for nome in _MODULOS:
        try:
            m = importlib.import_module(f"ipe.ai.{nome}")
            if isinstance(getattr(m, "FERRAMENTA", None), str) and getattr(m, "TITULO", ""):
                out[m.FERRAMENTA] = m.TITULO
        except Exception:  # noqa: BLE001
            log.debug("título de %s", nome, exc_info=True)
    return out


@dataclass
class Ponto:
    data: str
    valor: float
    study_uid: str
    descricao: str = ""
    variacao_ant: float | None = None      # % em relação ao ponto anterior
    variacao_base: float | None = None     # % em relação ao primeiro
    relevante: bool = False
    comparavel: bool = True
    nota: str = ""


@dataclass
class Biomarcador:
    ferramenta: str
    nome: str
    unidade: str
    pontos: list = field(default_factory=list)

    @property
    def chave(self) -> str:
        return f"{self.ferramenta} · {self.nome}"

    @property
    def mudou(self) -> bool:
        return any(p.relevante for p in self.pontos)


@dataclass
class Linha:
    paciente: str
    exames: list = field(default_factory=list)          # [{uid, data, descricao, modalidades}]
    biomarcadores: list = field(default_factory=list)

    def da_ferramenta(self) -> dict:
        out: dict = {}
        for b in self.biomarcadores:
            out.setdefault(b.ferramenta, []).append(b)
        return out


def _unidade(campo: str) -> tuple[str, str]:
    m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", campo)
    return (m.group(1).strip(), m.group(2).strip()) if m else (campo.strip(), "")


def _limite(ferramenta: str, nome: str, unidade: str, dias: int | None) -> tuple[str, float]:
    """(tipo, limite %): o tipo diz como a regra olha a variação."""
    f, n = ferramenta.lower(), nome.lower()
    if any(k in f for k in ("pet", "carga")) or any(k in n for k in ("mtv", "tlg", "tl-psma", "suv")):
        return "pct", 30.0
    if unidade == "" and any(k in n for k in ("focos", "lesões", "lesoes", "foci", "regiões", "novas", "nº", "número")):
        return "contagem", 0.0
    if any(k in n for k in ("hipocampo", "ventr", "amígdala", "amigdala", "intracran", "encéfalo")):
        anos = max((dias or 365) / 365.0, 0.25)
        return "pct", 5.0 * anos
    return "pct", 20.0


def _float(v) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(float(v)) else None
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def _dias(a: str, b: str) -> int | None:
    try:
        return abs((datetime.strptime(str(a), "%Y%m%d") - datetime.strptime(str(b), "%Y%m%d")).days)
    except (TypeError, ValueError):
        return None


def exames_do_paciente(repo, study_uid: str) -> list[dict]:
    info = repo.study_info(study_uid) or {}
    out = [{"uid": study_uid, "data": str(info.get("study_date") or ""), "descricao": info.get("description") or "",
            "modalidades": info.get("modalities") or ""}]
    for r in repo.other_studies_same_patient(study_uid):
        out.append({"uid": r.study_uid, "data": str(r.study_date or ""), "descricao": r.description or "",
                    "modalidades": r.modalities or ""})
    return sorted(out, key=lambda e: e["data"])


def _nao_comparaveis(ferramenta: str, campos_por_exame: list[tuple[dict, dict]]) -> dict[str, str]:
    """{study_uid: motivo} dos exames que não se comparam com o anterior desta ferramenta."""
    out: dict[str, str] = {}
    if "pet" not in ferramenta.lower() and "carga" not in ferramenta.lower():
        return out
    ant = None
    for ex, campos in campos_por_exame:
        local = str(campos.get("T · Local") or campos.get("Local") or "")
        trac = local.split(" · ")[0].strip() if " · " in local else ""
        fig = next((_float(v) for k, v in campos.items() if "fígado" in k.lower() or "liver" in k.lower()), None)
        if ant is not None:
            if trac and ant[0] and trac != ant[0]:
                out[ex["uid"]] = f"traçador diferente ({ant[0]} × {trac})"
            elif fig and ant[1] and max(fig, ant[1]) / max(min(fig, ant[1]), 1e-6) >= 2.0:
                out[ex["uid"]] = f"referência do fígado mudou ({ant[1]:.1f} → {fig:.1f})"
        ant = (trac, fig)
    return out


def coletar(repo, study_uid: str, titulos: dict | None = None) -> Linha:
    from ipe.automation import exportar_ias as EXP
    titulos = {**titulos_de_fabrica(), **(titulos or {})}
    exames = exames_do_paciente(repo, study_uid)
    info = repo.study_info(study_uid) or {}
    linha = Linha(paciente=str(info.get("patient_name") or ""), exames=exames)
    dados = EXP.coletar(repo, [e["uid"] for e in exames], titulos)
    data_de = {e["uid"]: e for e in exames}
    for titulo, d in dados["ias"].items():
        linhas = sorted(d["linhas"], key=lambda x: data_de.get(x[0]["uid"], {}).get("data", ""))
        fora = _nao_comparaveis(titulo, [(ex, c) for ex, c in linhas])
        por_nome: dict[str, Biomarcador] = {}
        for ex, campos in linhas:
            for campo, v in campos.items():
                if _POR_ITEM.match(campo) and not campo.startswith(("T · ", "R · ")):
                    continue
                base = campo.split(" · ", 1)[1] if campo.startswith(("T · ", "R · ")) else campo
                if base.split(" (")[0] in _SEM_NUMERO:
                    continue
                x = _float(v)
                if x is None:
                    continue
                nome, unidade = _unidade(base)
                b = por_nome.setdefault(base, Biomarcador(titulo, nome, unidade))
                e = data_de.get(ex["uid"], {})
                b.pontos.append(Ponto(e.get("data", ""), x, ex["uid"], e.get("descricao", ""),
                                      comparavel=ex["uid"] not in fora, nota=fora.get(ex["uid"], "")))
        for b in por_nome.values():
            _variacoes(b)
            linha.biomarcadores.append(b)
    linha.biomarcadores.sort(key=lambda b: (not b.mudou, b.ferramenta, b.nome))
    return linha


def _variacoes(b: Biomarcador) -> None:
    pts = b.pontos
    if not pts:
        return
    base = pts[0]
    for i, p in enumerate(pts):
        if i == 0:
            continue
        ant = pts[i - 1]
        if abs(ant.valor) > 1e-9:
            p.variacao_ant = (p.valor - ant.valor) / abs(ant.valor) * 100.0
        if abs(base.valor) > 1e-9:
            p.variacao_base = (p.valor - base.valor) / abs(base.valor) * 100.0
        if not p.comparavel:
            continue
        tipo, lim = _limite(b.ferramenta, b.nome, b.unidade, _dias(p.data, ant.data))
        if tipo == "contagem":
            p.relevante = p.valor > ant.valor
            if p.relevante:
                p.nota = p.nota or "aumentou a contagem"
        elif p.variacao_ant is not None and abs(p.variacao_ant) >= lim:
            p.relevante = True
            p.nota = p.nota or ("aumentou" if p.variacao_ant > 0 else "diminuiu") + f" ≥ {lim:.0f}%"
        elif abs(ant.valor) <= 1e-9 and p.valor > 0:
            p.relevante = True
            p.nota = p.nota or "apareceu"


def tabela(linha: Linha) -> tuple[list[str], list[list]]:
    """Cabeçalho e linhas (um biomarcador por linha, um exame por coluna) para a tela e a planilha."""
    datas = [e["data"] for e in linha.exames]
    cab = ["Ferramenta", "Biomarcador", "Unidade"] + [_fmt_data(d) for d in datas] + ["Variação total (%)"]
    linhas = []
    for b in linha.biomarcadores:
        por = {p.study_uid: p for p in b.pontos}
        vals = []
        for e in linha.exames:
            p = por.get(e["uid"])
            vals.append("" if p is None else (p.valor if p.comparavel else f"{p.valor} *"))
        tot = b.pontos[-1].variacao_base if len(b.pontos) > 1 else None
        linhas.append([b.ferramenta, b.nome, b.unidade] + vals + ["" if tot is None else round(tot, 1)])
    return cab, linhas


def _fmt_data(d: str) -> str:
    return f"{d[6:8]}/{d[4:6]}/{d[:4]}" if len(d or "") == 8 else (d or "")


def exportar(linha: Linha, caminho) -> None:
    from ipe.core.i18n import tr
    from ipe.automation import planilha
    cab, linhas = tabela(linha)
    pontos = [["Ferramenta", "Biomarcador", "Unidade", "Data", "Valor", "Variação do anterior (%)",
               "Variação da base (%)", "Mudança relevante", "Comparável", "Nota"]]
    for b in linha.biomarcadores:
        for p in b.pontos:
            pontos.append([b.ferramenta, b.nome, b.unidade, _fmt_data(p.data), p.valor,
                           None if p.variacao_ant is None else round(p.variacao_ant, 1),
                           None if p.variacao_base is None else round(p.variacao_base, 1),
                           "sim" if p.relevante else "", "" if p.comparavel else "não", p.nota])
    folhas = [("Linha do tempo", [cab] + linhas), ("Pontos", pontos)]
    planilha.gravar_xlsx(caminho, [(tr(n), [[tr(c) if isinstance(c, str) else c for c in r] for r in rs])
                                   for n, rs in folhas])
