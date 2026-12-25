"""Janela "Relatar um problema ou uma sugestão" e o botão vermelho no canto da barra de menu (0.100.176).

O cálculo e o envio estão em ``core/relato.py``; aqui ficam a janela e o botão. O envio roda numa thread para a
janela não travar quando a rede demora.
"""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QToolButton, QVBoxLayout)

from ipe.core import relato as R
from ipe.core.i18n import tr

ESTILO_BOTAO = ("QToolButton { background: #c62828; color: white; font-weight: bold; border-radius: 4px; "
                "padding: 2px 10px; margin: 2px 6px; } QToolButton:hover { background: #e53935; }")


class _Sinal(QObject):
    pronto = Signal(bool, str)


class RelatarDialog(QDialog):
    def __init__(self, settings, paths, parent=None, extra: dict | None = None):
        super().__init__(parent)
        self.settings, self.paths, self.extra = settings, paths, dict(extra or {})
        self.setWindowTitle(tr("Relatar um problema ou uma sugestão"))
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        # 0.100.198: um usuário achou que "Report" era o laudo do exame e mandou um laudo pelo formulário
        topo = QLabel(tr("Conte o que aconteceu (ou o que gostaria que o Ipê fizesse). O relato vai para quem "
                         "desenvolve o programa.") + "\n" + tr("Não é aqui que se escreve o laudo do exame."))
        topo.setWordWrap(True)
        lay.addWidget(topo)
        form = QFormLayout()
        self.c_tipo = QComboBox()
        for t in R.TIPOS:
            self.c_tipo.addItem(tr(t), t)
        self.c_tipo.currentIndexChanged.connect(self._tipo_mudou)
        form.addRow(tr("Tipo:"), self.c_tipo)
        self.e_desc = QPlainTextEdit()
        self.e_desc.setPlaceholderText(tr("O que você fazia, o que esperava e o que aconteceu. Sem nome de paciente."))
        form.addRow(tr("Descrição:"), self.e_desc)
        self.e_contato = QLineEdit()
        self.e_contato.setPlaceholderText(tr("e-mail ou telefone, se quiser resposta (opcional)"))
        form.addRow(tr("Contato:"), self.e_contato)
        lay.addLayout(form)
        linha = QHBoxLayout()
        self.cb_log = QCheckBox(tr("Incluir o registro (log) do programa"))
        self.cb_log.setChecked(True)
        self.cb_log.toggled.connect(lambda v: self.e_log.setVisible(v and self.b_ver.isChecked()))
        linha.addWidget(self.cb_log)
        linha.addStretch(1)
        self.b_ver = QPushButton(tr("Ver o que vai junto"))
        self.b_ver.setCheckable(True)
        self.b_ver.toggled.connect(lambda v: self.e_log.setVisible(v and self.cb_log.isChecked()))
        linha.addWidget(self.b_ver)
        lay.addLayout(linha)
        self.e_log = QPlainTextEdit()
        self.e_log.setVisible(False)
        self.e_log.setPlainText(self._log_inicial())
        lay.addWidget(self.e_log, 1)
        aviso = QLabel(tr("O registro vai sem os nomes de paciente que o Ipê reconhece (SOBRENOME^NOME, CPF, "
                          "nascimento). Confira em \"Ver o que vai junto\" e apague o que não quiser mandar."))
        aviso.setWordWrap(True)
        aviso.setStyleSheet("color: gray;")
        lay.addWidget(aviso)
        self.l_estado = QLabel("")
        self.l_estado.setWordWrap(True)
        lay.addWidget(self.l_estado)
        bb = QDialogButtonBox()
        self.b_config = bb.addButton(tr("Formulário…"), QDialogButtonBox.ResetRole)
        self.b_config.setToolTip(tr("Colar o link pré-preenchido do Google Forms que recebe os relatos"))
        self.b_config.clicked.connect(self.configurar)
        self.b_testar = bb.addButton(tr("Testar o acesso"), QDialogButtonBox.ActionRole)
        self.b_enviar = bb.addButton(tr("Enviar"), QDialogButtonBox.AcceptRole)
        bb.addButton(tr("Cancelar"), QDialogButtonBox.RejectRole)
        self.b_testar.clicked.connect(self.testar)
        self.b_enviar.clicked.connect(self.enviar)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._sinal = _Sinal()
        self._sinal.pronto.connect(self._terminou)
        self._acao = ""
        if not R.configurado(settings):
            self.l_estado.setText(tr("O formulário de relatos ainda não está configurado: o relato será gravado num "
                                     "arquivo para você mandar por e-mail."))

    # ------------------------------------------------------------------
    def configurar(self) -> None:
        from PySide6.QtWidgets import QInputDialog
        link, ok = QInputDialog.getText(
            self, tr("Formulário de relatos"),
            tr("Cole o link pré-preenchido do Google Forms (⋮ ▸ Obter link pré-preenchido), com as perguntas Tipo, "
               "Descrição, Contato e Detalhes técnicos respondidas nessa ordem. Vazio volta ao de fábrica."),
            text="")
        if not ok:
            return
        if not link.strip():
            self.settings.set(R.CHAVE, {})
            self.settings.save()
            self.l_estado.setText(tr("Formulário de fábrica."))
            return
        try:
            f = R.configurar_pelo_link(link)
        except ValueError as e:
            QMessageBox.warning(self, self.windowTitle(), tr(str(e)))
            return
        self.settings.set(R.CHAVE, f)
        self.settings.save()
        self.l_estado.setText(tr("Formulário configurado ({} perguntas). Use \"Testar o acesso\".").format(
            sum(1 for v in f["campos"].values() if v)))

    def _log_inicial(self) -> str:
        try:
            return R.ler_log(Path(self.paths.logs))
        except Exception:  # noqa: BLE001
            return ""

    def _tipo_mudou(self, _i: int) -> None:
        self.cb_log.setChecked(self.c_tipo.currentData() == "Erro")

    def relato(self) -> R.Relato:
        return R.Relato(tipo=self.c_tipo.currentData(), descricao=self.e_desc.toPlainText().strip(),
                        contato=self.e_contato.text().strip(), incluir_log=self.cb_log.isChecked(),
                        log_texto=self.e_log.toPlainText(), extra=self.extra)

    def _ocupado(self, sim: bool, texto: str = "") -> None:
        for b in (self.b_testar, self.b_enviar):
            b.setEnabled(not sim)
        if texto:
            self.l_estado.setText(texto)

    def testar(self) -> None:
        self._acao = "testar"
        self._ocupado(True, tr("Testando o acesso ao formulário…"))
        threading.Thread(target=lambda: self._sinal.pronto.emit(*R.testar_acesso(self.settings)),
                         daemon=True).start()

    def enviar(self) -> None:
        r = self.relato()
        if not r.descricao:
            QMessageBox.information(self, self.windowTitle(), tr("Escreva a descrição antes de enviar."))
            return
        if not R.configurado(self.settings):
            self._para_arquivo(r, tr("O formulário de relatos ainda não está configurado."))
            return
        self._acao = "enviar"
        self._ocupado(True, tr("Enviando…"))
        threading.Thread(target=lambda: self._sinal.pronto.emit(*R.enviar(r, self.settings)), daemon=True).start()

    def _para_arquivo(self, r: R.Relato, motivo: str) -> None:
        try:
            from PySide6.QtCore import QStandardPaths
            pasta = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation) or str(Path.home())
            p = R.gravar_em_arquivo(r, Path(pasta))
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, self.windowTitle(), tr("Não deu para gravar o relato: {}").format(e))
            return
        QMessageBox.information(self, self.windowTitle(),
                                tr("{} O relato foi gravado em:\n{}\n\nMande esse arquivo por e-mail para quem "
                                   "desenvolve o Ipê.").format(motivo, p))
        self.accept()

    def _terminou(self, ok: bool, msg: str) -> None:
        self._ocupado(False, tr(msg))
        if self._acao == "enviar":
            if ok:
                QMessageBox.information(self, self.windowTitle(), tr(msg))
                self.accept()
            else:
                self._para_arquivo(self.relato(), tr(msg))


def botao_vermelho(janela, abrir) -> QToolButton:
    """O botão vermelho no canto direito da barra de menu da janela; `abrir()` mostra a janela de relato."""
    b = QToolButton(janela)
    # 0.100.198: "Report" sozinho, em inglês, parecia o laudo do exame (um usuário mandou um laudo pelo formulário)
    b.setText(tr("Relatar um problema"))
    b.setToolTip(tr("Relatar um problema ou uma sugestão"))
    b.setStyleSheet(ESTILO_BOTAO)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(abrir)
    b.setObjectName("botao_relatar")
    b.setFocusPolicy(Qt.NoFocus)                 # não rouba o teclado do exame (as setas das etapas)
    mb = janela.menuBar()
    if mb.isNativeMenuBar():
        # 0.100.187: no macOS a barra de menu é a do sistema, no alto da tela, e ela não mostra o canto da janela —
        # o botão sumia. Lá ele fica no canto direito da barra de status da janela.
        janela.statusBar().addPermanentWidget(b)
    else:
        mb.setCornerWidget(b, Qt.TopRightCorner)
    return b
