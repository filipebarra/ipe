"""Painel "Anotar para IA" (0.100.183): a árvore de classes e as ROIs com classe. A lógica está em
core/anotacao_ia.py."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from ipe.core import anotacao_ia as AI

log = logging.getLogger(__name__)


def _icone(cor: str) -> QIcon:
    pm = QPixmap(14, 14)
    pm.fill(QColor(cor))
    return QIcon(pm)


class AnotacaoPainel(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent or tab, Qt.Tool)
        self.tab = tab
        self.settings = tab.settings
        self.arv = AI.carregar(self.settings)
        self.setWindowTitle("Anotar para IA — classes")
        self.resize(380, 560)
        lay = QVBoxLayout(self)
        dica = QLabel("Escolha uma classe e desenhe com <b>Elipse</b>, <b>Retângulo</b> ou <b>Polígono</b>: a ROI "
                      "nova recebe a classe (nome e cor). A exportação “para treinar IA” usa o nome como rótulo.")
        dica.setWordWrap(True)
        lay.addWidget(dica)
        self.arvore = QTreeWidget()
        self.arvore.setHeaderLabels(["Classe", "Rótulo", "No exame"])
        self.arvore.currentItemChanged.connect(lambda *_a: self._classe_mudou())
        lay.addWidget(self.arvore, 1)
        for linha in ((("+ Grupo", self.novo_grupo), ("+ Classe", self.nova_classe), ("Renomear", self.renomear)),
                      (("Cor…", self.mudar_cor), ("Remover", self.remover)),
                      (("Importar classes…", self.importar_arvore), ("Exportar classes…", self.exportar_arvore))):
            h = QHBoxLayout()
            for texto, fn in linha:
                b = QPushButton(texto)
                b.clicked.connect(fn)
                h.addWidget(b)
            lay.addLayout(h)
        self.c_ativa = QCheckBox("Anotar com a classe escolhida")
        self.c_ativa.setChecked(True)
        self.c_ativa.toggled.connect(lambda _on: self._classe_mudou())
        lay.addWidget(self.c_ativa)
        b = QPushButton("Dar a classe à ROI selecionada")
        b.clicked.connect(self.aplicar_na_selecionada)
        lay.addWidget(b)
        h = QHBoxLayout()
        for texto, fn in (("Exportar anotações…", self.exportar_resultados),
                          ("Importar anotações…", self.importar_resultados)):
            b = QPushButton(texto)
            b.clicked.connect(fn)
            h.addWidget(b)
        lay.addLayout(h)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        self._encher()
        # a coluna "No exame" acompanha as ROIs desenhadas com o painel aberto
        self._vps_ligados = []
        for vp in getattr(tab, "viewports", []) or []:
            try:
                vp.sig.annotations_changed.connect(self._atualizar_contagem)
                self._vps_ligados.append(vp)
            except Exception:  # noqa: BLE001
                pass

    def _atualizar_contagem(self, *_a) -> None:
        cont = self._contagem()
        raiz = self.arvore.invisibleRootItem()
        for i in range(raiz.childCount()):
            gi = raiz.child(i)
            for j in range(gi.childCount()):
                ci = gi.child(j)
                d = ci.data(0, Qt.UserRole)
                if d and d[0] == "c":
                    ci.setText(2, str(cont.get(d[1], 0)))

    # ------------------------------------------------------------------ árvore
    def _contagem(self) -> dict[str, int]:
        from ipe.imaging import measure as M
        n: dict[str, int] = {}
        try:
            regs = self.tab.repo.annotations_for_studies([self.tab.study_uid])
        except Exception:  # noqa: BLE001
            return n
        for r in regs:
            try:
                a = M.Annotation.from_record(r)
            except Exception:  # noqa: BLE001
                continue
            cid = (a.meta or {}).get("classe")
            if cid:
                n[cid] = n.get(cid, 0) + 1
        return n

    def _encher(self, escolher: str | None = None) -> None:
        cont = self._contagem()
        self.arvore.blockSignals(True)
        self.arvore.clear()
        alvo = None
        for g in self.arv["grupos"]:
            gi = QTreeWidgetItem([g["nome"], "", ""])
            gi.setData(0, Qt.UserRole, ("g", g["nome"]))
            self.arvore.addTopLevelItem(gi)
            for c in g["classes"]:
                ci = QTreeWidgetItem([c["nome"], str(c["rotulo"]), str(cont.get(c["id"], 0))])
                ci.setIcon(0, _icone(c["cor"]))
                ci.setData(0, Qt.UserRole, ("c", c["id"]))
                gi.addChild(ci)
                if c["id"] == escolher or (alvo is None and escolher is None):
                    alvo = ci
            gi.setExpanded(True)
        self.arvore.blockSignals(False)
        if alvo is not None:
            self.arvore.setCurrentItem(alvo)
        self._classe_mudou()

    def _guardar(self, escolher: str | None = None) -> None:
        self.arv = AI.normalizar(self.arv)
        AI.guardar(self.settings, self.arv)
        self._encher(escolher)

    def classe_escolhida(self) -> dict | None:
        it = self.arvore.currentItem()
        if it is None:
            return None
        tipo, valor = it.data(0, Qt.UserRole)
        return AI.classe(self.arv, valor) if tipo == "c" else None

    def _grupo_escolhido(self) -> str:
        it = self.arvore.currentItem()
        if it is None:
            return self.arv["grupos"][0]["nome"] if self.arv["grupos"] else "Achados"
        if it.parent() is not None:
            it = it.parent()
        return it.data(0, Qt.UserRole)[1]

    def _classe_mudou(self) -> None:
        c = self.classe_escolhida() if self.c_ativa.isChecked() else None
        for vp in getattr(self.tab, "viewports", []):
            vp.classe_anotacao = c
        self.info.setText(f"Classe ativa: <b>{c['nome']}</b> (rótulo {c['rotulo']})" if c else
                          "Nenhuma classe ativa: as ROIs saem sem classe.")

    def novo_grupo(self, nome: str | None = None) -> None:
        if nome is None:
            nome, ok = QInputDialog.getText(self, "Novo grupo", "Nome do grupo:")
            if not ok or not nome.strip():
                return
        self.arv["grupos"].append({"nome": nome.strip(), "classes": []})
        self._guardar()

    def nova_classe(self, nome: str | None = None, grupo: str | None = None) -> None:
        if nome is None:
            nome, ok = QInputDialog.getText(self, "Nova classe", "Nome da classe (ex.: nódulo, calcificação):")
            if not ok or not nome.strip():
                return
        grupo = grupo or self._grupo_escolhido()
        self.arv = AI.nova_classe(self.arv, grupo, nome.strip())
        nova = [c for c in AI.classes(self.arv) if c["nome"] == nome.strip() and c["grupo"] == grupo][-1]
        self._guardar(nova["id"])

    def renomear(self) -> None:
        it = self.arvore.currentItem()
        if it is None:
            return
        tipo, valor = it.data(0, Qt.UserRole)
        nome, ok = QInputDialog.getText(self, "Renomear", "Nome:", text=it.text(0))
        if not ok or not nome.strip():
            return
        for g in self.arv["grupos"]:
            if tipo == "g" and g["nome"] == valor:
                g["nome"] = nome.strip()
            for c in g["classes"]:
                if tipo == "c" and c["id"] == valor:
                    c["nome"] = nome.strip()     # o id fica: as ROIs já feitas continuam da classe
        self._guardar(valor if tipo == "c" else None)

    def mudar_cor(self) -> None:
        c = self.classe_escolhida()
        if c is None:
            return
        cor = QColorDialog.getColor(QColor(c["cor"]), self, "Cor da classe")
        if not cor.isValid():
            return
        for g in self.arv["grupos"]:
            for x in g["classes"]:
                if x["id"] == c["id"]:
                    x["cor"] = cor.name()
        self._guardar(c["id"])

    def remover(self) -> None:
        it = self.arvore.currentItem()
        if it is None:
            return
        tipo, valor = it.data(0, Qt.UserRole)
        if QMessageBox.question(self, "Remover", f"Remover “{it.text(0)}” da árvore? As ROIs já feitas continuam "
                                "no exame, com o nome que têm.") != QMessageBox.Yes:
            return
        if tipo == "g":
            self.arv["grupos"] = [g for g in self.arv["grupos"] if g["nome"] != valor]
        else:
            for g in self.arv["grupos"]:
                g["classes"] = [c for c in g["classes"] if c["id"] != valor]
        self._guardar()

    def importar_arvore(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Importar classes", str(Path.home()),
                                           f"Classes do Ipê (*{AI.EXT_ARVORE} *.json)")
        if not p:
            return
        try:
            arv = AI.ler_arvore(p)
        except AI.FormatoInvalido as e:
            QMessageBox.warning(self, "Importar classes", f"Não deu: {e}.")
            return
        if self.arv["grupos"] and QMessageBox.question(
                self, "Importar classes", "Trocar a árvore atual pela do arquivo?") != QMessageBox.Yes:
            return
        self.arv = arv
        self._guardar()

    def exportar_arvore(self) -> None:
        p, _ = QFileDialog.getSaveFileName(self, "Exportar classes", str(Path.home() / ("classes" + AI.EXT_ARVORE)),
                                           f"Classes do Ipê (*{AI.EXT_ARVORE} *.json)")
        if p:
            AI.salvar_arvore(p, self.arv)

    # ------------------------------------------------------------------ ROIs
    def aplicar_na_selecionada(self) -> bool:
        c = self.classe_escolhida()
        vp = getattr(self.tab, "active", None)
        a = getattr(vp, "selected", None) if vp is not None else None
        if c is None or a is None or a.kind not in AI.KINDS:
            QMessageBox.information(self, "Anotar", "Escolha uma classe e selecione uma ROI (elipse, retângulo ou "
                                    "polígono) com Selecionar medida.")
            return False
        AI.aplicar(a, c)
        vp._store("save", a)
        vp.update()
        self._encher(c["id"])
        return True

    def exportar_resultados(self, caminho: str | None = None) -> Path | None:
        if caminho is None:
            caminho, _ = QFileDialog.getSaveFileName(self, "Exportar anotações",
                                                     str(Path.home() / ("anotacoes" + AI.EXT_RESULTADOS)),
                                                     f"Anotações do Ipê (*{AI.EXT_RESULTADOS} *.json)")
            if not caminho:
                return None
        estudos = list(dict.fromkeys(getattr(self.tab, "study_order", None) or [self.tab.study_uid]))
        p, n = AI.exportar_resultados(self.tab.repo, estudos, self.arv, caminho)
        self.info.setText(f"{n} contorno(s) exportado(s) para {p.name}.")
        return p

    def importar_resultados(self, caminho: str | None = None) -> tuple[int, int]:
        if caminho is None:
            caminho, _ = QFileDialog.getOpenFileName(self, "Importar anotações", str(Path.home()),
                                                     f"Anotações do Ipê (*{AI.EXT_RESULTADOS} *.json)")
            if not caminho:
                return 0, 0
        try:
            dados = AI.ler_resultados(caminho)
        except AI.FormatoInvalido as e:
            QMessageBox.warning(self, "Importar anotações", f"Não deu: {e}.")
            return 0, 0
        loja = None
        for vp in getattr(self.tab, "viewports", []):
            loja = getattr(vp, "annotation_store", None)
            if loja is not None:
                break
        if loja is None:
            return 0, 0
        # classes do arquivo que faltam na árvore entram nela
        ids = {c["id"] for c in AI.classes(self.arv)}
        for c in dados.get("classes", []):
            if c["id"] not in ids:
                g = next((x for x in self.arv["grupos"] if x["nome"] == c.get("grupo")), None)
                if g is None:
                    g = {"nome": c.get("grupo") or "Importadas", "classes": []}
                    self.arv["grupos"].append(g)
                g["classes"].append({k: c[k] for k in ("id", "nome", "rotulo", "cor") if k in c})
        AI.guardar(self.settings, self.arv)
        self.arv = AI.carregar(self.settings)
        criados, faltou = AI.importar_resultados(self.tab.repo, dados, loja.save)
        for vp in getattr(self.tab, "viewports", []):
            if vp.frames and hasattr(vp, "_load_annotations"):
                vp.annotations = vp._load_annotations()
            vp.update()
        self._encher()
        from ipe.core.i18n import tr
        self.info.setText(tr(f"{criados} contorno(s) importado(s)")
                          + (tr(f"; {faltou} sem a imagem neste banco.") if faltou else "."))
        return criados, faltou

    def closeEvent(self, e) -> None:  # noqa: N802
        for vp in getattr(self.tab, "viewports", []):
            vp.classe_anotacao = None
        for vp in getattr(self, "_vps_ligados", []):
            try:
                vp.sig.annotations_changed.disconnect(self._atualizar_contagem)
            except (RuntimeError, TypeError):
                pass
        self._vps_ligados = []
        super().closeEvent(e)


def abrir_anotacao(tab) -> AnotacaoPainel:
    p = getattr(tab, "_anotacao_painel", None)
    if p is None or not p.isVisible():
        p = AnotacaoPainel(tab)
        tab._anotacao_painel = p
    p.show()
    p.raise_()
    return p
