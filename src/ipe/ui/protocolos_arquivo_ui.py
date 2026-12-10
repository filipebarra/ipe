"""Janelas de exportar e importar protocolos de exibição (0.100.183). A lógica está em core/protocolos_arquivo.py.

Os dois editores (protocolos por etapas e mamografia) têm os botões **Exportar…** e **Importar…**. O arquivo
leva os dois tipos; cada um entra no seu editor (o que ainda não foi gravado só vale depois do OK, como o resto
da janela). Se o editor do outro tipo não estiver aberto, os protocolos dele vão direto para as configurações.
"""
from __future__ import annotations

import copy
import logging
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QVBoxLayout)

from ipe.core import protocolos_arquivo as PA

log = logging.getLogger(__name__)


class EscolherProtocolos(QDialog):
    """Lista com caixas: quais protocolos (de etapas e de mamografia) entram."""

    def __init__(self, titulo: str, genericos: list[dict], mamografia: list[dict], texto: str = "",
                 com_substituir: bool = False, parent=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        lay = QVBoxLayout(self)
        if texto:
            lb = QLabel(texto)
            lb.setWordWrap(True)
            lay.addWidget(lb)
        self.lista = QListWidget()
        for tipo, protos, rot in (("g", genericos, ""), ("m", mamografia, "Mamografia — ")):
            for i, p in enumerate(protos):
                mod = (p.get("modality") or "").strip()
                it = QListWidgetItem(f"{rot}{p.get('name', '?')}" + (f"  ({mod})" if mod else ""))
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked)
                it.setData(Qt.UserRole, (tipo, i))
                self.lista.addItem(it)
        lay.addWidget(self.lista, 1)
        self.substituir = QCheckBox("Substituir os que têm o mesmo nome (senão entram como “(importado)”)")
        self.substituir.setVisible(com_substituir)
        lay.addWidget(self.substituir)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(480, 420)

    def escolhidos(self) -> tuple[list[int], list[int]]:
        g, m = [], []
        for k in range(self.lista.count()):
            it = self.lista.item(k)
            if it.checkState() == Qt.Checked:
                tipo, i = it.data(Qt.UserRole)
                (g if tipo == "g" else m).append(i)
        return g, m


def exportar(parent, settings, genericos: list[dict], mamografia: list[dict]) -> Path | None:
    if not genericos and not mamografia:
        QMessageBox.information(parent, "Exportar protocolos", "Não há protocolos para exportar.")
        return None
    dlg = EscolherProtocolos("Exportar protocolos", genericos, mamografia,
                             "Marque os protocolos que vão no arquivo. Ele pode ser importado no Ipê de outro "
                             "computador (Configurações ▸ Protocolos de exibição ▸ Importar…).", parent=parent)
    if dlg.exec() != QDialog.Accepted:
        return None
    gi, mi = dlg.escolhidos()
    if not gi and not mi:
        return None
    pasta = settings.get("protocolos.pasta", str(Path.home())) if settings is not None else str(Path.home())
    nome = (genericos[gi[0]] if gi else mamografia[mi[0]]).get("name", "protocolos")
    sugestao = str(Path(pasta) / (str(nome).replace("/", "-") + PA.EXTENSAO))
    caminho, _ = QFileDialog.getSaveFileName(parent, "Exportar protocolos", sugestao,
                                             f"Protocolos do Ipê (*{PA.EXTENSAO} *.json)")
    if not caminho:
        return None
    dados = PA.montar(settings, [genericos[i] for i in gi], [mamografia[i] for i in mi])
    p = PA.salvar(caminho, dados)
    if settings is not None:
        settings.set("protocolos.pasta", str(p.parent))
    QMessageBox.information(parent, "Exportar protocolos",
                            f"{len(gi) + len(mi)} protocolo(s) exportado(s) para:\n{p}")
    return p


def ler_para_importar(parent, settings) -> tuple[list[dict], list[dict], bool] | None:
    """Abre o arquivo e pergunta quais entram. Devolve (de etapas, de mamografia, substituir)."""
    pasta = settings.get("protocolos.pasta", str(Path.home())) if settings is not None else str(Path.home())
    caminho, _ = QFileDialog.getOpenFileName(parent, "Importar protocolos", pasta,
                                             f"Protocolos do Ipê (*{PA.EXTENSAO} *.json)")
    if not caminho:
        return None
    try:
        dados = PA.ler(caminho)
    except PA.ArquivoInvalido as e:
        QMessageBox.warning(parent, "Importar protocolos", f"Não deu para importar: {e}.")
        return None
    if settings is not None:
        settings.set("protocolos.pasta", str(Path(caminho).parent))
    presets = (settings.get("viewer.wl_presets", {}) if settings is not None else {}) or {}
    gen = PA.ajustar_janelas(dados["hanging_protocols"], dados.get("wl_presets", {}) or {}, presets)
    mg = copy.deepcopy(dados["mg_protocols"])
    origem = dados.get("programa", "") + (f", {dados['criado']}" if dados.get("criado") else "")
    dlg = EscolherProtocolos("Importar protocolos", gen, mg,
                             f"Arquivo de {origem}. Marque os que entram; nada do que você já tem é apagado.",
                             com_substituir=True, parent=parent)
    if dlg.exec() != QDialog.Accepted:
        return None
    gi, mi = dlg.escolhidos()
    return [gen[i] for i in gi], [mg[i] for i in mi], dlg.substituir.isChecked()


def entregar(parent, settings, tipo: str, protos: list[dict], substituir: bool) -> list[str]:
    """Os protocolos do outro tipo: para o editor dele, se estiver aberto na mesma janela; senão, direto para as
    configurações."""
    if not protos:
        return []
    janela = parent.window() if parent is not None else None
    editor = getattr(janela, "hp_editor" if tipo == "g" else "mg_editor", None)
    if editor is not None and editor is not parent and hasattr(editor, "receber_importados"):
        return editor.receber_importados(protos, substituir)
    chave = "hanging_protocols" if tipo == "g" else "mg_protocols"
    if tipo == "g":
        from ipe.ui.viewer import hanging as H
        atuais = [H.convertido(dict(p)) for p in H.protocols(settings)]
    else:
        from ipe.imaging import mammo as M
        atuais = M.mg_protocols(settings)
    lista, nomes = PA.juntar(atuais, protos, substituir)
    settings.set(chave, lista)
    try:
        settings.save()
    except Exception:  # noqa: BLE001
        log.debug("salvar configurações", exc_info=True)
    return nomes
