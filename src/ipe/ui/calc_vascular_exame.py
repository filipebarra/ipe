"""Calcificações vasculares da mama de um exame (0.100.51): medir, ver nas imagens, graduar e mandar ao laudo.

Pedido dele (15/11/2026): identificar as calcificações vasculares na mamografia, com o mesmo jeito da densidade — a
rede mede, ele revisa e confirma, tudo fica guardado para validar. Graus combinados: **ausente, leve, moderada,
acentuada** (a escala de pontos vem depois da validação).

A rede (SCU-Net, `ai/calc_vascular.py`) mede todas as imagens 2D do exame (0.100.52: também as repetidas, as outras
incidências, a compressão localizada e a ampliação); a janela mostra um quadro por incidência, que rola entre as
imagens dela (◀ ▶ ou a rodinha), com o que foi marcado (contorno branco e setas numeradas por vaso), a área por mama e a sugestão provisória de grau (pela área dos trechos alongados). O grau é
do médico: a sugestão vem marcada de saída, ele troca se discordar e confirma.
"""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QRectF, Qt, QThread, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from ipe.ai import calc_vascular as C
from ipe.core.i18n import tr

log = logging.getLogger(__name__)

ROTULO_VISTA = {"R-CC": "CC direita", "L-CC": "CC esquerda", "R-MLO": "MLO direita", "L-MLO": "MLO esquerda"}
LADO = {"R": "direita", "L": "esquerda"}


class Medidor(QThread):
    pronto = Signal(str, object, str)            # study_uid, medida (ou None), erro

    def __init__(self, repo, study_uid: str, dados=None, parent=None) -> None:
        super().__init__(parent)
        self.repo, self.uid, self.dados = repo, study_uid, dados
        self.stop = threading.Event()

    def run(self) -> None:  # noqa: D102
        try:
            m = C.medir_exame(self.repo, self.uid, self.dados, self.stop.is_set)
            try:
                C.guardar_medida(self.repo, self.uid, m)
                m = C.guardada(self.repo, self.uid) or m
            except Exception as e:  # noqa: BLE001 - não guardar não pode esconder a medida
                log.info("calcificação vascular: não guardei a medida: %s", e)
                m.setdefault("avisos", []).append(
                    f"A medida não foi guardada no exame ({e}). Num servidor central, atualize o servidor para a "
                    "mesma versão deste computador.")
            self.pronto.emit(self.uid, m, "")
        except InterruptedError:
            self.pronto.emit(self.uid, None, "interrompida")
        except Exception as e:  # noqa: BLE001
            log.debug("calcificação vascular do exame", exc_info=True)
            self.pronto.emit(self.uid, None, str(e))


def resumo_curto(m: dict) -> str:
    if m.get("aviso"):
        return tr("a rede não rodou ({})").format(tr(m["aviso"]))
    g = m.get("grau") or m.get("sugestao")
    a = m.get("area_mm2")
    partes = [tr(C.NOMES[g]) if g else tr("sem sugestão")]
    if a is not None:
        partes.append(f"{a:.0f} mm²")
    return " · ".join(partes)


def _pixmap(rgb) -> QPixmap:
    h, w, _ = rgb.shape
    img = QImage(rgb.tobytes(), w, h, 3 * w, QImage.Format_RGB888)
    return QPixmap.fromImage(img.copy())


def rotulo(chave: str) -> str:
    if chave in ROTULO_VISTA:
        return tr(ROTULO_VISTA[chave])
    lado, _, inc = chave.partition("-")
    return f"{inc} {tr(LADO.get(lado, lado))}"


def _borda(m):
    dentro = m.copy()
    dentro[1:, :] &= m[:-1, :]
    dentro[:-1, :] &= m[1:, :]
    dentro[:, 1:] &= m[:, :-1]
    dentro[:, :-1] &= m[:, 1:]
    return m & ~dentro


def camada(ia, manual=None):
    """O que a rede marcou (vermelho) e o que foi acrescentado à mão (verde), em 1/ESCALA, numa QImage
    transparente para desenhar por cima. None se não há nada."""
    import numpy as np
    if manual is None:
        manual = np.zeros_like(ia)
    if not (ia.any() or manual.any()):
        return None
    rgba = np.zeros(ia.shape + (4,), np.uint8)
    rgba[ia] = (255, 60, 60, 70)
    rgba[_borda(ia)] = (255, 40, 40, 255)
    rgba[manual] = (40, 230, 90, 255)
    h, w = ia.shape
    return QImage(rgba.tobytes(), w, h, 4 * w, QImage.Format_RGBA8888).copy()


