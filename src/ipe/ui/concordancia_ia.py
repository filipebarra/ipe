"""Concordância das IAs (0.100.180): quanto o médico aceita e recusa de cada IA.

Pedido dele (08/12/2026): melhorar uma IA a partir das próprias recusas. Esta janela mostra o que já foi revisado,
só com números (sem dado de paciente), lido do banco (`repo.concordancia_ia`, também pelo servidor central):

- IAs que apontam achados: por ferramenta, os sugeridos, confirmados, corrigidos e descartados, a taxa de aceite e a
  de descarte; ao escolher uma, o detalhe por tipo de achado, por revisor e por versão do modelo;
- classificações de exame (densidade mamária, calcificação vascular): a tabela IA × médico, a concordância e o kappa.

"Exportar para treinar IA" (Exportar ▸ Para treinar IA) usa a mesma revisão: o confirmado vira rótulo e o descartado,
exemplo negativo.
"""
from __future__ import annotations

import csv
import importlib
import logging

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDateEdit, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

log = logging.getLogger(__name__)

COLUNAS = ["IA", "Modelo", "Exames", "Achados", "Não revisados", "Confirmados", "Corrigidos", "Descartados",
           "Aceite", "Descarte"]


def nome_da_ferramenta(chave: str) -> str:
    """O nome que a IA tem na tela (NOME_CADIA ou TITULO do módulo); senão, a chave."""
    from ipe.ai import ferramentas as F
    if chave == "posicionamento":
        return "Posicionamento da mamografia"
    mod = F.GENERICAS.get(chave)
    if mod:
        try:
            m = importlib.import_module(mod)
            for atr in ("NOME_CADIA", "NOME", "TITULO"):
                v = getattr(m, atr, None)
                if isinstance(v, str) and v:
                    return v
        except Exception:  # noqa: BLE001
            log.debug("nome da ferramenta %s", chave, exc_info=True)
    if chave.startswith("externo:"):
        return f"Modelo externo: {chave[8:]}"
    return chave


def _pct(v) -> str:
    return "—" if v is None else f"{100 * v:.0f}%"


def _item(txt, num=None) -> QTableWidgetItem:
    it = QTableWidgetItem(str(txt))
    if num is not None:
        it.setData(Qt.UserRole, num)
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it


