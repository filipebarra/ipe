"""“O que mudou?” em lote (0.100.197).

Pedido dele: *"é possível que no 'what changed' eu escolha várias sequências? abre uma aba onde eu seleciono
sequências do 1º, 2º, 3º... estudos e tudo é comparado? hoje eu comparo somente uma sequência."*

A janela lista os exames do paciente (mesma modalidade), do mais recente ao mais antigo, cada um com as suas séries
para marcar. Marcar uma série marca sozinho a mais parecida nos outros exames (dá para desligar). A lista de baixo
mostra o que vai ser comparado: cada série marcada × a mais parecida marcada no exame marcado logo antes (e, com
“também com o mais antigo”, com o exame basal). “Comparar tudo” roda os pares um atrás do outro, grava cada mapa no
exame da série mais nova (um mapa e um anterior registrado por série) e mostra a tabela com o resumo de cada par;
duplo clique abre o par lado a lado.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QHBoxLayout, QLabel, QListWidget, QMessageBox, QProgressDialog,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ipe.core.i18n import tr
from ipe.imaging import mudanca as MU

log = logging.getLogger(__name__)

PAPEL = Qt.UserRole


class LoteDialog(QDialog):
    """Exames e séries para marcar, as opções e a prévia dos pares."""

    def __init__(self, repo, study_atual: str, serie_atual: str | None = None, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.setWindowTitle(tr("O que mudou? — em lote"))
        self.resize(900, 640)
        lay = QVBoxLayout(self)
        dica = QLabel(tr("Marque as séries de cada exame. Cada série é comparada com a mais parecida marcada no "
                         "exame marcado logo antes dela (1º × 2º, 2º × 3º…)."))
        dica.setWordWrap(True)
        lay.addWidget(dica)
        div = QSplitter(Qt.Vertical)
        self.arvore = QTreeWidget()
        self.arvore.setHeaderLabels([tr("Exame / série"), tr("Imagens")])
        self.arvore.setColumnWidth(0, 640)
        div.addWidget(self.arvore)
        baixo = QWidget()
        bl = QVBoxLayout(baixo)
        bl.setContentsMargins(0, 0, 0, 0)
        self.l_pares = QLabel()
        bl.addWidget(self.l_pares)
        self.pares = QListWidget()
        bl.addWidget(self.pares)
        div.addWidget(baixo)
        div.setSizes([380, 180])
        lay.addWidget(div, 1)

        opc = QHBoxLayout()
        self.k_parecidas = QCheckBox(tr("Marcar as parecidas nos outros exames"))
        self.k_parecidas.setChecked(True)
        opc.addWidget(self.k_parecidas)
        self.k_basal = QCheckBox(tr("Também comparar com o exame mais antigo"))
        self.k_basal.setToolTip(tr("Além do exame logo antes, cada série é comparada com a do exame mais antigo "
                                   "marcado (o basal)."))
        self.k_basal.toggled.connect(self.atualizar_pares)
        opc.addWidget(self.k_basal)
        opc.addStretch(1)
        b_nada = QPushButton(tr("Desmarcar tudo"))
        b_nada.clicked.connect(self.desmarcar_tudo)
        opc.addWidget(b_nada)
        lay.addLayout(opc)

        f = QFormLayout()
        self.c_modo = QComboBox()
        self.c_modo.addItem(tr("Automático (por partes na coluna e no joelho)"), "")
        for k, v in MU.MODOS.items():
            self.c_modo.addItem(tr(v), k)
        f.addRow(tr("Alinhamento:"), self.c_modo)
        self.s_lim = QDoubleSpinBox()
        self.s_lim.setRange(2.0, 8.0)
        self.s_lim.setSingleStep(0.5)
        self.s_lim.setValue(MU.LIMIAR_Z)
        f.addRow(tr("Limiar (z):"), self.s_lim)
        self.s_min = QDoubleSpinBox()
        self.s_min.setRange(0.01, 50.0)
        self.s_min.setDecimals(2)
        self.s_min.setValue(MU.MIN_ML)
        self.s_min.setSuffix(" mL")
        f.addRow(tr("Menor região:"), self.s_min)
        lay.addLayout(f)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = bb.button(QDialogButtonBox.Ok)
        self.ok.setText(tr("Comparar tudo"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

        self.datas: dict[str, str] = {}
        self._mexendo = False
        self._encher(study_atual)
        self.arvore.itemChanged.connect(self._mudou)
        if serie_atual:
            it = self._item_da_serie(serie_atual)
            if it is not None:
                it.setCheckState(0, Qt.Checked)           # já marca a do quadro ativo (e as parecidas)
        self.atualizar_pares()

    # ---------------------------------------------------------------- lista
    def _encher(self, study_atual: str) -> None:
        self.arvore.clear()
        for i, (st, data) in enumerate(MU.exames_do_paciente(self.repo, study_atual)):
            self.datas[st] = data
            info = self.repo.study_info(st) or {}
            rotulo = f"{MU._data(data)} · {info.get('description') or ''} ({info.get('modalities') or ''})"
            if st == study_atual:
                rotulo += "  — " + tr("exame aberto")
            top = QTreeWidgetItem([rotulo, ""])
            top.setData(0, PAPEL, ("exame", st))
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            self.arvore.addTopLevelItem(top)
            for se in MU.series_do_exame(self.repo, st):
                n = getattr(se, "num_images", "") or ""
                filho = QTreeWidgetItem([f"{se.series_number or ''}  {se.description or tr('(sem descrição)')}",
                                         str(n)])
                filho.setData(0, PAPEL, ("serie", se.series_uid))
                filho.setFlags(filho.flags() | Qt.ItemIsUserCheckable)
                filho.setCheckState(0, Qt.Unchecked)
                top.addChild(filho)
            top.setExpanded(i < 4)

    def _item_da_serie(self, uid: str):
        for i in range(self.arvore.topLevelItemCount()):
            top = self.arvore.topLevelItem(i)
            for j in range(top.childCount()):
                if top.child(j).data(0, PAPEL) == ("serie", uid):
                    return top.child(j)
        return None

    def marcadas(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for i in range(self.arvore.topLevelItemCount()):
            top = self.arvore.topLevelItem(i)
            st = top.data(0, PAPEL)[1]
            ss = [top.child(j).data(0, PAPEL)[1] for j in range(top.childCount())
                  if top.child(j).checkState(0) == Qt.Checked]
            if ss:
                out[st] = ss
        return out

    def desmarcar_tudo(self) -> None:
        self._mexendo = True
        for i in range(self.arvore.topLevelItemCount()):
            top = self.arvore.topLevelItem(i)
            for j in range(top.childCount()):
                top.child(j).setCheckState(0, Qt.Unchecked)
        self._mexendo = False
        self.atualizar_pares()

    def _mudou(self, item, col) -> None:
        if self._mexendo or col != 0:
            return
        papel = item.data(0, PAPEL)
        if not papel or papel[0] != "serie":
            return
        if item.checkState(0) == Qt.Checked and self.k_parecidas.isChecked():
            self._mexendo = True
            try:
                pa = MU.parametros(self.repo, papel[1])
                meu = item.parent()
                for i in range(self.arvore.topLevelItemCount()):
                    top = self.arvore.topLevelItem(i)
                    if top is meu:
                        continue
                    melhor, pts_m = None, 0.0
                    for j in range(top.childCount()):
                        f = top.child(j)
                        m = MU.mesma_sequencia(pa, MU.parametros(self.repo, f.data(0, PAPEL)[1]))
                        if m is not None and m[0] > pts_m:
                            melhor, pts_m = f, m[0]
                    if melhor is not None:
                        melhor.setCheckState(0, Qt.Checked)
            finally:
                self._mexendo = False
        self.atualizar_pares()

    # ---------------------------------------------------------------- prévia
    def tarefas(self):
        return MU.tarefas_em_lote(self.repo, self.marcadas(), self.datas, self.k_basal.isChecked())

    def atualizar_pares(self, *_a) -> None:
        tarefas, sem_par = self.tarefas()
        self.pares.clear()
        for t in tarefas:
            da = (self.repo.series_meta(t.par.serie_a) or {}).get("description") or ""
            txt = f"{MU._data(t.data_a)} {da}   ⟷   {MU._data(t.par.data_b)} {t.par.desc_b}"
            if t.par.avisos:
                txt += "   (" + "; ".join(tr(a) for a in t.par.avisos) + ")"
            self.pares.addItem(txt)
        for uid, motivo in sem_par:
            d = (self.repo.series_meta(uid) or {}).get("description") or uid
            self.pares.addItem(f"✗ {d}: {tr(motivo)}")
        self.l_pares.setText(tr("Comparações: {}").format(len(tarefas)))
        self.ok.setEnabled(bool(tarefas))

    def opcoes(self) -> dict:
        return {"modo": self.c_modo.currentData() or None, "limiar": self.s_lim.value(), "min_ml": self.s_min.value()}


class LoteResultadoDialog(QDialog):
    """Uma linha por par; duplo clique abre o par lado a lado."""

    COLUNAS = ["Exame", "Série", "Comparado com", "Novas", "Aumentaram", "Diminuíram", "Resumo"]

    def __init__(self, tab, linhas: list[dict], parent=None):
        super().__init__(parent)
        self.tab, self.linhas = tab, linhas
        self.setWindowTitle(tr("O que mudou? — em lote"))
        self.resize(980, 420)
        lay = QVBoxLayout(self)
        ok = sum(1 for li in linhas if li.get("res") is not None)
        lay.addWidget(QLabel(tr("{} de {} comparações feitas. Duplo clique abre o par lado a lado.").format(
            ok, len(linhas))))
        t = QTableWidget(len(linhas), len(self.COLUNAS))
        t.setHorizontalHeaderLabels([tr(c) for c in self.COLUNAS])
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.setSelectionBehavior(QTableWidget.SelectRows)
        for r, li in enumerate(linhas):
            par = li["tarefa"].par
            da = (tab.repo.series_meta(par.serie_a) or {}).get("description") or ""
            res = li.get("res")
            if res is not None:
                c = MU.contagem(res)
                vals = [str(c["nova"][0]), str(c["aumentou"][0]), str(c["diminuiu"][0]), tr(MU.frase(res, par.data_b))]
            else:
                vals = ["", "", "", tr("Não consegui comparar: {}").format(tr(li.get("erro") or ""))]
            for col, v in enumerate([MU._data(li["tarefa"].data_a), da, f"{MU._data(par.data_b)} {par.desc_b}"]
                                    + vals):
                t.setItem(r, col, QTableWidgetItem(v))
        t.resizeColumnsToContents()
        t.horizontalHeader().setStretchLastSection(True)
        t.cellDoubleClicked.connect(self.abrir)
        self.tabela = t
        lay.addWidget(t)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def abrir(self, row: int, _col: int = 0) -> None:
        li = self.linhas[row]
        if li.get("gravados"):
            from ipe.ui.viewer import mudanca_ui as MUI
            MUI._mostrar(self.tab, li["tarefa"].par.serie_a, li["gravados"])


def executar_lote(tab, tarefas=None, opcoes: dict | None = None):
    """Abre a janela (sem `tarefas`) e roda tudo. Devolve a lista de linhas {tarefa, res, gravados, erro} ou None."""
    vp = getattr(tab, "active", None)
    serie = tab._source_series(vp) if vp is not None else None
    study = ((tab.repo.series_meta(serie) or {}).get("study_uid") if serie else None) or getattr(vp, "study_uid", None)
    if tarefas is None:
        if not study:
            QMessageBox.information(tab, tr("O que mudou?"), tr("Abra um exame do paciente primeiro."))
            return None
        dlg = LoteDialog(tab.repo, study, serie, tab)
        if dlg.exec() != QDialog.Accepted:
            return None
        tarefas, _sem = dlg.tarefas()
        opcoes = dlg.opcoes()
    opcoes = opcoes or {}
    if not tarefas:
        return None
    from ipe.ui.viewer import mudanca_ui as MUI
    prog = QProgressDialog(tr("Comparando…"), tr("Parar"), 0, len(tarefas), tab)
    prog.setWindowTitle(tr("O que mudou? — em lote"))
    prog.setWindowModality(Qt.WindowModal)
    prog.setMinimumDuration(200)
    linhas: list[dict] = []
    parou = False
    for i, t in enumerate(tarefas):
        da = (tab.repo.series_meta(t.par.serie_a) or {}).get("description") or ""
        cab = tr("Par {} de {}: {} × {}").format(i + 1, len(tarefas), f"{MU._data(t.data_a)} {da}",
                                                 MU._data(t.par.data_b))

        def andar(feito, total, texto, cab=cab):
            prog.setLabelText(cab + "\n" + tr(texto) + "…")
            QApplication.processEvents()
            return not prog.wasCanceled()
        prog.setValue(i)
        prog.setLabelText(cab)
        QApplication.processEvents()
        if prog.wasCanceled():
            parou = True
            break
        li = {"tarefa": t, "res": None, "gravados": {}, "erro": ""}
        try:
            A, frames_a, res = MUI._calcular_par(tab, t.par.serie_a, t.par, opcoes.get("modo"), opcoes.get("limiar"),
                                                 opcoes.get("min_ml"), andar)
            li["res"] = res
            li["gravados"] = MUI._gravar_par(tab, res, A, frames_a, t.study_a, t.par.serie_a, t.par)
        except InterruptedError:
            parou = True
            break
        except Exception as e:  # noqa: BLE001
            log.exception("O que mudou? em lote")
            li["erro"] = str(e)
        linhas.append(li)
    prog.setValue(len(tarefas))
    prog.close()
    try:
        if hasattr(tab, "recarregar_series"):
            tab.recarregar_series()
        if hasattr(tab, "_reload_overlays"):
            tab._reload_overlays()
    except Exception:  # noqa: BLE001
        log.exception("recarregar depois do lote")
    if hasattr(tab, "achados_mudaram"):
        tab.achados_mudaram()
    try:
        from ipe.central.client_repo import upload_if_client
        for st in sorted({li["tarefa"].study_a for li in linhas if li.get("gravados")}):
            upload_if_client(tab.repo, st)
    except Exception:  # noqa: BLE001
        pass
    if linhas:
        dlg = LoteResultadoDialog(tab, linhas, tab)
        dlg.setAttribute(Qt.WA_DeleteOnClose, True)
        dlg.show()
        tab._mudanca_lote_dialogo = dlg
    feitos = sum(1 for li in linhas if li.get("res") is not None)
    tab.status_message.emit(tr("O que mudou? em lote: {} de {} comparações{}.").format(
        feitos, len(tarefas), tr(" (interrompido)") if parou else ""))
    return linhas
