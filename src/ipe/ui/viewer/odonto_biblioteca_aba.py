"""Odontologia, etapa 3 do pacote (0.100.174): biblioteca de implantes por marca, plano oclusal automático e
numeração FDI semiautomática. O cálculo mora em `imaging/implantes_catalogo.py` e `imaging/dental_oclusal.py`."""
from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout)

from ipe.imaging import dental_oclusal as DO
from ipe.imaging import implantes_catalogo as IC

log = logging.getLogger(__name__)


class CadastroImplanteDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cadastrar linha de implante do serviço")
        self.marca, self.linha, self.conexao = QLineEdit(), QLineEdit(), QLineEdit()
        self.diam, self.comp = QLineEdit(), QLineEdit()
        self.diam.setPlaceholderText("ex.: 3.5; 4.0; 4.3")
        self.comp.setPlaceholderText("ex.: 8; 10; 11.5; 13")
        f = QFormLayout()
        f.addRow("Marca:", self.marca)
        f.addRow("Linha:", self.linha)
        f.addRow("Conexão:", self.conexao)
        f.addRow("Diâmetros (mm):", self.diam)
        f.addRow("Comprimentos (mm):", self.comp)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(f)
        lay.addWidget(bb)

    def linha_cadastrada(self) -> dict | None:
        d, c = IC.numeros(self.diam.text()), IC.numeros(self.comp.text())
        if not self.marca.text().strip() or not self.linha.text().strip() or not d or not c:
            return None
        return {"marca": self.marca.text().strip(), "linha": self.linha.text().strip(),
                "conexao": self.conexao.text().strip(), "diametros": d, "comprimentos": c}


class BibliotecaImplantesDialog(QDialog):
    """Marca → linha → diâmetro → comprimento; e o cadastro das linhas do serviço."""

    def __init__(self, linhas: list[dict], parent=None, cadastrar=None):
        super().__init__(parent)
        self.setWindowTitle("Biblioteca de implantes")
        self.linhas = linhas
        self._cadastrar = cadastrar
        self.c_marca, self.c_linha, self.c_diam, self.c_comp = QComboBox(), QComboBox(), QComboBox(), QComboBox()
        self.info = QLabel()
        self.info.setWordWrap(True)
        f = QFormLayout()
        f.addRow("Marca:", self.c_marca)
        f.addRow("Linha:", self.c_linha)
        f.addRow("Diâmetro:", self.c_diam)
        f.addRow("Comprimento:", self.c_comp)
        novo = QPushButton("Cadastrar linha do serviço…")
        novo.clicked.connect(self._novo)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        baixo = QHBoxLayout()
        baixo.addWidget(novo)
        baixo.addStretch(1)
        baixo.addWidget(bb)
        lay = QVBoxLayout(self)
        lay.addLayout(f)
        lay.addWidget(self.info)
        lay.addLayout(baixo)
        self.c_marca.currentIndexChanged.connect(self._marca)
        self.c_linha.currentIndexChanged.connect(self._linha)
        self._encher_marcas()

    def _encher_marcas(self, marca: str | None = None) -> None:
        self.c_marca.blockSignals(True)
        self.c_marca.clear()
        for m in IC.marcas(self.linhas):
            self.c_marca.addItem(m)
        if marca:
            self.c_marca.setCurrentText(marca)
        self.c_marca.blockSignals(False)
        self._marca()

    def _marca(self, *_a) -> None:
        self.c_linha.blockSignals(True)
        self.c_linha.clear()
        for i, x in enumerate(self.linhas):
            if x["marca"] == self.c_marca.currentText():
                self.c_linha.addItem(x["linha"], i)
        self.c_linha.blockSignals(False)
        self._linha()

    def atual(self) -> dict | None:
        i = self.c_linha.currentData()
        return self.linhas[i] if i is not None else None

    def _linha(self, *_a) -> None:
        x = self.atual()
        self.c_diam.clear()
        self.c_comp.clear()
        if x is None:
            self.info.setText("")
            return
        for d in x["diametros"]:
            self.c_diam.addItem(f"Ø {d:g} mm", d)
        for c in x["comprimentos"]:
            self.c_comp.addItem(f"{c:g} mm", c)
        partes = [f"Conexão: {x['conexao']}" if x.get("conexao") else ""]
        if x.get("obs"):
            partes.append(x["obs"])
        if x.get("servico"):
            partes.append("Cadastrado pelo serviço.")
        elif x.get("conferir"):
            partes.append("Medidas nominais a conferir no catálogo do fabricante antes de planejar.")
        else:
            partes.append("Medidas nominais do catálogo do fabricante.")
        self.info.setText(" ".join(p for p in partes if p))

    def _novo(self) -> None:
        dlg = CadastroImplanteDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        nova = dlg.linha_cadastrada()
        if nova is None:
            QMessageBox.information(self, "Biblioteca de implantes", "Preencha marca, linha, diâmetros e comprimentos.")
            return
        if self._cadastrar is not None:
            self.linhas = self._cadastrar(nova)
        self._encher_marcas(nova["marca"])
        self.c_linha.setCurrentText(nova["linha"])

    def escolha(self) -> tuple[dict, float, float] | None:
        x = self.atual()
        if x is None or self.c_diam.currentData() is None or self.c_comp.currentData() is None:
            return None
        return x, float(self.c_diam.currentData()), float(self.c_comp.currentData())


