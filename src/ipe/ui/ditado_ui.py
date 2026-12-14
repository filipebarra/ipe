"""Botão "Ditar" da janela do laudo (0.100.171): grava do microfone e põe o texto no cursor.

Clique (ou F9) começa a gravar; clique de novo (ou F9) para e transcreve. Esc cancela. O trabalhador roda no ambiente
do ditado (`ai/ditado_trabalhador.py`), fora do processo do Ipê: o programa não trava enquanto transcreve.
A seta do botão escolhe o modelo (small ou large-v3-turbo) e abre o instalador.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QProcess, Qt, Signal
from PySide6.QtGui import QActionGroup, QKeySequence, QShortcut
from PySide6.QtWidgets import QMenu, QMessageBox, QToolButton

from ipe.ai import ditado as DT

log = logging.getLogger(__name__)

TXT_PARADO = "Ditar"
TXT_GRAVANDO = "■ Parar"


class Ditado(QObject):
    terminou = Signal(str)            # o texto inserido ("" quando nada entrou)

    def __init__(self, janela, editor, settings=None, info: dict | None = None):
        super().__init__(janela)
        self.janela, self.editor, self.settings, self.info = janela, editor, settings, info or {}
        self.proc: QProcess | None = None
        self.estado = "parado"           # parado | abrindo | gravando | transcrevendo
        self._saida = ""
        self._cursor_pos = 0
        self.botao = QToolButton()
        self.botao.setText(TXT_PARADO)
        self.botao.setToolTip("Ditar no laudo (F9): fale e clique de novo para parar; o texto entra no cursor. "
                              "Roda neste computador, sem internet (Whisper). Esc cancela.")
        self.botao.setPopupMode(QToolButton.MenuButtonPopup)
        self.botao.clicked.connect(self.alternar)
        self._montar_menu()
        QShortcut(QKeySequence(Qt.Key_F9), janela, activated=self.alternar)
        self._esc = QShortcut(QKeySequence(Qt.Key_Escape), janela, activated=self.cancelar)
        self._esc.setEnabled(False)              # o Esc só é do ditado enquanto grava

    # ------------------------------------------------------------------ menu
    def _montar_menu(self) -> None:
        m = QMenu(self.botao)
        grupo = QActionGroup(m)
        atual = DT.modelo_escolhido(self.settings)
        for nome, (_repo, tam, rotulo) in DT.MODELOS.items():
            a = m.addAction(f"Modelo: {rotulo} ({tam})")
            a.setCheckable(True)
            a.setChecked(nome == atual)
            grupo.addAction(a)
            a.triggered.connect(lambda _=False, n=nome: self._escolher(n))
        m.addSeparator()
        m.addAction("Instalar ou atualizar o ditado…").triggered.connect(lambda: self.instalar())
        self.botao.setMenu(m)

    def _escolher(self, nome: str) -> None:
        if self.settings is not None:
            self.settings.set(DT.CHAVE_MODELO, nome)
        f = DT.falta(self.settings, nome)
        if f:
            self.instalar(nome, f"O modelo escolhido ainda não está neste computador: {f}.")

    def instalar(self, nome: str | None = None, motivo: str = "") -> bool:
        from ipe.ui.segmentacao import abrir_instalador_extras
        nome = nome or DT.modelo_escolhido(self.settings)
        texto = ((motivo + "\n\n") if motivo else "") + (
            "Instala, uma vez e com internet, o ditado do laudo: o faster-whisper num ambiente só dele (~300 MB, sem "
            f"PyTorch) e o modelo Whisper {nome} ({DT.MODELOS[nome][1]}). Depois funciona sem internet e o áudio "
            "não sai deste computador.\n\nAbrir o instalador?")
        return abrir_instalador_extras(self.janela, [DT.PASSO[nome]], settings=self.settings, texto=texto)

    # ------------------------------------------------------------------ gravar
    def alternar(self) -> None:
        if self.estado == "parado":
            self.comecar()
        elif self.estado in ("gravando", "abrindo"):
            self.parar()

    def comecar(self) -> None:
        f = DT.falta(self.settings)
        if f:
            self.instalar(motivo=f"O ditado ainda não está pronto neste computador: {f}.")
            return
        if self.editor.isReadOnly():
            QMessageBox.information(self.janela, "Ditado", "Este laudo está só para leitura.")
            return
        texto = self.editor.toPlainText()
        self._cursor_pos = self.editor.textCursor().position()
        try:
            cmd = DT.comando(self.settings, self.info, extra=texto[max(0, self._cursor_pos - 300):self._cursor_pos])
        except RuntimeError as e:
            QMessageBox.warning(self.janela, "Ditado", str(e))
            return
        from ipe.core.runtime import ambiente_do_sistema
        from PySide6.QtCore import QProcessEnvironment
        env = QProcessEnvironment()
        for k, v in ambiente_do_sistema().items():
            if k not in ("PYTHONPATH", "PYTHONHOME"):
                env.insert(k, v)
        env.insert("PYTHONIOENCODING", "utf-8")
        from ipe.core import recursos as RC
        for k, v in RC.ambiente({}).items():          # 0.100.187: limite de núcleos
            env.insert(k, v)
        self.proc = QProcess(self)
        self.proc.started.connect(lambda: RC.limitar_processo(int(self.proc.processId() or 0)))
        self.proc.setProcessEnvironment(env)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._leu)
        self.proc.finished.connect(self._acabou)
        self._saida = ""
        self.estado = "abrindo"
        self._mostrar("Abrindo o microfone…")
        self.proc.start(cmd[0], cmd[1:])

    def parar(self) -> None:
        if self.proc is not None and self.estado in ("gravando", "abrindo"):
            self.estado = "transcrevendo"
            self.proc.write(b"parar\n")
            self._mostrar("Transcrevendo…")

    def cancelar(self) -> None:
        if self.proc is not None and self.estado in ("gravando", "abrindo"):
            self.estado = "parado"
            self.proc.write(b"cancelar\n")
            self.proc.closeWriteChannel()
            self._mostrar("Ditado cancelado.")

    # ------------------------------------------------------------------ respostas do trabalhador
    def _leu(self) -> None:
        bruto = bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        self._saida += bruto
        for linha in bruto.splitlines():
            linha = linha.strip()
            if linha == "GRAVANDO" and self.estado == "abrindo":
                self.estado = "gravando"
                self._mostrar("Gravando: fale e clique em “■ Parar” (ou F9).")
            elif linha.startswith("NIVEL ") and self.estado == "gravando":
                try:
                    n = int(linha.split()[1])
                except (IndexError, ValueError):
                    n = 0
                from ipe.core.i18n import tr
                self.botao.setText(tr(TXT_GRAVANDO) + " " + "▮" * max(1, n // 20))
            elif linha == "TRANSCREVENDO":
                self._mostrar("Transcrevendo…")

    def _acabou(self, *_a) -> None:
        r = DT.ler_saida(self._saida)
        self.proc = None
        cancelado = self.estado == "parado" or r.get("cancelado")
        self.estado = "parado"
        self.botao.setText(TXT_PARADO)
        self.botao.setStyleSheet("")
        self._esc.setEnabled(False)
        if cancelado:
            self.terminou.emit("")
            return
        if r.get("erro"):
            log.warning("ditado: %s", r["erro"])
            self._status(f"Ditado: {r['erro']}")
            QMessageBox.warning(self.janela, "Ditado", f"O ditado não deu certo:\n{r['erro']}")
            self.terminou.emit("")
            return
        novo = self.inserir(r.get("texto") or "")
        if novo:
            self._status(f"Ditado: {r.get('segundos_de_audio', 0)} s de fala, transcritos em {r.get('segundos', 0)} s. "
                         "Confira o texto (Ctrl+Z desfaz).")
        else:
            self._status("Ditado: não ouvi nada.")
        self.terminou.emit(novo)

    def inserir(self, texto: str) -> str:
        """Põe o texto onde o cursor estava ao começar (uma edição só: um Ctrl+Z desfaz)."""
        tudo = self.editor.toPlainText()
        pos = min(self._cursor_pos, len(tudo))
        novo = DT.juntar(tudo[:pos], texto, tudo[pos:])
        if not novo:
            return ""
        c = self.editor.textCursor()
        c.setPosition(pos)
        c.insertText(novo)
        self.editor.setTextCursor(c)
        return novo

    # ------------------------------------------------------------------ aparência
    def _mostrar(self, msg: str) -> None:
        gravando = self.estado in ("abrindo", "gravando")
        self._esc.setEnabled(gravando)
        self.botao.setText(TXT_GRAVANDO if gravando else ("…" if self.estado == "transcrevendo" else TXT_PARADO))
        self.botao.setStyleSheet("QToolButton { color: white; background: #c0392b; font-weight: bold; }"
                                 if gravando else "")
        self._status(msg)

    def _status(self, msg: str) -> None:
        st = getattr(self.janela, "status", None)
        if st is not None and hasattr(st, "setText"):
            st.setText(msg)