def camada_da_mascara(vista: dict):
    if not (vista.get("mascara") and vista.get("forma")):
        return None
    try:
        ia, manual = C.mascaras_da_vista(vista)
        return camada(ia & ~manual, manual)
    except Exception:  # noqa: BLE001
        log.debug("camada da calcificação vascular", exc_info=True)
        return None


class EditorVasos:
    """Editar as marcações de uma imagem na imagem grande: acrescentar (clique no início e no fim de cada
    calcificação), apagar uma inteira (clique nela), borracha (arrastar), desfazer. Cada mudança refaz a área, a
    sugestão e as escalas do exame e guarda."""

    FERRAMENTAS = [
        ("acrescentar", "Acrescentar", "Clique no início e depois no fim da calcificação (uma linha verde)"),
        ("apagar", "Apagar", "Clique numa calcificação para apagá-la inteira"),
        ("borracha", "Borracha", "Arraste sobre a marcação para apagar só um pedaço (corrigir o traçado)"),
    ]

    def __init__(self, janela, v: dict) -> None:
        self.janela, self.id = janela, v.get("sop") or v["chave"]
        self.passo = float(v.get("passo_mm") or 0.1)
        self.ia, self.manual = C.mascaras_da_vista(v)
        self.ia &= ~self.manual
        self.pilha: list = []
        self.inicio: tuple | None = None
        self.cursor: tuple | None = None
        self.ferramenta = ""
        self.dialogo = None
        self._camada = camada(self.ia, self.manual)

    def pintar(self, p, px) -> None:
        from PySide6.QtCore import QPointF

        from ipe.ui.imagem_ampliada import caneta
        if self._camada is not None:
            p.drawImage(QRectF(0, 0, self._camada.width() * C.ESCALA, self._camada.height() * C.ESCALA),
                        self._camada)
        if self.inicio is not None:
            p.setPen(caneta("#28e65a", 2, px))
            p.drawEllipse(QPointF(*self.inicio), 4 * px, 4 * px)
            if self.cursor is not None and self.ferramenta == "acrescentar":
                p.drawLine(QPointF(*self.inicio), QPointF(*self.cursor))
        if self.cursor is not None and self.ferramenta == "borracha":
            p.setPen(caneta("#ffffff", 1, px))
            r = 1.5 / self.passo
            p.drawEllipse(QPointF(*self.cursor), r, r)

    def _guardar_desfazer(self) -> None:
        self.pilha.append((self.ia.copy(), self.manual.copy()))
        del self.pilha[:-30]

    def mouse(self, ferramenta: str, tipo: str, x: float, y: float) -> None:
        self.ferramenta = ferramenta
        self.cursor = (x, y)
        if ferramenta != "acrescentar":
            self.inicio = None
        if ferramenta == "acrescentar" and tipo == "aperta":
            if self.inicio is None:
                self.inicio = (x, y)
                self._avisar(tr("Agora clique no fim da calcificação."))
            else:
                self._guardar_desfazer()
                self.manual = C.acrescentar(self.manual, *self.inicio, x, y)
                self.inicio = None
                self.aplicar()
        elif ferramenta == "apagar" and tipo == "aperta":
            ia, manual, ok = C.apagar_em(self.ia, self.manual, x, y, self.passo)
            if ok:
                self._guardar_desfazer()
                self.ia, self.manual = ia, manual
                self.aplicar()
            else:
                self._avisar(tr("Nenhuma marcação perto do clique."))
        elif ferramenta == "borracha":
            if tipo == "aperta":
                self._guardar_desfazer()
            if tipo in ("aperta", "arrasta"):
                self.ia, self.manual = C.borracha(self.ia, self.manual, x, y, self.passo)
                self._camada = camada(self.ia, self.manual)
            elif tipo == "solta":
                self.aplicar()

    def desfazer(self) -> None:
        if not self.pilha:
            return
        self.ia, self.manual = self.pilha.pop()
        self.inicio = None
        self.aplicar()

    def aplicar(self) -> None:
        self._camada = camada(self.ia, self.manual)
        v = self.janela.editar(self.id, self.ia, self.manual)
        if v is not None:
            self._avisar(tr("Nesta imagem: {} mm² (estimado depois da edição)").format(f"{v['area_mm2']:.0f}"))
        if self.dialogo is not None:
            self.dialogo.atualizar()

    def _avisar(self, texto: str) -> None:
        if self.dialogo is not None:
            self.dialogo.avisar(texto)