class OdontoBibliotecaMixin:
    # ------------------------------------------------------------------ biblioteca de implantes
    def _cadastro_implantes(self) -> list:
        try:
            v = self.repo.get_app_setting(IC.CHAVE_CADASTRO, [])
        except Exception:  # noqa: BLE001
            v = []
        return v if isinstance(v, list) else []

    def cadastrar_implante(self, linha: dict) -> list[dict]:
        """Acrescenta (ou troca, pela marca + linha) uma linha do serviço; devolve a biblioteca inteira."""
        cad = [x for x in self._cadastro_implantes()
               if not (x.get("marca") == linha["marca"] and x.get("linha") == linha["linha"])]
        cad.append(linha)
        try:
            self.repo.set_app_setting(IC.CHAVE_CADASTRO, cad)
        except Exception:  # noqa: BLE001
            log.exception("cadastro de implantes")
        return IC.todas(cad)

    def biblioteca_de_implantes(self, escolha=None) -> bool:
        """Escolhe marca, linha, diâmetro e comprimento: vale para os próximos e para o último implante."""
        if escolha is None:
            dlg = BibliotecaImplantesDialog(IC.todas(self._cadastro_implantes()), self, self.cadastrar_implante)
            if dlg.exec() != QDialog.Accepted:
                return False
            escolha = dlg.escolha()
            if escolha is None:
                return False
        linha, d, c = escolha
        self._impl_modelo = f"{linha['marca']} {linha['linha']}"
        src, arco = self._arcada_de()
        if arco is not None and arco.implantes:
            arco.implantes[-1].modelo = self._impl_modelo
        self.tamanho_de_implante(d, c)
        aviso = " (medidas a conferir no catálogo)" if linha.get("conferir") else ""
        self.status_message.emit(f"Implante: {IC.rotulo(linha, d, c)}{aviso}.")
        return True

    # ------------------------------------------------------------------ plano oclusal
    def plano_oclusal_automatico(self) -> bool:
        src, arco = self._arcada_de()
        if arco is None:
            QMessageBox.information(self, "Odontologia", "Trace ou abra a arcada primeiro (ferramenta Arcada).")
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = DO.plano_oclusal(arco)
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, "Plano oclusal", str(e))
            return False
        QApplication.restoreOverrideCursor()
        ok = self.create_arch(src, src._arcada_pts, out["pitch"], out["roll"])
        if ok:
            self._salvar_arcada(src)
            self.status_message.emit(
                f"Plano oclusal automático: inclinação {out['pitch']:+.1f}°, rolagem {out['roll']:+.1f}° "
                f"({out['n_pontos']} pontos, desvio {out['residuo_mm']:.1f} mm). Ajuste fino em Orientação da arcada.")
        return ok

    # ------------------------------------------------------------------ FDI semiautomático
    def numerar_dentes(self, numero: str | None = None) -> bool:
        """Pede o número do dente e deixa o próximo clique (na panorâmica) numerar a arcada."""
        src, arco = self._arcada_de()
        if arco is None:
            QMessageBox.information(self, "Odontologia", "Trace ou abra a arcada primeiro (ferramenta Arcada).")
            return False
        if numero is None:
            numero, ok = QInputDialog.getText(self, "Numerar os dentes",
                                              "Número FDI do dente em que você vai clicar (ex.: 36 ou 11):")
            if not ok:
                return False
        self.escolher_regiao(f"fdi:{numero.strip()}")
        self.status_message.emit(f"Clique no dente {numero.strip()} na panorâmica.")
        return True

    def fdi_clicado(self, vp, pt, numero: str) -> bool:
        src, arco = self._arcada_de(vp)
        if arco is None:
            src, arco = self._arcada_de()
        if arco is None:
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = DO.numerar_pela_arcada(arco, pt, numero)
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, "Numerar os dentes", str(e))
            return False
        QApplication.restoreOverrideCursor()
        sup = numero[0] in "12"
        arco.dentes = {k: v for k, v in (getattr(arco, "dentes", {}) or {}).items() if (k[0] in "12") != sup}
        arco.dentes.update({k: {"s": v["s"]} for k, v in out.items()})
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)
        nums = sorted(out, key=lambda k: out[k]["s"])
        self._guardar_relatorio(f"Dentes numerados ({'superior' if sup else 'inferior'}): {', '.join(nums)}. "
                                "Sugestão pela forma das coroas: confira na panorâmica.")
        return True

    def limpar_numeracao(self) -> None:
        src, arco = self._arcada_de()
        if arco is not None:
            arco.dentes = {}
            self._marcas_da_arcada(src)
            self._salvar_arcada(src)
