"""Protocolo de exibição com etapas no visualizador (0.88) — o que a mamografia tem, para TC, RM…

Ao abrir um exame cujo protocolo (Preferências ▸ Protocolos de exibição) tem etapas, o exame abre
na etapa 1; ← → (ou a barra de etapas) passam de uma para a outra. Cada etapa diz o layout e, para
cada quadro, a série (com alternativas em ordem de preferência), o plano, MIP/MinIP/média com a
espessura, a janela, a cor, onde entrar na pilha e quais quadros andam juntos.

Como na mamografia, a etapa é **da estação**, não de um monitor: com o exame repartido entre telas,
passar de etapa numa passa em todas, e cada tela mostra o pedaço dela (`hanging.parte_da_tela`).

Quadro cuja série não existe no exame não fica vazio calado: mostra "Série não encontrada" com o que
foi procurado, e a barra de estado diz quantos faltaram.
"""
from __future__ import annotations

import logging

from PySide6.QtWidgets import QComboBox, QLabel, QToolBar

from ipe.core.i18n import tr
from ipe.ui.viewer import hanging as H

log = logging.getLogger(__name__)


class Sessao:
    """O protocolo com etapas em uso numa aba."""

    def __init__(self, proto: dict, monitor: int = 0, telas: int = 1):
        self.proto = proto
        self.steps = H.etapas(proto)
        self.indice = 0
        self.monitor = int(monitor or 0)
        self.telas = max(1, int(telas or 1))
        self._cand: dict[bool, list] = {}
        self.prior_uid: str | None = None
        self.prior_procurado = False
        self.tamanho: dict[str, int] = {}       # uid → nº de imagens (para "mod:PT" preferir o volume)

    @property
    def nome(self) -> str:
        return self.proto.get("name", "") or "Protocolo"

    def candidatos(self, tab, anterior: bool) -> list:
        """(uid, palavras, texto) das séries do exame atual — ou do anterior."""
        if anterior and not self.prior_procurado:
            self.prior_procurado = True
            try:
                self.prior_uid = tab._hanging_prior(self.proto)
            except Exception:  # noqa: BLE001
                log.exception("anterior do protocolo")
                self.prior_uid = None
            if self.prior_uid:
                tab.add_study_silent(self.prior_uid)
        if anterior not in self._cand:
            alvo = self.prior_uid if anterior else tab.study_uid
            if not alvo:
                self._cand[anterior] = []
            else:
                linhas = [s for s in tab.series if s.study_uid == alvo and s.num_images]
                self.tamanho.update({s.series_uid: int(s.num_images or 0) for s in linhas})
                self._cand[anterior] = [(s.series_uid, *H.series_words(tab.repo, s)) for s in linhas]
        return self._cand[anterior]


def achar(settings, mods: set, descricao: str) -> dict | None:
    """O protocolo **com etapas** deste exame (o primeiro ativo que combinar), ou None."""
    proto = H.find_protocol(settings, mods, descricao)
    return proto if H.tem_etapas(proto) else None


def iniciar(tab, proto: dict, monitor: int = 0, telas: int = 1) -> bool:
    tab.exib = Sessao(proto, monitor, telas)
    ok = aplicar_etapa(tab, 0, propagar=False)
    if not ok:
        tab.exib = None
    sincronizar_barra(tab)
    return ok


def _janela(vp, valor: str, settings) -> None:
    valor = (valor or "").strip()
    if not valor:
        return
    if valor.lower().startswith("suv:"):            # 0.100.149: janela do PET em SUV ("suv:0/8")
        f = getattr(vp, "suv_factor", None)
        try:
            lo, hi = (float(x.replace(",", ".")) for x in valor[4:].split("/", 1))
        except ValueError:
            log.info("janela %r do protocolo não entendida", valor)
            return
        if f:
            vp.set_window((hi - lo) / f, (hi + lo) / 2 / f)
        return
    if "/" in valor:
        try:
            w, lv = (float(x.replace(",", ".")) for x in valor.split("/", 1))
            vp.set_window(w, lv)
        except ValueError:
            log.info("janela %r do protocolo não entendida", valor)
        return
    vp.apply_preset(valor, geral=True)