class ConcordanciaIAJanela(QDialog):
    def __init__(self, main, repo=None, parent=None) -> None:
        super().__init__(parent or (main if isinstance(main, QWidget) else None))
        self.setWindowTitle("Concordância das IAs")
        self.resize(1050, 680)
        self.main = main
        self.repo = repo if repo is not None else main.repo
        self.dados: dict = {}
        lay = QVBoxLayout(self)
        expl = QLabel("Quanto você aceita e recusa de cada IA, pelos achados revisados (confirmar, corrigir, "
                      "descartar) e pelas classificações confirmadas. Só números, sem dados de paciente. "
                      "Para melhorar um modelo com as suas recusas: Exportar ▸ Para treinar IA (o confirmado vira "
                      "rótulo; o descartado, exemplo negativo).")
        expl.setWordWrap(True)
        lay.addWidget(expl)
        topo = QHBoxLayout()
        self.c_periodo = QCheckBox("Só as IAs rodadas de")
        self.de = QDateEdit(QDate.currentDate().addMonths(-6))
        self.ate = QDateEdit(QDate.currentDate())
        for d in (self.de, self.ate):
            d.setCalendarPopup(True)
            d.setDisplayFormat("dd/MM/yyyy")
            d.setEnabled(False)
        self.c_periodo.toggled.connect(lambda on: (self.de.setEnabled(on), self.ate.setEnabled(on)))
        b_at = QPushButton("Atualizar")
        b_at.clicked.connect(self.carregar)
        b_csv = QPushButton("Exportar CSV…")
        b_csv.clicked.connect(self.exportar_csv)
        topo.addWidget(self.c_periodo)
        topo.addWidget(self.de)
        topo.addWidget(QLabel("até"))
        topo.addWidget(self.ate)
        topo.addWidget(b_at)
        topo.addStretch(1)
        topo.addWidget(b_csv)
        lay.addLayout(topo)

        div = QSplitter(Qt.Vertical)
        self.t_ias = QTableWidget(0, len(COLUNAS))
        self.t_ias.setHorizontalHeaderLabels(COLUNAS)
        self.t_ias.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t_ias.setSelectionMode(QAbstractItemView.SingleSelection)
        self.t_ias.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t_ias.itemSelectionChanged.connect(self._detalhe)
        self.t_det = QTableWidget(0, 8)
        self.t_det.setHorizontalHeaderLabels(["Por", "Valor", "Achados", "Não revisados", "Confirmados",
                                              "Corrigidos", "Descartados", "Aceite"])
        self.t_det.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.t_cls = QTableWidget(0, 5)
        self.t_cls.setHorizontalHeaderLabels(["Classificação", "Exames confirmados", "Concordância", "Kappa",
                                              "IA × médico (linhas: IA; colunas: médico)"])
        self.t_cls.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        for w, titulo in ((self.t_ias, "IAs que apontam achados"),
                          (self.t_det, "Detalhe da IA escolhida"),
                          (self.t_cls, "Classificações de exame")):
            caixa = QWidget()
            v = QVBoxLayout(caixa)
            v.setContentsMargins(0, 4, 0, 0)
            v.addWidget(QLabel(f"<b>{titulo}</b>"))
            v.addWidget(w)
            div.addWidget(caixa)
        lay.addWidget(div, 1)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        lay.addWidget(self.aviso)
        self.carregar()

    def carregar(self) -> None:
        desde = ate = ""
        if self.c_periodo.isChecked():
            desde, ate = self.de.date().toString("yyyy-MM-dd"), self.ate.date().toString("yyyy-MM-dd")
        try:
            self.dados = self.repo.concordancia_ia(desde, ate) or {}
        except Exception as e:  # noqa: BLE001
            log.exception("concordância das IAs")
            self.aviso.setText(f"Não deu para ler: {e}")
            self.dados = {}
        ach = self.dados.get("achados") or []
        self.t_ias.setRowCount(len(ach))
        for r, d in enumerate(ach):
            vals = [(nome_da_ferramenta(d["ferramenta"]), None), (d.get("modelo") or "", None),
                    (d["exames"], d["exames"]), (d["total"], d["total"]), (d["sugerido"], d["sugerido"]),
                    (d["confirmado"], d["confirmado"]), (d["corrigido"], d["corrigido"]),
                    (d["descartado"], d["descartado"]), (_pct(d["aceite"]), d["aceite"] or 0),
                    (_pct(d["descarte"]), d["descarte"] or 0)]
            for c, (txt, num) in enumerate(vals):
                self.t_ias.setItem(r, c, _item(txt, num))
        cls = self.dados.get("classificacoes") or []
        self.t_cls.setRowCount(len(cls))
        for r, d in enumerate(cls):
            cats = d["categorias"]
            mat = "  ·  ".join(f"{a}: " + " ".join(f"{d['matriz'][a][b]}" for b in cats) for a in cats)
            for c, (txt, num) in enumerate([(d["nome"], None), (d["n"], d["n"]), (_pct(d["concordancia"]), None),
                                            (f"{d['kappa']:.2f}", None),
                                            (f"[{' '.join(cats)}]  {mat}", None)]):
                self.t_cls.setItem(r, c, _item(txt, num))
        self.t_det.setRowCount(0)
        rev = sum(d["revisados"] for d in ach)
        self.aviso.setText(f"{len(ach)} IA(s) com achados, {rev} achado(s) revisado(s); "
                           f"{len(cls)} classificação(ões) com confirmações." if ach or cls
                           else "Nenhum achado de IA nem classificação revisada ainda.")
        if ach:
            self.t_ias.selectRow(0)

    def _detalhe(self) -> None:
        r = self.t_ias.currentRow()
        ach = self.dados.get("achados") or []
        if not 0 <= r < len(ach):
            return
        d = ach[r]
        linhas = []
        for por, chave in (("Tipo", "por_tipo"), ("Revisor", "por_revisor"), ("Versão", "por_versao")):
            for valor, t in (d.get(chave) or {}).items():
                linhas.append((por, valor or "—", t))
        self.t_det.setRowCount(len(linhas))
        for i, (por, valor, t) in enumerate(linhas):
            for c, (txt, num) in enumerate([(por, None), (valor, None), (t["total"], t["total"]),
                                            (t["sugerido"], t["sugerido"]), (t["confirmado"], t["confirmado"]),
                                            (t["corrigido"], t["corrigido"]), (t["descartado"], t["descartado"]),
                                            (_pct(t["aceite"]), None)]):
                self.t_det.setItem(i, c, _item(txt, num))

    def exportar_csv(self) -> None:
        if not self.dados.get("achados") and not self.dados.get("classificacoes"):
            QMessageBox.information(self, "Concordância das IAs", "Nada para exportar.")
            return
        caminho, _ = QFileDialog.getSaveFileName(self, "Exportar CSV", "concordancia_ias.csv", "CSV (*.csv)")
        if not caminho:
            return
        gravar_csv(self.dados, caminho)
        self.aviso.setText(f"Gravado: {caminho}")


def gravar_csv(dados: dict, caminho) -> None:
    with open(caminho, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["ia", "nome", "modelo", "por", "valor", "achados", "nao_revisados", "confirmados", "corrigidos",
                    "descartados", "aceite", "descarte"])
        for d in dados.get("achados") or []:
            nome = nome_da_ferramenta(d["ferramenta"])
            linhas = [("total", "", d)] + [(por, v, t) for por, chave in (("tipo", "por_tipo"), ("revisor", "por_revisor"),
                                                                           ("versao", "por_versao"))
                                           for v, t in (d.get(chave) or {}).items()]
            for por, v, t in linhas:
                w.writerow([d["ferramenta"], nome, d.get("modelo", ""), por, v, t["total"], t["sugerido"],
                            t["confirmado"], t["corrigido"], t["descartado"],
                            "" if t["aceite"] is None else t["aceite"], "" if t["descarte"] is None else t["descarte"]])
        for d in dados.get("classificacoes") or []:
            w.writerow([])
            w.writerow([d["nome"], f"n={d['n']}", f"concordancia={d['concordancia']}", f"kappa={d['kappa']}"])
            w.writerow(["IA \\ médico"] + d["categorias"])
            for a in d["categorias"]:
                w.writerow([a] + [d["matriz"][a][b] for b in d["categorias"]])


def abrir(main, repo=None):
    j = getattr(main, "_concordancia_ia", None)
    if j is not None and j.isVisible():
        j.carregar()
        j.raise_()
        j.activateWindow()
        return j
    j = ConcordanciaIAJanela(main, repo)
    main._concordancia_ia = j
    j.show()
    return j