class QuadroIncidencia(QWidget):
    """As imagens de uma incidência (repetição, compressão localizada, ampliação…), uma de cada vez: ◀ ▶ ou a
    rodinha do mouse sobre a imagem."""

    def __init__(self, chave: str, imagens: list[dict], inicio: int = 0, parent=None) -> None:
        super().__init__(parent)
        self.chave, self.imagens, self.i = chave, imagens, max(0, min(inicio, len(imagens) - 1))
        self._cache: dict[int, QPixmap] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        self.imagem = QLabel()
        self.imagem.setAlignment(Qt.AlignCenter)
        self.imagem.setMinimumSize(200, 240)
        self.imagem.setStyleSheet("background:black; color:gray")
        self.imagem.setToolTip(tr("Duplo clique: abre a imagem grande (zoom, mover, janela e lupa)"))
        self.imagem.mouseDoubleClickEvent = lambda ev: self.ampliar()
        lay.addWidget(self.imagem, 1)
        linha = QHBoxLayout()
        self.bt_ant = QPushButton("◀")
        self.bt_prox = QPushButton("▶")
        for b in (self.bt_ant, self.bt_prox):
            b.setFixedWidth(28)
        self.bt_ant.clicked.connect(lambda: self.ir(-1))
        self.bt_prox.clicked.connect(lambda: self.ir(1))
        self.legenda = QLabel("")
        self.legenda.setAlignment(Qt.AlignCenter)
        self.legenda.setWordWrap(True)
        linha.addWidget(self.bt_ant)
        linha.addWidget(self.legenda, 1)
        linha.addWidget(self.bt_prox)
        lay.addLayout(linha)
        self.mostrar()

    def ir(self, passo: int) -> None:
        if len(self.imagens) > 1:
            self.i = (self.i + passo) % len(self.imagens)
            self.mostrar()

    def wheelEvent(self, ev) -> None:  # noqa: D102, N802
        self.ir(1 if ev.angleDelta().y() < 0 else -1)
        ev.accept()

    def atual(self) -> dict | None:
        return self.imagens[self.i] if self.imagens else None

    def ampliar(self):
        """A imagem da tela, grande, com o que a rede achou por cima; na janela do exame, editável (0.100.198)."""
        v = self.atual()
        if v is None or not v.get("caminho"):
            return None
        janela = getattr(self, "janela", None)
        if janela is not None:
            return janela.ampliar(self.chave, v)
        from ipe.ui import imagem_ampliada as A
        camada = camada_da_mascara(v)

        def pintar(p, px) -> None:
            if camada is not None:
                p.drawImage(QRectF(0, 0, camada.width() * C.ESCALA, camada.height() * C.ESCALA), camada)
        d = A.abrir(self, v["caminho"], v.get("tipo", "2D"), rotulo(self.chave) + " — " + tr(
            "Calcificação vascular da mama"), pintar if camada is not None else None)
        self._ampliada = d
        return d

    def trocar_imagem(self, v_nova: dict) -> None:
        """Depois de editar: a imagem com as medidas novas (mesmo arquivo)."""
        for i, v in enumerate(self.imagens):
            if (v.get("sop") or v["chave"]) == (v_nova.get("sop") or v_nova["chave"]):
                self.imagens[i] = dict(v_nova, caminho=v.get("caminho"))
                self._cache.pop(i, None)
        self.mostrar()

    def mostrar(self) -> None:
        varias = len(self.imagens) > 1
        self.bt_ant.setVisible(varias)
        self.bt_prox.setVisible(varias)
        v = self.atual()
        if v is None:
            self.imagem.setPixmap(QPixmap())
            self.imagem.setText(tr("sem esta incidência"))
            self.legenda.setText(rotulo(self.chave))
            return
        partes = [rotulo(self.chave) + (f" ({self.i + 1}/{len(self.imagens)})" if varias else ""),
                  f"{v.get('area_mm2', 0):.0f} mm²"]
        if v.get("modificadores"):
            partes.append(", ".join(tr(x) for x in v["modificadores"]) + " — " + tr("fora da conta"))
        if v.get("serie"):
            partes.append(v["serie"])
        self.legenda.setText(" · ".join(partes))
        if self.i not in self._cache:
            try:
                import pydicom
                if not v.get("caminho"):
                    raise FileNotFoundError(tr("imagem não encontrada"))
                self._cache[self.i] = _pixmap(C.previa(pydicom.dcmread(v["caminho"], force=True), v, 420))
            except Exception as e:  # noqa: BLE001
                log.debug("prévia da calcificação vascular", exc_info=True)
                self.imagem.setPixmap(QPixmap())
                self.imagem.setText(str(e))
                return
        pm = self._cache[self.i]
        self.imagem.setPixmap(pm.scaled(max(200, self.imagem.width()), max(240, self.imagem.height()),
                                        Qt.KeepAspectRatio, Qt.SmoothTransformation))