def _posicao(vp, pos: str, centro) -> None:
    n = len(vp.frames or [])
    if not n or pos == "auto":
        return
    if pos == "inicio":
        vp.set_index_silently(0)
    elif pos == "meio":
        vp.set_index_silently(n // 2)
    elif pos == "ponto" and centro is not None:
        plano = getattr(vp, "mpr_plane", None)
        try:
            if plano is not None and hasattr(plano, "index_for_point"):
                vp.set_index_silently(int(plano.index_for_point(centro)))
            else:
                from ipe.imaging.series import quadro_na_posicao
                vp.set_index_silently(quadro_na_posicao(vp.frames, centro))
        except Exception:  # noqa: BLE001
            log.debug("posição do quadro", exc_info=True)


def aplicar_etapa(tab, i: int, propagar: bool = True) -> bool:
    """Monta a etapa `i` na aba. Devolve False quando nenhum quadro achou série."""
    sess = getattr(tab, "exib", None)
    if sess is None or not sess.steps:
        return False
    i = max(0, min(len(sess.steps) - 1, int(i)))
    st = H.parte_da_tela(sess.steps[i], sess.telas, sess.monitor)
    centro = None
    if tab.active is not None and tab.active.frames:
        try:
            centro = tab.active.ponto_central()
        except Exception:  # noqa: BLE001
            centro = None
    if getattr(tab, "dyn", None) is not None:
        # a etapa anterior abriu a avaliação dinâmica: ela fecha ao passar de etapa
        try:
            tab.close_dynamic(restore=False)
        except Exception:  # noqa: BLE001
            log.exception("fechar a dinâmica da etapa")
        tab._dyn_saved = None
    din = H.etapa(sess.steps[i]).get("dinamica")
    if din and sess.monitor == 0:
        return _etapa_dinamica(tab, sess, i, din, propagar)
    try:
        tab.hub.unlink(list(tab.viewports))
    except Exception:  # noqa: BLE001
        pass
    # 0.100.157: o protocolo funde sozinho, MAS com as séries que o usuário escolheu: na 1ª vez que uma etapa com fusão
    # abre num exame com PET, pergunta os pares (TC ↔ PET). O Ipê não escolhe a série da fusão por conta própria.
    if (propagar and not getattr(tab, "_pares_perguntados", False) and not getattr(tab, "_pares_fusao", None)
            and any(c.get("fusao") for e_ in sess.steps for c in H.etapa(e_)["cells"])
            and any((x.modality or "").upper() in ("PT", "NM") for x in tab.series if x.study_uid == tab.study_uid)
            and hasattr(tab, "perguntar_pares_fusao")):
        tab.perguntar_pares_fusao()
    tab.set_layout(st["rows"], st["cols"])
    tab._fusao_pendente = False
    usados: set[str] = set()
    grupos: dict[int, list] = {}
    faltaram: list[str] = []
    achados = 0
    for q, vp in zip(st["cells"], tab.viewports):
        vp.empty_note = ""
        if vp.fusion is not None:                 # a fusão da etapa anterior não vai junto para esta
            vp.fusion = None
            vp._fusion_cache = None
        if not q["series"]:
            vp.clear()
            continue
        if q["fase"]:
            try:
                nota = _quadro_da_fase(tab, sess, vp, q, centro)
            except Exception:  # noqa: BLE001
                log.exception("quadro da fase, protocolo %r, etapa %d", sess.nome, i + 1)
                nota = "Não foi possível montar este quadro."
            if nota:
                vp.clear()
                vp.empty_note = nota
                faltaram.append(q["series"].split("|")[0])
            else:
                achados += 1
            if q["sync"] and not nota:
                grupos.setdefault(q["sync"], []).append(vp)
            continue
        uid = H.escolher_serie(q["series"], sess.candidatos(tab, q["prior"]), usados, sess.tamanho)
        if q["fusao"] and not q["prior"] and getattr(tab, "_pares_ordem", None):
            base0 = tab._pares_ordem[0][0]           # o quadro com fusão usa a TC do 1º par que o usuário escolheu
            if any(c[0] == base0 for c in sess.candidatos(tab, False)):
                uid = base0
        if uid is None:
            vp.clear()
            onde = " no exame anterior" if q["prior"] else ""
            vp.empty_note = f"Série não encontrada{onde}:\n{q['series'].replace('|', ' ou ')}"
            faltaram.append(q["series"].split("|")[0])
            continue
        usados.add(uid)
        achados += 1
        try:
            tab.load_series_into(vp, uid)
            nota = _montar(tab, vp, q, uid, None, None, "", centro)
            if nota:
                vp.empty_note = nota
            _fundir(tab, sess, vp, q, faltaram)
            row = tab._series_row(uid) if q["recon"] == "mip3d" else None
            if row is not None and (row.modality or "").upper() == "PT" and getattr(vp, "render3d", None) is not None:
                vp.state.invert = True              # MIP do PET como se lê: captação escura em fundo claro
                vp.update()
        except Exception:  # noqa: BLE001 - um quadro que falha não derruba a etapa
            log.exception("quadro do protocolo %r, etapa %d", sess.nome, i + 1)
        if q["sync"]:
            grupos.setdefault(q["sync"], []).append(vp)
    for vs in grupos.values():
        try:
            tab.hub.link_all(vs, mesmo_espaco=True)
        except Exception:  # noqa: BLE001
            log.debug("sincronia da etapa", exc_info=True)
    sess.indice = i
    if tab.viewports:
        tab._activate(tab.viewports[0])
    tab.hanging_name = sess.nome
    tab.update_reference_lines()
    sincronizar_barra(tab)
    if hasattr(tab, "update_render3d_bar"):
        tab.update_render3d_bar()
    if getattr(tab.active, "mpr_plane", None) is not None and hasattr(tab, "_sync_slab_controls"):
        tab._sync_slab_controls(tab.active)
    msg = f"Etapa {i + 1} de {len(sess.steps)} ({sess.steps[i]['name']}) — protocolo {sess.nome}"
    if faltaram:
        msg += f". Sem série para {len(faltaram)} quadro(s): {', '.join(faltaram[:3])}"
    if getattr(tab, "_fusao_pendente", False):
        msg += ". Fusão: escolha o par no menu do canto do quadro (Fundir com…) ou em Fusão ▸ Escolher fusões"
    tab.status_message.emit(msg)
    if propagar:
        for t in tab.irmaos():
            if getattr(t, "exib", None) is not None:
                t.__dict__.update({k: v for k, v in tab.__dict__.items() if k in ("_pares_fusao", "_pares_ordem", "_pares_perguntados")})
                aplicar_etapa(t, i, propagar=False)
    return achados > 0


def _reconstrucao(vp, q: dict, sufixo: str) -> None:
    """MIP/MinIP/média do quadro já reconstruído: a espessura escolhida ou, com "metade", a metade
    do paciente inteira (a meia mama)."""
    from ipe.imaging.volume import SLAB_MODES
    pl = vp.mpr_plane
    modo = q["recon"] or "mip"
    if q["metade"]:
        idx, mm = metade_do_plano(pl, q["metade"])
        pl.set_slab(mm, modo)
        vp.set_index_silently(idx)
        lado = "direita" if q["metade"] == "direita" else "esquerda"
        vp.series_label = f"Mama {lado}: {SLAB_MODES[modo]}{sufixo}"
    else:
        mm = float(q["slab"] or 10)
        pl.set_slab(mm, modo)
        vp.series_label = f"MPR {pl.name}  {SLAB_MODES[modo]} {mm:.0f} mm{sufixo}"
    vp._qimage_key = None
    vp._load_current()


def metade_do_plano(pl, metade: str) -> tuple[int, float]:
    """(corte do centro, espessura em mm) para o MIP que pega só a metade direita ou esquerda do
    paciente. O meio é o centro do campo de visão, na direção direita-esquerda (x do paciente:
    negativo = direita). O plano precisa andar em x (sagital)."""
    import numpy as np
    n = pl.n
    x0, x1 = float(pl.position(0)[0]), float(pl.position(n - 1)[0])
    if abs(x1 - x0) < 1e-6:
        return n // 2, pl.step_mm * n
    meio = n / 2.0
    # metade "baixa" dos índices é a de x menor (direita do paciente) quando x cresce com o índice
    direita_embaixo = x1 > x0
    quer_baixa = (metade == "direita") == direita_embaixo
    lo, hi = (0, int(np.floor(meio))) if quer_baixa else (int(np.ceil(meio)), n)
    centro = (lo + hi - 1) // 2
    largura = max(1, hi - lo)
    # _extract usa centro ± round(mm / passo / 2): largura - 1 cortes cobrem lo..hi-1
    return centro, max(pl.step_mm, (largura - 1) * pl.step_mm)


#: as Vistas da barra do 3D: (giro, elevação) da câmera
def _vistas() -> dict:
    from ipe.ui.viewer.render3d_view import VISTAS
    return {nome.lower(): (az, el) for nome, az, el in VISTAS}


def _aplicar_vista(tab, vp, vista: str) -> None:
    """De que lado se olha. No 3D é a câmera (como o menu Vistas da barra). Num corte, é o espelho
    que deixa a imagem como ela apareceria olhando daquele lado — só se o corte for daquele plano
    (vista lateral num sagital, frontal num coronal, de cima/baixo num axial)."""
    import numpy as np
    az, el = _vistas()[vista]
    v3 = getattr(vp, "render3d", None)
    if v3 is not None:
        v3.set_view(az, el)
        return
    f = vp.current_frame()
    if f is None or f.orientation is None:
        return
    from ipe.imaging.render3d import rotation
    u, v, d = rotation(az, el)
    o = np.asarray(f.orientation, float)
    linha, coluna = o[:3], o[3:]
    if abs(float(np.dot(np.cross(linha, coluna), d))) < 0.7:
        tab.status_message.emit(f"Vista {vista}: este quadro não é um corte visto desse lado.")
        return
    melhor, nota_m = (0, False, False), -9.0
    for rot in (0, 90, 180, 270):
        for fh in (False, True):
            for fv in (False, True):
                vp.state.rot, vp.state.flip_h, vp.state.flip_v = rot, fh, fv
                tela = vp.display_orientation()
                nota = float(np.dot(tela[:3], u) + np.dot(tela[3:], v)) - 0.001 * (rot / 90 + fh + fv)
                if nota > nota_m:
                    melhor, nota_m = (rot, fh, fv), nota
    vp.set_orientation(*melhor)


def _montar(tab, vp, q: dict, uid: str, frames, chave, sufixo: str, centro) -> str:
    """Do quadro já carregado com a série (ou a fase) até o que o protocolo pede: o plano, a
    reconstrução (espessura, MPR fino, MIP 3D ou VR), a metade, a janela, a cor e a vista.
    Devolve "" ou o aviso para o quadro."""
    recon = q["recon"]
    if recon in H.RECONS_3D:
        # o mesmo 3D do botão 3D: um volume próprio por quadro, com a barra do 3D inteira
        v = tab.abrir_3d_no_quadro(vp, uid, H.RECONS_3D[recon], frames=frames, chave=chave)
        if v is None:
            return f"Não deu para montar o 3D{sufixo}: memória ou volume."
        nome = H.RECON_CURTO[recon]
        if q["metade"]:
            v.r.cut_at(v.r.center, "right" if q["metade"] == "direita" else "left")
            v.title = f"Mama {q['metade']}: {nome}{sufixo}"
        else:
            v.title = f"{nome}{sufixo}"
        vp.series_label = v.title
        _acabamento(tab, vp, q, centro)
        if v.mode == "mip" and not q["window"]:
            _janela_do_mip(v)
        v.refresh(fast=False)
        return ""
    plano = q["plane"]
    if recon and not plano:
        plano = vp.plano_nome() if vp.plano_nome() in ("Axial", "Coronal", "Sagital") else "Axial"
    if plano:
        rotulo = f"Reconstrução {plano}{sufixo}"
        if not tab.plano_no_quadro(vp, uid, plano, frames=frames, chave=chave, rotulo=rotulo):
            return f"Não deu para reconstruir em {plano}{sufixo}: memória ou volume."
        if recon and recon != "mpr" and vp.mpr_plane is not None:
            _reconstrucao(vp, q, sufixo)
        elif vp.mpr_plane is not None:
            vp.series_label = f"MPR {vp.mpr_plane.name}{sufixo}"
        if vp.mpr_plane is not None and hasattr(tab, "registrar_recon"):
            # 0.93: a barra do 3D vale para esta reconstrução, que vira 3D quando ele mexer nela
            tab.registrar_recon(vp, uid, frames, chave)
    elif sufixo:
        vp.series_label = f"{vp.series_label}{sufixo}"
    _acabamento(tab, vp, q, centro)
    return ""


def _janela_do_mip(v) -> None:
    """Janela do MIP 3D tirada da própria projeção (do fundo ao realce), e não da janela do corte:
    o MIP junta o máximo de cada raio e estouraria a janela de um corte."""
    import numpy as np
    try:
        px = np.asarray(v.image().pixels, float)
        dentro = px[px > float(np.percentile(px, 5))]
        if dentro.size < 16:
            return
        lo, hi = float(np.percentile(dentro, 1)), float(np.percentile(dentro, 99.9))
        if hi > lo:
            v.lo, v.hi = lo, hi
    except Exception:  # noqa: BLE001
        log.debug("janela do MIP 3D", exc_info=True)


def _fundir(tab, sess, vp, q: dict, faltaram: list) -> None:
    """0.100.149: a sobreposição do quadro (ex.: PET sobre a TC), com a janela (em SUV), a cor e a opacidade."""
    if not q["fusao"] or getattr(vp, "render3d", None) is not None or not vp.frames:
        return
    # 0.100.156: a fusão não é mais automática — vale o PAR que o usuário escolheu (menu do canto ▸ Fundir com…, ou
    # Fusão ▸ Escolher fusões). Sem escolha para esta série de base, o quadro fica sem fusão e a etapa avisa.
    base = tab._source_series(vp)
    uid = (getattr(tab, "_pares_fusao", {}) or {}).get(base)
    if uid is None:
        tab._fusao_pendente = True
        return
    fu = tab.set_fusion(vp, uid)
    if fu is None:
        return
    if q["fusao_cor"]:
        fu.cmap = q["fusao_cor"]
    if q["fusao_alfa"]:
        fu.alpha = q["fusao_alfa"] / 100.0
    if q["fusao_janela"]:
        try:
            lo, hi = (float(x.replace(",", ".")) for x in q["fusao_janela"].split("/", 1))
            fu.set_janela(lo, hi)
        except ValueError:
            log.info("janela da fusão %r não entendida", q["fusao_janela"])
    fu.changed()
    vp._fusion_cache = None
    vp.update()
    tab._sync_fusion_bar()


def _acabamento(tab, vp, q: dict, centro) -> None:
    _janela(vp, q["window"], tab.settings)
    if q["cmap"]:
        vp.set_colormap(q["cmap"])
    if not q["metade"] and getattr(vp, "render3d", None) is None:
        _posicao(vp, q["pos"], centro)
    if q["vista"]:
        _aplicar_vista(tab, vp, q["vista"])
    vp.update()


def _quadro_da_fase(tab, sess, vp, q: dict, centro) -> str:
    """Quadro que pede uma fase da dinâmica (e, talvez, o MIP de meia mama). Devolve "" quando
    montou, ou o aviso para o quadro."""
    cand = [c for c in sess.candidatos(tab, q["prior"]) if tab.grupo_dinamico_de(c[0]) is not None]
    uid = H.escolher_serie(q["series"], cand, set())
    onde = " no exame anterior" if q["prior"] else ""
    if uid is None:
        return f"Dinâmica não encontrada{onde}:\n{q['series'].replace('|', ' ou ')}"
    gid, _f = tab.grupo_dinamico_de(uid)
    g = tab.groups[gid]
    phases, rotulos = tab._group_phases(g)
    k = H.fase_indice(q["fase"], len(phases))
    if k is None:
        return f"A dinâmica tem {len(phases)} fase(s); falta: {H.fase_texto(q['fase'])}."
    sufixo = f" — {H.fase_texto(q['fase'])}"
    tab._load_group(vp, gid, k)
    separadas = not g.get("fases") and k < len(g.get("series_uids") or [])
    serie = g["series_uids"][k] if separadas else g["series_uids"][0]
    chave = f"etapa:{serie}" if separadas else f"etapa:fase:{gid}:{k}"
    if not q["plane"] and not q["recon"]:
        vp.series_label = f"{vp.series_label}{sufixo}"
        _acabamento(tab, vp, q, centro)
        return ""
    return _montar(tab, vp, q, serie, phases[k], chave, sufixo, centro)


def _etapa_dinamica(tab, sess, i: int, din: dict, propagar: bool) -> bool:
    """Etapa que abre a avaliação dinâmica (0.94) — o mesmo do botão Dinâmica, sem a janela: as fases
    vêm da dinâmica do exame (a série do protocolo, ou a detecção automática) e os parâmetros são os
    pré-configurados (ou os últimos usados, se ele escolheu assim); o layout dos mapas é o da etapa."""
    from ipe.ui.viewer import dinamica_config as DC
    from ipe.ui.viewer.dynamic import DynamicDialog
    pre = None
    cand = [c for c in sess.candidatos(tab, False) if tab.grupo_dinamico_de(c[0]) is not None]
    uid = H.escolher_serie(din["series"], cand, set())
    if uid is not None:
        gid, _f = tab.grupo_dinamico_de(uid)
        g = tab.groups[gid]
        pre = list(g["series_uids"][:1] if g.get("fases") else g["series_uids"])
    previous = DC.parametros_iniciais(tab.settings)
    # o layout é o da etapa: pelo nome (0.99.9), ou pelo número dos protocolos gravados antes disso
    lay = DC.escolher(tab.settings, din.get("layout", 0), din.get("layout_nome", ""))
    previous["layout"] = DC.nomes(tab.settings).index(lay["nome"])
    previous["layout_nome"] = lay["nome"]
    dlg = DynamicDialog(tab, pre, previous)
    dset, params = dlg.dset, dlg.params()
    dlg.deleteLater()
    nota = ""
    if dset is None:
        nota = "Avaliação dinâmica: as fases da dinâmica não foram encontradas neste exame."
    elif not params["pre"] < params["early"] <= params["late"]:
        nota = "Avaliação dinâmica: a fase inicial precisa vir depois do pré-contraste."
    ok = False
    if not nota:
        try:
            ok = tab.start_dynamic(dset, params)
        except Exception:  # noqa: BLE001
            log.exception("dinâmica da etapa")
        if not ok:
            nota = "Avaliação dinâmica: não foi possível calcular os mapas."
    sess.indice = i
    tab.hanging_name = sess.nome
    sincronizar_barra(tab)
    if nota:
        tab.set_layout(1, 1)
        vp = tab.viewports[0]
        vp.clear()
        vp.empty_note = nota
        tab.status_message.emit(nota)
    else:
        tab.status_message.emit(f"Etapa {i + 1} de {len(sess.steps)} ({sess.steps[i]['name']}) — avaliação "
                                f"dinâmica, protocolo {sess.nome}")
    if propagar:
        for t in tab.irmaos():
            if getattr(t, "exib", None) is not None:
                aplicar_etapa(t, i, propagar=False)
    return ok


def passo(tab, d: int) -> None:
    sess = getattr(tab, "exib", None)
    if sess is None:
        return
    novo = sess.indice + d
    if not 0 <= novo < len(sess.steps):
        tab.status_message.emit("Esta é a última etapa." if d > 0 else "Esta é a primeira etapa.")
        return
    aplicar_etapa(tab, novo)


def encerrar(tab) -> None:
    tab.exib = None
    sincronizar_barra(tab)


# ------------------------------------------------------------------ gravar a tela como etapa
def gravar_tela(tab) -> dict:
    """A etapa que reproduz o que está na tela agora: layout e, por quadro, série, plano, MIP,
    janela, cor e sincronia. É o jeito rápido de montar um protocolo: arrumar e gravar."""
    rows, cols = tab._layout
    presets = tab.settings.get("viewer.wl_presets", {}) or {}
    grupos: dict[int, int] = {}
    cells = []
    for vp in tab.viewports[: rows * cols]:
        uid = tab._source_series(vp) if vp.frames else None
        s = tab._series_row(uid) if uid else None
        if s is None:
            cells.append(H.quadro(""))
            continue
        serie = (s.description or "").strip() or (s.modality or "")
        q = {"series": serie, "prior": s.study_uid != tab.study_uid}
        from ipe.imaging.volume import MPRPlane
        plano = getattr(vp, "mpr_plane", None)
        if isinstance(plano, MPRPlane) and plano.name in ("Axial", "Coronal", "Sagital"):
            q["plane"] = plano.name
            if float(getattr(plano, "slab_mm", 0) or 0) > 0:
                q["recon"] = plano.mode
                q["slab"] = float(plano.slab_mm)
            else:
                q["recon"] = "mpr"
        v3 = getattr(vp, "render3d", None)
        if v3 is not None and v3.mode in ("mip", "vr"):
            q["recon"] = "mip3d" if v3.mode == "mip" else "vr"
            q["vista"] = next((nome for nome, (az, el) in _vistas().items()
                               if abs((v3.az - az + 180) % 360 - 180) < 1 and abs(v3.el - el) < 1), "")
        if vp.state.window_set:
            w, lv = float(vp.state.width), float(vp.state.level)
            chave = next((k for k, (_n, pw, pl) in presets.items()
                          if abs(float(pw) - w) < 0.5 and abs(float(pl) - lv) < 0.5), "")
            q["window"] = chave or f"{w:g}/{lv:g}"
        if vp.state.cmap:
            q["cmap"] = vp.state.cmap
        g = tab.hub.group_of(vp)
        if g is not None:
            q["sync"] = grupos.setdefault(g, len(grupos) + 1)
        cells.append(H.quadro(q))
    return H.etapa({"name": "Etapa", "rows": rows, "cols": cols, "cells": cells})


def salvar_etapa(settings, etapa: dict, nome_proto: str, modalidade: str = "", descricao: str = "",
                 substituir: int | None = None) -> dict:
    """Grava `etapa` no protocolo `nome_proto` (cria o protocolo se não existir). Devolve o protocolo."""
    protos = [dict(p) for p in H.protocols(settings)]
    proto = next((p for p in protos if p.get("name") == nome_proto), None)
    if proto is None:
        proto = {"name": nome_proto, "modality": modalidade.upper(), "description": descricao,
                 "enabled": True, "prior": False, "steps": []}
        # 0.100.179: o protocolo novo com regra própria vem antes dos genéricos da mesma modalidade (vale o 1º)
        protos.insert(0, proto) if descricao else protos.append(proto)
    novo = H.convertido(proto)
    passos = list(novo.get("steps") or [])
    if not H.tem_etapas(proto) and not proto.get("layout") and not proto.get("cells"):
        passos = []
    if substituir is not None and 0 <= substituir < len(passos):
        passos[substituir] = etapa
    else:
        passos.append(etapa)
    novo["steps"] = passos
    protos[protos.index(proto)] = novo
    settings.set("hanging_protocols", protos)
    settings.save()
    return novo


# ------------------------------------------------------------------ escolher e lembrar (0.100.179)
CHAVE_BARRA = "viewer.barra_protocolo"


def mods_do_exame(tab) -> set:
    return {s.modality for s in tab.series if s.study_uid == tab.study_uid and s.modality
            and s.modality not in ("SR", "PR", "KO", "SEG")}


def padrao_sugerido(tab) -> str:
    """O que o protocolo novo procura na descrição do exame para repetir em exames iguais: a descrição do exame
    (sem números e datas) e, quando o arquivo diz, a parte do corpo. Ex.: "RM MAMAS|MAMA"."""
    import re
    desc = (tab.study_info.get("description", "") or "").upper().strip()
    desc = re.sub(r"\b\d+([.,/-]\d+)*\b", " ", desc)
    desc = " ".join(desc.split())
    partes = [desc] if desc else []
    try:
        uid = next((s.series_uid for s in tab.series if s.study_uid == tab.study_uid and s.num_images), None)
        inst = tab.repo.instances_for_series(uid) if uid else []
        if inst:
            import pydicom
            ds = pydicom.dcmread(inst[0]["path"], stop_before_pixels=True, force=True)
            corpo = str(ds.get("BodyPartExamined", "") or "").upper().strip()
            if corpo and corpo not in desc:
                partes.append(corpo)
    except Exception:  # noqa: BLE001
        log.debug("parte do corpo para o protocolo", exc_info=True)
    return "|".join(partes)


def protocolos_para(tab) -> tuple[list, list]:
    """(os protocolos da modalidade do exame, os outros) — fora a mamografia, que tem a barra própria."""
    mods = {m.upper() for m in mods_do_exame(tab)}
    deste, outros = [], []
    for p in H.protocols(tab.settings):
        m = str(p.get("modality", "")).upper()
        if m in H.SEM_PROTOCOLO_GENERICO:
            continue
        (deste if m in mods else outros).append(p)
    return deste, outros


def escolher(tab, proto: dict) -> bool:
    """Abre o exame no protocolo escolhido (com etapas ou antigo, de um quadro só)."""
    ok = iniciar(tab, H.convertido(proto), tab.monitor_idx, tab.mg_telas)
    if not ok:
        tab.status_message.emit(tr("O protocolo “{}” não achou séries deste exame.").format(proto.get("name", "")))
        sincronizar_barra(tab)
    return ok


def combina_sozinho(tab, nome: str) -> bool:
    """O protocolo `nome` já é o que este exame abre sozinho?"""
    p = H.find_protocol(tab.settings, mods_do_exame(tab), tab.study_info.get("description", ""))
    return p is not None and p.get("name") == nome


def lembrar_para_exames_iguais(tab, nome: str) -> dict | None:
    """Faz o protocolo `nome` abrir sozinho em exames como este: acrescenta a descrição sugerida às do protocolo e
    o põe antes dos outros da mesma modalidade."""
    protos = [dict(p) for p in H.protocols(tab.settings)]
    p = next((x for x in protos if x.get("name") == nome), None)
    if p is None:
        return None
    sugerido = padrao_sugerido(tab)
    atuais = [x.strip() for x in str(p.get("description", "") or "").split("|") if x.strip()]
    if atuais:
        for x in sugerido.split("|"):
            if x and x.upper() not in [a.upper() for a in atuais]:
                atuais.append(x)
        p["description"] = "|".join(atuais)
    mods = mods_do_exame(tab)
    if not p.get("modality") or str(p.get("modality")).upper() not in {m.upper() for m in mods}:
        p["modality"] = next(iter(sorted(mods)), p.get("modality", ""))
    p["enabled"] = True
    protos = [x for x in protos if x.get("name") != nome]
    protos.insert(0, p)
    tab.settings.set("hanging_protocols", protos)
    tab.settings.save()
    return p


# ------------------------------------------------------------------ barra
class EtapasBar(QToolBar):
    """Barra do protocolo de exibição (0.88; 0.100.179: em todo exame). O nome do protocolo é um botão: escolher
    outro, nenhum, criar um novo a partir da tela e fazê-lo abrir sozinho em exames iguais."""

    def __init__(self, tab):
        super().__init__()
        from PySide6.QtWidgets import QMenu, QToolButton
        self.tab = tab
        self.setStyleSheet("QToolBar{background:#1f2c33;color:#ddd;spacing:6px}QLabel{color:#ddd}"
                           "QToolButton{color:#e8e8e8;padding:2px 6px}QToolButton:hover{background:#2f4450}")
        self.b_proto = QToolButton()
        self.b_proto.setPopupMode(QToolButton.InstantPopup)
        self.b_proto.setStyleSheet("QToolButton{font-weight:bold;color:#9fd4ff;padding:0 6px}"
                                   "QToolButton::menu-indicator{subcontrol-position:right center}")
        self.m_proto = QMenu(self.b_proto)
        self.m_proto.aboutToShow.connect(self._encher_menu)
        self.b_proto.setMenu(self.m_proto)
        self.b_proto.setToolTip("Protocolo de exibição: clique para escolher outro, criar um novo ou sair")
        self.addWidget(self.b_proto)
        self.l_etapa = QLabel(" etapa:")
        self.a_l_etapa = self.addWidget(self.l_etapa)
        self.c_step = QComboBox()
        self.c_step.setMinimumWidth(240)
        self.c_step.activated.connect(self._escolheu)
        self.a_combo = self.addWidget(self.c_step)
        self.a_setas = []
        for texto, dica, d in (("◀", "Etapa anterior (←)", -1), ("▶", "Próxima etapa (→)", 1)):
            a = self.addAction(texto)
            a.setToolTip(dica)
            a.triggered.connect(lambda _=False, k=d: passo(tab, k))
            self.a_setas.append(a)
        self.addSeparator()
        self.a_gravar = self.addAction("Gravar a tela como etapa…")
        self.a_gravar.setToolTip("Grava o que está na tela agora (layout, séries, planos, MIP, janela, cor) como uma "
                                 "etapa deste protocolo, ou de um protocolo novo")
        self.a_gravar.triggered.connect(lambda: tab.gravar_tela_como_etapa())
        self.a_lembrar = self.addAction("Usar sempre em exames como este")
        self.a_lembrar.setToolTip("Este protocolo passa a abrir sozinho em exames com a mesma descrição")
        self.a_lembrar.triggered.connect(self._lembrar)
        a = self.addAction("Editar protocolos…")
        a.triggered.connect(lambda: tab.editar_protocolos())
        self.a_sair = self.addAction("Sair do protocolo")
        self.a_sair.setToolTip("Deixa os quadros como estão; a barra continua, para escolher outro protocolo")
        self.a_sair.triggered.connect(lambda: encerrar(tab))
        self.setVisible(False)

    # -------------------------------------------------------------- o menu do nome
    def _encher_menu(self) -> None:
        from PySide6.QtGui import QAction
        m = self.m_proto
        m.clear()
        sess = getattr(self.tab, "exib", None)
        atual = sess.nome if sess is not None else ""
        deste, outros = protocolos_para(self.tab)
        if hasattr(m, "addSection"):
            m.addSection(tr("Para este exame"))
        if not deste:
            a = QAction(tr("Nenhum protocolo desta modalidade"), m)
            a.setEnabled(False)
            m.addAction(a)
        for p in deste:
            self._item(m, p, atual)
        if outros:
            sub = m.addMenu(tr("Outros protocolos"))
            for p in outros:
                self._item(sub, p, atual)
        m.addSeparator()
        a = m.addAction(tr("Novo protocolo a partir da tela…"))
        a.triggered.connect(lambda: self.tab.gravar_tela_como_etapa(novo=True))
        if sess is not None and not combina_sozinho(self.tab, atual):
            a = m.addAction(tr("Usar “{}” sempre em exames como este").format(atual))
            a.triggered.connect(self._lembrar)
        a = m.addAction(tr("Editar protocolos…"))
        a.triggered.connect(lambda: self.tab.editar_protocolos())
        if sess is not None:
            a = m.addAction(tr("Nenhum (sair do protocolo)"))
            a.triggered.connect(lambda: encerrar(self.tab))
        m.addSeparator()
        a = m.addAction(tr("Esconder esta barra quando o exame não tiver protocolo"))
        a.triggered.connect(self._esconder)

    def _item(self, menu, p: dict, atual: str) -> None:
        nome = p.get("name", "") or "Protocolo"
        n = len(H.etapas(p))
        rot = nome + (f"  ({n} {tr('etapas')})" if n > 1 else "")
        a = menu.addAction(rot)
        a.setCheckable(True)
        a.setChecked(nome == atual)
        if not p.get("enabled", True):
            a.setText(rot + f" — {tr('desligado')}")
        a.triggered.connect(lambda _=False, pp=p: escolher(self.tab, pp))

    def _lembrar(self) -> None:
        sess = getattr(self.tab, "exib", None)
        if sess is None:
            return
        p = lembrar_para_exames_iguais(self.tab, sess.nome)
        if p is not None:
            self.tab.status_message.emit(tr("“{}” vai abrir sozinho em exames como este ({}).").format(
                sess.nome, p.get("description") or p.get("modality", "")))
        self.sync()

    def _esconder(self) -> None:
        self.tab.settings.set(CHAVE_BARRA, False)
        try:
            self.tab.settings.save()
        except Exception:  # noqa: BLE001
            pass
        self.tab.status_message.emit(tr("A barra volta em Configurações ▸ Visualizador ▸ Barra do protocolo."))
        self.sync()

    def _escolheu(self, i: int) -> None:
        sess = getattr(self.tab, "exib", None)
        if sess is not None and 0 <= i < len(sess.steps):
            aplicar_etapa(self.tab, i)

    def sync(self) -> None:
        tab = self.tab
        sess = getattr(tab, "exib", None)
        mg = getattr(tab, "mg_session", None) is not None or "MG" in mods_do_exame(tab)
        sempre = bool(tab.settings.get(CHAVE_BARRA, True)) and bool(getattr(tab, "study_uid", ""))
        self.setVisible(sess is not None or (sempre and not mg and not getattr(tab, "_em_reuniao", False)))
        tem = sess is not None
        self.a_l_etapa.setVisible(tem)
        self.a_combo.setVisible(tem)
        for a in self.a_setas:
            a.setVisible(tem)
        self.a_sair.setVisible(tem)
        self.a_lembrar.setVisible(tem and not combina_sozinho(tab, sess.nome))
        if not tem:
            self.b_proto.setText(f"{tr('Protocolo')}: {tr('nenhum — escolher')} ")
            self.a_gravar.setText(tr("Gravar a tela como etapa…"))
            return
        self.b_proto.setText(f"{tr('Protocolo')}: {sess.nome} ")
        self.c_step.blockSignals(True)
        self.c_step.clear()
        for k, st in enumerate(sess.steps):
            self.c_step.addItem(f"{k + 1}. {st['name']}")
        self.c_step.setCurrentIndex(sess.indice)
        self.c_step.blockSignals(False)


def sincronizar_barra(tab) -> None:
    barra = getattr(tab, "etapas_bar", None)
    if barra is not None:
        barra.sync()
