"""Densidade mamária de um exame (0.100.44): medir, ver, confirmar e mandar ao laudo.

Pedido dele, depois de revisar os primeiros casos (concordou com a rede da NYU em todos e com o % de área em
dois): *"crie um botão para densidade mamária: medir em segundo plano, deixando salvo; medir e revisar, abrindo uma
janela com o que já foi medido, onde confirmo, salvo e posso enviar para o relatório. Use primariamente o NYU, mas
mostre por enquanto Otsu e fuzzy. Deixe tudo salvo para decidirmos depois."*

A medida é do **exame inteiro** (as quatro incidências 2D), não só do que está na tela, e fica guardada no exame
(`imaging/densidade_revisao.py`). A janela mostra a rede — a categoria e a probabilidade de cada uma (0.100.48: só
ela; o Otsu e o fuzzy saíram). A categoria marcada de saída é a da rede (ou a que já foi confirmada); o médico troca
se discordar e confirma. "Confirmar e mandar ao laudo" põe a composição no laudo BI-RADS do exame.
"""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QRadioButton, QVBoxLayout,
)

from ipe.core.i18n import tr
from ipe.imaging import densidade_revisao as R

log = logging.getLogger(__name__)


ORDEM_VISTAS = ("R-CC", "L-CC", "R-MLO", "L-MLO")
ROTULO_VISTA = {"R-CC": "CC direita", "L-CC": "CC esquerda", "R-MLO": "MLO direita", "L-MLO": "MLO esquerda"}
PREVIA = (150, 180)


class Previas(QThread):
    """As quatro incidências que a densidade usa, pequenas, para a janela (0.100.198: duplo clique abre grande)."""
    pronta = Signal(str, object, str)          # chave, array 8 bits reduzido, caminho

    def __init__(self, repo, study_uid: str, parent=None) -> None:
        super().__init__(parent)
        self.repo, self.uid = repo, study_uid
        self.parar = False

    def run(self) -> None:  # noqa: D102
        import math

        import pydicom

        from ipe.ai import calc_vascular as C
        try:
            if hasattr(self.repo, "is_cached") and not self.repo.is_cached(self.uid):
                return
            arquivos = [f for f in self.repo.files_for_study(self.uid) if f]
            vistas, _, _ = R.escolher_vistas([R.cabecalho(f) for f in arquivos])
        except Exception:  # noqa: BLE001
            log.debug("prévias da densidade", exc_info=True)
            return
        for k in ORDEM_VISTAS:
            if self.parar or k not in vistas:
                continue
            try:
                ds = pydicom.dcmread(vistas[k], force=True)
                if int(getattr(ds, "NumberOfFrames", 1) or 1) > 1:
                    from ipe.ai import posicionamento as P
                    img = P._oito_bits_tomo(ds)
                else:
                    img = C.oito_bits(ds)
                f = max(1, math.ceil(img.shape[1] / PREVIA[0]), math.ceil(img.shape[0] / PREVIA[1]))
                self.pronta.emit(k, img[::f, ::f].copy(), vistas[k])
            except Exception:  # noqa: BLE001
                log.debug("prévia da densidade %s", k, exc_info=True)


class Medidor(QThread):
    """Mede o exame fora da tela e guarda o resultado no exame."""
    pronto = Signal(str, object, str)            # study_uid, medida (ou None), erro

    def __init__(self, repo, study_uid: str, dados=None, parent=None) -> None:
        super().__init__(parent)
        self.repo, self.uid, self.dados = repo, study_uid, dados
        self.stop = threading.Event()

    def run(self) -> None:  # noqa: D102
        try:
            m = R.medir_exame(self.repo, self.uid, self.dados, self.stop)
            if self.stop.is_set():
                self.pronto.emit(self.uid, None, "interrompida")
                return
            try:
                R.guardar_medida(self.repo, self.uid, m)
                m = R.guardada(self.repo, self.uid) or m
            except Exception as e:  # noqa: BLE001 - 0.100.45: não guardar não pode esconder a medida
                log.info("densidade: não guardei a medida: %s", e)
                m.setdefault("avisos", []).append(
                    f"A medida não foi guardada no exame ({e}). Num servidor central, atualize o servidor para a "
                    "mesma versão deste computador.")
            self.pronto.emit(self.uid, m, "")
        except Exception as e:  # noqa: BLE001
            log.debug("densidade do exame", exc_info=True)
            self.pronto.emit(self.uid, None, str(e))


