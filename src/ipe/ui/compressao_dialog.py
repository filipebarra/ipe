"""0.100.151: Configurações ▸ Banco de dados ▸ Compressão do acervo.

Quando comprimir (assim que o exame chega ou depois de N dias), em que formato, quais modalidades e o que
fica de fora. Tudo **sem perda** e conferido pixel a pixel antes de trocar o arquivo (ver core/compress.py).
O relatório do que está guardado continua em Arquivo ▸ Relatório do acervo."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
    QRadioButton, QSpinBox, QVBoxLayout, QWidget, QGridLayout,
)

from ipe.core import acervo as A
from ipe.core import compress as K
from ipe.core.i18n import tr
from ipe.ui.acervo_dialog import _Comprimidor

MODALIDADES = ["CT", "MR", "MG", "DX", "CR", "US", "PT", "NM", "XA", "RF"]


class CompressaoDialog(QDialog):
    def __init__(self, repo, settings, em_uso=(), parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Compressão do acervo"))
        self.repo, self.settings = repo, settings
        self.em_uso = list(em_uso or [])
        self._comprimidor: _Comprimidor | None = None
        pol = K.Politica.from_settings(settings)
        v = QVBoxLayout(self)

        self.c_ligada = QCheckBox(tr("Comprimir os exames automaticamente (sem perda)"))
        self.c_ligada.setChecked(pol.ligada)
        v.addWidget(self.c_ligada)

        g = QGroupBox(tr("Quando"))
        gl = QHBoxLayout(g)
        self.r_chegar = QRadioButton(tr("Assim que o exame chega (na passagem seguinte, a cada poucos minutos)"))
        self.r_dias = QRadioButton(tr("Depois de"))
        self.s_dias = QSpinBox()
        self.s_dias.setRange(1, 3650)
        self.s_dias.setValue(max(1, pol.dias))
        self.s_dias.setSuffix(tr(" dias no sistema"))
        (self.r_chegar if pol.ao_chegar else self.r_dias).setChecked(True)
        gl.addWidget(self.r_chegar)
        gl.addWidget(self.r_dias)
        gl.addWidget(self.s_dias)
        gl.addStretch(1)
        v.addWidget(g)

        g = QGroupBox(tr("Formato (todos sem perda)"))
        gl = QHBoxLayout(g)
        self.cb_formato = QComboBox()
        for uid in K.SINTAXES:
            self.cb_formato.addItem(A.sintaxe(uid).nome, uid)
        self.cb_formato.setCurrentIndex(max(0, list(K.SINTAXES).index(pol.sintaxe)))
        self.cb_formato.setToolTip(tr("JPEG-LS: rápido e leve. JPEG 2000: o mais compatível com outros programas. "
                                      "RLE: antigo, ganha pouco. HTJ2K: o mesmo formato da rede e dos casos, o melhor "
                                      "equilíbrio entre tamanho e velocidade (só imagens em tons de cinza)."))
        gl.addWidget(self.cb_formato)
        gl.addStretch(1)
        v.addWidget(g)

        g = QGroupBox(tr("Modalidades"))
        gl = QGridLayout(g)
        self.c_todas = QCheckBox(tr("Todas"))
        gl.addWidget(self.c_todas, 0, 0)
        existentes = []
        try:
            existentes = [m for m, *_ in A.levantar(repo).por_modalidade()]
        except Exception:  # noqa: BLE001
            pass
        lista = MODALIDADES + sorted(m for m in existentes if m and m not in MODALIDADES)
        self.c_mod: dict[str, QCheckBox] = {}
        for i, m in enumerate(lista):
            c = QCheckBox(m)
            c.setChecked(m in pol.modalidades)
            self.c_mod[m] = c
            gl.addWidget(c, 1 + i // 8, i % 8)
        self.c_todas.setChecked(not pol.modalidades)
        v.addWidget(g)

        self.c_protegidos = QCheckBox(tr("Não mexer em exame protegido"))
        self.c_protegidos.setChecked(pol.pular_protegidos)
        v.addWidget(self.c_protegidos)

        self.l_fila = QLabel()
        self.l_fila.setWordWrap(True)
        v.addWidget(self.l_fila)
        acao = QHBoxLayout()
        self.b_comprimir = QPushButton(tr("Comprimir agora o que já está elegível"))
        self.b_comprimir.clicked.connect(self.comprimir)
        self.barra_c = QProgressBar()
        self.barra_c.setVisible(False)
        acao.addWidget(self.b_comprimir)
        acao.addWidget(self.barra_c, 1)
        v.addLayout(acao)
        aviso = QLabel(tr("Sem perda: os pixels voltam idênticos. Antes de trocar, o programa lê de volta o arquivo novo e compara pixel a pixel com o original — se não bater, não troca nada. Exame aberto agora fica de fora. O relatório do que está guardado fica em Arquivo ▸ Relatório do acervo."))
        aviso.setWordWrap(True)
        v.addWidget(aviso)
        rod = QHBoxLayout()
        rod.addStretch(1)
        b = QPushButton(tr("Fechar"))
        b.clicked.connect(self.accept)
        rod.addWidget(b)
        v.addLayout(rod)

        for w, sinal in ((self.c_ligada, "toggled"), (self.r_chegar, "toggled"), (self.s_dias, "valueChanged"),
                         (self.cb_formato, "currentIndexChanged"), (self.c_protegidos, "toggled"),
                         (self.c_todas, "toggled")):
            getattr(w, sinal).connect(self._mudou)
        for c in self.c_mod.values():
            c.toggled.connect(self._mudou)
        self._mudou()

    def politica(self) -> K.Politica:
        pol = K.Politica.from_settings(self.settings)
        pol.ligada = self.c_ligada.isChecked()
        pol.dias = 0 if self.r_chegar.isChecked() else int(self.s_dias.value())
        pol.sintaxe = self.cb_formato.currentData()
        pol.pular_protegidos = self.c_protegidos.isChecked()
        pol.modalidades = [] if self.c_todas.isChecked() else [m for m, c in self.c_mod.items() if c.isChecked()]
        return pol

    def _mudou(self) -> None:
        todas = self.c_todas.isChecked()
        for c in self.c_mod.values():
            c.setEnabled(not todas)
        self.s_dias.setEnabled(self.r_dias.isChecked())
        self.politica().save(self.settings)
        self.atualiza_fila()

    def atualiza_fila(self) -> None:
        pol = self.politica()
        try:
            fila = K.elegiveis(self.repo, pol, limite=100000)
        except Exception:  # noqa: BLE001
            fila = []
        self.b_comprimir.setEnabled(bool(fila) and self._comprimidor is None)
        if not pol.ligada:
            aviso = tr(" (a compressão automática está desligada)")
        else:
            aviso = ""
        if fila:
            self.l_fila.setText(tr("{} arquivo(s) elegíveis, somando {}.").format(
                len(fila), A.tamanho(sum(int(a.get("bytes") or 0) for a in fila))) + aviso)
        else:
            self.l_fila.setText(tr("Nenhum arquivo elegível agora.") + aviso)

    def comprimir(self) -> None:
        if self._comprimidor is not None:
            self._comprimidor.stop.set()
            return
        pol = self.politica()
        fila = K.elegiveis(self.repo, pol, limite=100000)
        if not fila:
            return
        resp = QMessageBox.question(
            self, tr("Compressão do acervo"),
            tr("Comprimir {} arquivo(s) agora? Cada um é conferido pixel a pixel antes de substituir o original.").format(len(fila)),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if resp != QMessageBox.Yes:
            return
        self.barra_c.setVisible(True)
        self.barra_c.setRange(0, len(fila))
        self.b_comprimir.setText(tr("Parar"))
        self._comprimidor = _Comprimidor(self.repo, pol, self.em_uso, self)
        self._comprimidor.andamento.connect(lambda i, n: self.barra_c.setValue(i))
        self._comprimidor.pronto.connect(self.comprimido)
        self._comprimidor.start()

    def comprimido(self, balanco) -> None:
        self._comprimidor = None
        self.barra_c.setVisible(False)
        self.b_comprimir.setText(tr("Comprimir agora o que já está elegível"))
        self.atualiza_fila()
        texto = K.resumo(balanco)
        if balanco.falhas:
            texto = tr("{} {} arquivo(s) não deram e continuam como estavam.").format(texto, len(balanco.falhas))
        QMessageBox.information(self, tr("Compressão do acervo"), texto)

    def done(self, r: int) -> None:
        if self._comprimidor is not None:
            self._comprimidor.stop.set()
            self._comprimidor.wait(5000)
        super().done(r)