class CalcVascularJanela(QDialog):
    def __init__(self, tab, parent=None, dados=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Calcificações vasculares da mama"))
        self.tab, self.dados = tab, dados
        self.repo = tab.repo
        vp = getattr(tab, "active", None)
        self.uid = (vp.study_uid if vp is not None and getattr(vp, "study_uid", "") else "") or tab.study_uid
        from ipe.ui.viewer.estado_analise import usuario_atual
        self.usuario = usuario_atual()
        self.medida: dict | None = None
        self.medidor: Medidor | None = None

        lay = QVBoxLayout(self)
        self.lb_estado = QLabel("")
        from ipe.ai import validacao as VAL                 # 0.100.184: aviso pequeno, sem destaque
        if VAL.nao_validada("calc_vascular"):
            lay.addWidget(VAL.rotulo("calc_vascular", self))
        self.lb_estado.setWordWrap(True)
        lay.addWidget(self.lb_estado)
        self.barra = QProgressBar()
        self.barra.setRange(0, 0)
        self.barra.setVisible(False)
        lay.addWidget(self.barra)

        # um quadro por incidência (as quatro de rotina e as outras que houver); cada um rola entre as imagens dela
        self.grade = QGridLayout()
        self.quadros: dict[str, QuadroIncidencia] = {}
        lay.addLayout(self.grade, 1)

        self.lb_rede = QLabel("")
        self.lb_rede.setTextFormat(Qt.RichText)
        self.lb_rede.setWordWrap(True)
        lay.addWidget(self.lb_rede)
        # 0.100.55: as escalas publicadas, estimadas pelo que a rede marcou
        self.lb_escalas = QLabel("")
        self.lb_escalas.setTextFormat(Qt.RichText)
        self.lb_escalas.setWordWrap(True)
        lay.addWidget(self.lb_escalas)
        self.lb_avisos = QLabel("")
        self.lb_avisos.setWordWrap(True)
        self.lb_avisos.setStyleSheet("color:#b8860b")
        lay.addWidget(self.lb_avisos)

        lay.addWidget(QLabel("<b>" + tr("Seu grau") + "</b>"))
        self.grupo = QButtonGroup(self)
        linha = QHBoxLayout()
        self.radios: dict[str, QRadioButton] = {}
        for g in C.GRAUS:
            rb = QRadioButton(tr(C.NOMES[g]))
            self.grupo.addButton(rb)
            linha.addWidget(rb)
            self.radios[g] = rb
        linha.addStretch(1)
        lay.addLayout(linha)
        self.lb_confirmado = QLabel("")
        self.lb_confirmado.setStyleSheet("color:gray")
        lay.addWidget(self.lb_confirmado)

        botoes = QHBoxLayout()
        self.bt_medir = QPushButton(tr("Medir de novo"))
        self.bt_medir.clicked.connect(self.medir)
        self.bt_ok = QPushButton(tr("Confirmar"))
        self.bt_ok.clicked.connect(lambda: self.confirmar(False))
        self.bt_laudo = QPushButton(tr("Confirmar e mandar ao laudo"))
        self.bt_laudo.clicked.connect(lambda: self.confirmar(True))
        fechar = QPushButton(tr("Fechar"))
        fechar.clicked.connect(self.close)
        botoes.addWidget(self.bt_medir)
        botoes.addStretch(1)
        botoes.addWidget(self.bt_ok)
        botoes.addWidget(self.bt_laudo)
        botoes.addWidget(fechar)
        lay.addLayout(botoes)
        self.resize(760, 900)

        self.medida = C.guardada(self.repo, self.uid)
        if self.medida is None:
            self.medir()
        else:
            self.mostrar()

    def medir(self) -> None:
        if self.medidor is not None and self.medidor.isRunning():
            return
        self.lb_estado.setText(tr("Procurando calcificações vasculares nas quatro incidências…"))
        self.barra.setVisible(True)
        self._habilitar(False)
        self.medidor = Medidor(self.repo, self.uid, self.dados, self)
        self.medidor.pronto.connect(self._medido)
        self.medidor.start()

    def _medido(self, uid: str, m, erro: str) -> None:
        self.barra.setVisible(False)
        self._habilitar(True)
        if m is None:
            self.lb_estado.setText(tr("Não consegui medir: {}").format(erro))
            return
        self.medida = m
        self.mostrar()

    def _habilitar(self, sim: bool) -> None:
        for b in (self.bt_medir, self.bt_ok, self.bt_laudo):
            b.setEnabled(sim)

    def mostrar(self) -> None:
        m = self.medida or {}
        apar = m.get("aparelho", "")
        self.lb_estado.setText(tr("Medido em {}").format(m.get("quando", "")) + (f" — {apar}" if apar else ""))
        self._previas(m)
        self._textos(m)

    def _textos(self, m: dict) -> None:
        if m.get("editada"):
            self.lb_estado.setText(self.lb_estado.text().split(" · ")[0] + " · " + tr("marcações editadas à mão"))
        if m.get("aviso"):
            self.lb_rede.setText(f"<b>{tr('Rede (SCU-Net)')}:</b> — {tr(m['aviso'])}")
        else:
            lados = " · ".join(f"{tr('mama ' + LADO[k])} {v:.0f} mm²" for k, v in (m.get("por_mama") or {}).items())
            sug = m.get("sugestao")
            self.lb_rede.setText(
                f"<b>{tr('Rede (SCU-Net)')}:</b> " + (lados or "—")
                + f"<br><b>{tr('Sugestão')}:</b> " + (tr(C.NOMES[sug]) if sug else tr("nenhuma"))
                + " <span style='color:gray'>(" + tr("provisória, pela área dos trechos alongados") + ")</span>")
        self._escalas(m)
        self.lb_avisos.setText("\n".join(tr(a) for a in (m.get("avisos") or [])))
        marcado = m.get("grau") or m.get("sugestao") or ""
        self.grupo.setExclusive(False)
        for g, rb in self.radios.items():
            rb.setChecked(g == marcado)
        self.grupo.setExclusive(True)
        if m.get("grau"):
            self.lb_confirmado.setText(tr("Confirmado: {} — {} {}").format(
                tr(C.NOMES[m["grau"]]), m.get("revisor", ""), m.get("confirmado_em", "")).strip())
        else:
            self.lb_confirmado.setText(tr("Ainda não confirmado."))

    def _escalas(self, m: dict) -> None:
        import html

        from ipe.ai import calc_vascular_escalas as E
        if m.get("aviso"):
            self.lb_escalas.setText("")
            return
        e = m.get("escalas") if "escalas" in m else C.escalas(m)
        if not e:
            self.lb_escalas.setText("<span style='color:gray'>" + tr(
                "Escalas (Margolies, CSBI, Loberant, BAC-SS): meça de novo para calcular.") + "</span>")
            return
        res = E.resumo(e, tr)
        linhas = "".join(f"<tr><td><b>{html.escape(n)}</b>&nbsp;&nbsp;</td><td>{html.escape(v)}</td></tr>"
                         for n, v, _d in res)
        self.lb_escalas.setToolTip("\n\n".join(f"{n}: {d}" for n, _v, d in res))
        self.lb_escalas.setText(
            "<b>" + tr("Escalas") + "</b> <span style='color:gray'>(" + tr(
                "estimadas pelo que a rede marcou — confira; passe o mouse para ver como cada uma é feita") + ")</span>"
            + f"<table>{linhas}</table>")

    def _previas(self, m: dict) -> None:
        for q in self.quadros.values():
            q.setParent(None)
            q.deleteLater()
        self.quadros = {}
        imagens = C.imagens_guardadas(m)
        try:
            caminhos = {x["sop"]: x["caminho"] for x in C.imagens_do_exame(self.repo, self.uid)}
        except Exception:  # noqa: BLE001
            caminhos = {}
        antigas = C.arquivos_das_vistas(self.repo, self.uid) if any(not v.get("sop") for v in imagens) else {}
        chaves = list(C.ORDEM) + sorted({v["chave"] for v in imagens} - set(C.ORDEM))
        vistas = m.get("vistas") or {}
        for n, k in enumerate(chaves):
            da = [dict(v, caminho=caminhos.get(v.get("sop")) or antigas.get(k)) for v in imagens if v["chave"] == k]
            sop = (vistas.get(k) or {}).get("sop")
            inicio = next((i for i, v in enumerate(da) if sop and v.get("sop") == sop), 0)
            q = QuadroIncidencia(k, da, inicio, self)
            q.janela = self
            self.grade.addWidget(q, n // 2, n % 2)
            self.quadros[k] = q

    def grau(self) -> str:
        return next((g for g, rb in self.radios.items() if rb.isChecked()), "")

    # ------------------------------------------------------------- imagem grande e edição (0.100.198)
    def ampliar(self, chave: str, v: dict):
        from PySide6.QtWidgets import QPushButton as _B

        from ipe.ui import imagem_ampliada as A
        ed = EditorVasos(self, v)
        d = A.abrir(self, v["caminho"], v.get("tipo", "2D"),
                    rotulo(chave) + " — " + tr("Calcificação vascular da mama"), ed.pintar, EditorVasos.FERRAMENTAS,
                    ed.mouse)
        if d is None:
            return None
        ed.dialogo = d
        bt = _B(tr("Desfazer"))
        bt.setShortcut("Ctrl+Z")
        bt.clicked.connect(ed.desfazer)
        d.acrescentar(bt)
        d.editor = ed
        self._ampliada = d
        return d

    def editar(self, ident: str, ia, manual) -> dict | None:
        """Refaz a imagem editada, o exame (área, sugestão, escalas) e guarda; atualiza a tela sem reler as imagens."""
        m = self.medida
        if not m:
            return None
        imagens = m.get("imagens") or []
        v = next((x for x in imagens if (x.get("sop") or x["chave"]) == ident), None)
        if v is None:
            return None
        C.editar_vista(v, ia, manual)
        C.resumir(m)
        m["editada"] = True
        try:
            C.guardar_medida(self.repo, self.uid, m)
        except Exception as e:  # noqa: BLE001
            log.info("calcificação vascular: não guardei a edição: %s", e)
            self.lb_confirmado.setText(tr("Não gravei: {}").format(e))
        q = self.quadros.get(v["chave"])
        if q is not None:
            q.trocar_imagem(v)
        self._textos(m)
        return v

    def confirmar(self, laudo: bool) -> bool:
        g = self.grau()
        if not g or self.medida is None:
            self.lb_confirmado.setText(tr("Marque um grau."))
            return False
        try:
            C.confirmar(self.repo, self.uid, self.medida, g, self.usuario)
        except Exception as e:  # noqa: BLE001
            log.debug("confirmar calcificação vascular", exc_info=True)
            self.lb_confirmado.setText(tr("Não gravei: {}").format(e))
            return False
        self.medida = C.guardada(self.repo, self.uid) or dict(self.medida, grau=g)
        self.mostrar()
        try:                     # 0.100.57: tudo confirmado → o SR e as imagens marcadas no exame
            self.tab.mama_confirmada(self.uid)
        except Exception:  # noqa: BLE001
            log.debug("SR da mamografia", exc_info=True)
        if laudo:
            self.tab.mandar_texto_ao_laudo(C.frase_do_laudo(g))
        return True

    def closeEvent(self, event) -> None:  # noqa: D102, N802
        if self.medidor is not None and self.medidor.isRunning():
            self.medidor.stop.set()
            self.medidor.wait(5000)
        super().closeEvent(event)


def abrir(tab, parent=None):
    d = CalcVascularJanela(tab, parent or tab)
    tab._calc_vascular = d
    d.show()
    return d