def resumo_curto(m: dict) -> str:
    """Uma linha para a barra de estado: a rede primeiro."""
    partes = []
    if m.get("nyu"):
        p = max(m.get("nyu_probs") or [0])
        partes.append(f"NYU {m['nyu'].upper()} ({100 * p:.0f}%)")
    else:
        partes.append("NYU —")
    return " · ".join(partes)


class DensidadeExameJanela(QDialog):
    """A densidade do exame: o que foi medido (ou mede agora), a categoria do médico, o laudo."""

    def __init__(self, tab, parent=None, dados=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Densidade mamária do exame"))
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
        self.lb_estado.setWordWrap(True)
        lay.addWidget(self.lb_estado)
        self.barra = QProgressBar()
        self.barra.setRange(0, 0)
        self.barra.setVisible(False)
        lay.addWidget(self.barra)

        # a rede, primeiro e maior
        caixa = QFrame()
        caixa.setFrameShape(QFrame.StyledPanel)
        cl = QVBoxLayout(caixa)
        self.lb_rede = QLabel("")
        self.lb_rede.setTextFormat(Qt.RichText)
        self.lb_rede.setWordWrap(True)
        self.lb_rede.setStyleSheet("font-size:15px")
        cl.addWidget(self.lb_rede)
        self.lb_probs = QLabel("")
        self.lb_probs.setTextFormat(Qt.RichText)
        cl.addWidget(self.lb_probs)
        lay.addWidget(caixa)
        self.lb_avisos = QLabel("")
        self.lb_avisos.setWordWrap(True)
        self.lb_avisos.setStyleSheet("color:#b8860b")
        lay.addWidget(self.lb_avisos)

        # as incidências: duplo clique abre a imagem grande (zoom, mover, janela, lupa)
        linha = QHBoxLayout()
        self.previas: dict[str, QLabel] = {}
        self.caminhos: dict[str, str] = {}
        for k in ORDEM_VISTAS:
            col = QVBoxLayout()
            lb = QLabel(tr("carregando…"))
            lb.setAlignment(Qt.AlignCenter)
            lb.setFixedSize(*PREVIA)
            lb.setStyleSheet("background:black; color:gray")
            lb.setToolTip(tr("Duplo clique: abre a imagem grande (zoom, mover, janela e lupa)"))
            lb.mouseDoubleClickEvent = lambda ev, kk=k: self.ampliar(kk)
            col.addWidget(lb)
            nome = QLabel(tr(ROTULO_VISTA[k]))
            nome.setAlignment(Qt.AlignCenter)
            nome.setStyleSheet("color:gray")
            col.addWidget(nome)
            linha.addLayout(col)
            self.previas[k] = lb
        linha.addStretch(1)
        lay.addLayout(linha)
        self._previas = Previas(self.repo, self.uid, self)
        self._previas.pronta.connect(self._previa)
        self._previas.finished.connect(self._previas_fim)
        self._previas.start()

        # a categoria do médico
        lay.addWidget(QLabel("<b>" + tr("Sua categoria") + "</b>"))
        self.grupo = QButtonGroup(self)
        cats = QVBoxLayout()
        self.radios: dict[str, QRadioButton] = {}
        for c in R.CATEGORIAS:
            rb = QRadioButton(tr(R.NOMES[c]))
            self.grupo.addButton(rb)
            cats.addWidget(rb)
            self.radios[c] = rb
        lay.addLayout(cats)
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
        self.resize(680, 700)

        self.medida = R.guardada(self.repo, self.uid)
        if self.medida is None:
            self.medir()
        else:
            self.mostrar()

    # ------------------------------------------------------------- imagens
    def _previa(self, chave: str, img, caminho: str) -> None:
        lb = self.previas.get(chave)
        if lb is None:
            return
        import numpy as np
        a = np.ascontiguousarray(img)
        h, w = a.shape
        lb.setPixmap(QPixmap.fromImage(QImage(a.tobytes(), w, h, w, QImage.Format_Grayscale8).copy()))
        self.caminhos[chave] = caminho

    def _previas_fim(self) -> None:
        for k, lb in self.previas.items():
            if k not in self.caminhos:
                lb.setText(tr("sem esta incidência"))

    def ampliar(self, chave: str):
        caminho = self.caminhos.get(chave)
        if not caminho:
            return None
        from ipe.ui import imagem_ampliada as A
        d = A.abrir(self, caminho, "2D", f"{tr(ROTULO_VISTA[chave])} — {tr('Densidade mamária do exame')}")
        self._ampliada = d
        return d

    # ------------------------------------------------------------- medir
    def medir(self) -> None:
        if self.medidor is not None and self.medidor.isRunning():
            return
        self.lb_estado.setText(tr("Medindo as quatro incidências do exame…"))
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

    # ------------------------------------------------------------- mostrar
    def mostrar(self) -> None:
        m = self.medida or {}
        quando = m.get("quando", "")
        apar = m.get("aparelho", "")
        self.lb_estado.setText(tr("Medido em {}").format(quando) + (f" — {apar}" if apar else ""))
        if m.get("nyu"):
            self.lb_rede.setText(f"<b>{tr('Rede (NYU)')}:</b> <span style='font-size:20px'>"
                                 f"{tr(R.NOMES[m['nyu']])}</span>")
            probs = list(m.get("nyu_probs") or [])
            self.lb_probs.setText(" &nbsp; ".join(
                f"{c.upper()} <b>{100 * p:.0f}%</b>" if c == m["nyu"] else f"{c.upper()} {100 * p:.0f}%"
                for c, p in zip(R.CATEGORIAS, probs)))
        else:
            self.lb_rede.setText(f"<b>{tr('Rede (NYU)')}:</b> — {tr(m.get('nyu_aviso') or '') if m.get('nyu_aviso') else ''}")
            self.lb_probs.setText("")
        self.lb_avisos.setText("\n".join(tr(a) for a in (m.get("avisos") or [])))   # 0.100.187: na língua da tela
        marcada = m.get("categoria") or m.get("nyu") or ""
        for c, rb in self.radios.items():
            rb.setChecked(c == marcada)
        if m.get("categoria"):
            self.lb_confirmado.setText(tr("Confirmado: {} — {} {}").format(
                m["categoria"].upper(), m.get("revisor", ""), m.get("confirmado_em", "")).strip())
        else:
            self.lb_confirmado.setText(tr("Ainda não confirmado (marcada de saída: a categoria da rede)."))

    def categoria(self) -> str:
        return next((c for c, rb in self.radios.items() if rb.isChecked()), "")

    # ------------------------------------------------------------- confirmar
    def confirmar(self, laudo: bool) -> bool:
        cat = self.categoria()
        if not cat or self.medida is None:
            self.lb_confirmado.setText(tr("Marque uma categoria."))
            return False
        try:
            R.confirmar(self.repo, self.uid, self.medida, cat, self.usuario)
        except Exception as e:  # noqa: BLE001
            log.debug("confirmar densidade", exc_info=True)
            self.lb_confirmado.setText(tr("Não gravei: {}").format(e))
            return False
        self.medida = R.guardada(self.repo, self.uid) or dict(self.medida, categoria=cat)
        self.mostrar()
        try:                     # 0.100.57: tudo confirmado → o SR e as imagens marcadas no exame
            self.tab.mama_confirmada(self.uid)
        except Exception:  # noqa: BLE001
            log.debug("SR da mamografia", exc_info=True)
        if laudo:
            mandar_ao_laudo(self.tab, self.uid, cat)
        return True

    def closeEvent(self, event) -> None:  # noqa: D102, N802
        if self._previas.isRunning():
            self._previas.parar = True
            self._previas.wait(3000)
        if self.medidor is not None and self.medidor.isRunning():
            self.medidor.stop.set()
            self.medidor.wait(3000)
        super().closeEvent(event)


def mandar_ao_laudo(tab, study_uid: str, categoria: str) -> bool:
    """Põe a composição no laudo BI-RADS do exame (abre o laudo se preciso). Laudo assinado ou sem a parte BI-RADS:
    a frase vai como texto (ou para a área de transferência)."""
    try:
        tab.open_report(study_uid)
        w = getattr(tab, "_report_windows", {}).get(study_uid)
        painel = getattr(w, "birads", None)
        editor = getattr(w, "editor", None)
        if painel is not None and editor is not None and not editor.isReadOnly():
            f = dict(painel.fields() or {})
            if f.get("kind") in ("", None, "mg") or not f:
                f["kind"] = "mg"
                f["composition"] = categoria
                painel.set_fields(f)
                w.raise_()
                tab.status_message.emit(tr("Densidade {} posta no laudo BI-RADS.").format(categoria.upper()))
                return True
    except Exception:  # noqa: BLE001
        log.debug("densidade no laudo BI-RADS", exc_info=True)
    tab.mandar_texto_ao_laudo(R.frase_do_laudo(categoria))
    return False


def abrir(tab, parent=None):
    d = DensidadeExameJanela(tab, parent or tab)
    tab._densidade_exame = d
    d.show()
    return d
