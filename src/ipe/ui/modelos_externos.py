"""Modelos de IA externos na tela (0.100.179): a lista e as travas (Configurações), abrir um resultado de fora e
rodar um modelo na série do quadro ativo (menu IA do visualizador).

A lógica fica em `ipe.ai.externos` (sem Qt; o Ipê Web usa a mesma). Aqui: os diálogos, a confirmação de segurança e
o trabalho em segundo plano (aparece em "Tarefas de IA", com cancelar).
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QProgressDialog, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from ipe.ai import externos as X

from ipe.core.i18n import tr  # noqa: E402

log = logging.getLogger(__name__)

TITULO = "Modelos externos"
AVISO_LOCAL = ("Um modelo externo é um programa de outra pessoa que roda neste computador, com as mesmas permissões "
               "do Ipê. Só aceite modelos de quem você confia.")
AVISO_REMOTO = ("Um modelo remoto envia as imagens da série para outro servidor. O Ipê manda só os pixels e a geometria "
                "(NIfTI ou PNG, sem nome, ID, datas ou UIDs), mas texto gravado na própria imagem (ultrassom, imagens "
                "escaneadas) vai junto. Confira se o envio é permitido pela sua instituição e pela LGPD antes de ligar.")


def _pode_configurar() -> bool:
    from ipe.auth import session as S
    return S.can("configure")


# ================================================================== confirmar
def texto_de_confirmacao(m: X.Manifesto) -> str:
    from ipe.core.i18n import tr          # 0.100.193: cada pedaço traduzido (o texto montado não está no dicionário)
    linhas = [f"<b>{m.nome}</b> {m.versao}".strip()]
    if m.autor:
        linhas.append(tr("Autor: {}").format(m.autor))
    if m.descricao:
        linhas.append(m.descricao)
    if m.tipo == "local":
        linhas.append("<br>" + tr("Comando: {}").format(f"<code>{' '.join(m.comando)}</code>"))
        linhas.append(tr("Pasta: {}").format(f"<code>{m.pasta}</code>"))
        linhas.append("<br>" + tr(AVISO_LOCAL))
    elif m.tipo == "docker":
        linhas.append("<br>" + tr("Contêiner: {}").format(f"<code>{m.docker.get('imagem', '')}</code>") + " "
                      + tr("(com acesso à rede)" if m.docker.get("rede") else "(sem rede)")
                      + (" " + tr("com GPU") if m.docker.get("gpu") else ""))
        linhas.append("<br>" + tr(AVISO_LOCAL))
    else:
        linhas.append("<br>" + tr("As imagens vão para: {}").format(f"<b>{m.destino()}</b>") +
                      f"<br><code>{m.url}</code>")
        linhas.append(tr("Formato enviado: {} (sem dados do paciente)").format(m.formato.upper()))
        linhas.append("<br>" + tr(AVISO_REMOTO))
    if m.pesquisa:
        linhas.append("<br><i>" + tr("Modelo de pesquisa: o resultado não substitui a leitura do médico.") + "</i>")
    return "<br>".join(linhas)


def confirmar_confianca(parent, settings, m: X.Manifesto) -> bool:
    """Mostra o comando/endereço e pede para aceitar. Grava a impressão do manifesto (mudou, pergunta de novo)."""
    if not _pode_configurar():
        QMessageBox.information(parent, TITULO, "Só quem pode configurar o programa (administrador) aceita um modelo "
                                                "externo.")
        return False
    caixa = QMessageBox(QMessageBox.Warning, TITULO, texto_de_confirmacao(m), QMessageBox.NoButton, parent)
    caixa.setTextFormat(Qt.RichText)
    sim = caixa.addButton("Aceitar este modelo", QMessageBox.AcceptRole)
    caixa.addButton("Cancelar", QMessageBox.RejectRole)
    caixa.exec()
    if caixa.clickedButton() is not sim:
        return False
    X.confiar(settings, m)
    from ipe.auth import session as S
    S.audit(getattr(parent, "repo", None), "modelo externo aceito", f"{m.nome} ({m.tipo}: {m.destino()})")
    return True


# ================================================================== cadastrar um remoto
class RemotoDialog(QDialog):
    def __init__(self, parent=None, atual: X.Manifesto | None = None, tok: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Modelo remoto")
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        av = QLabel(AVISO_REMOTO)
        av.setWordWrap(True)
        av.setStyleSheet("color:#e0a040")
        lay.addWidget(av)
        f = QFormLayout()
        self.id = QLineEdit(atual.id if atual else "")
        self.nome = QLineEdit(atual.nome if atual else "")
        self.url = QLineEdit(atual.url if atual else "https://")
        self.token = QLineEdit(tok)
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText("opcional (vai no cabeçalho Authorization: Bearer)")
        self.formato = QComboBox()
        self.formato.addItem("NIfTI", "nifti")
        self.formato.addItem("PNG", "png")
        if atual is not None:
            self.formato.setCurrentIndex(max(0, self.formato.findData(atual.formato)))
        self.mods = QLineEdit(", ".join(atual.modalidades) if atual else "")
        self.mods.setPlaceholderText("ex.: CT, MR (vazio = todas)")
        self.rotulos = QLineEdit("; ".join(f"{k}={v}" for k, v in (atual.rotulos if atual else {}).items()))
        self.rotulos.setPlaceholderText("ex.: 1=fígado; 2=baço")
        self.tempo = QLineEdit(f"{atual.tempo_max_min:g}" if atual else "30")
        for rot, w in (("Identificador:", self.id), ("Nome:", self.nome), ("Endereço (HTTPS):", self.url),
                       ("Token:", self.token), ("Enviar como:", self.formato), ("Modalidades:", self.mods),
                       ("Rótulos:", self.rotulos), ("Tempo máximo (min):", self.tempo)):
            f.addRow(rot, w)
        lay.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.manifesto: X.Manifesto | None = None

    def dados(self) -> dict:
        rot = {}
        for parte in self.rotulos.text().split(";"):
            if "=" in parte:
                k, v = parte.split("=", 1)
                rot[k.strip()] = v.strip()
        try:
            tempo = float(self.tempo.text().replace(",", ".") or 30)
        except ValueError:
            tempo = 30.0
        return {"id": self.id.text().strip() or self.nome.text().strip(), "nome": self.nome.text().strip(),
                "tipo": "remoto", "url": self.url.text().strip(), "formato": self.formato.currentData(),
                "modalidades": [x.strip().upper() for x in self.mods.text().replace(";", ",").split(",") if x.strip()],
                "rotulos": rot, "tempo_max_min": tempo}

    def _ok(self) -> None:
        try:
            self.manifesto = X.de_dict(self.dados())
        except X.Erro as e:
            QMessageBox.warning(self, tr("Modelo remoto"), tr(str(e)))
            return
        self.accept()


# ================================================================== a lista (Configurações ▸ CAD/IA)
class ModelosExternosDialog(QDialog):
    COLUNAS = ("Modelo", "Tipo", "Para onde vai", "Modalidades", "Automático", "Situação")

    def __init__(self, settings, repo=None, parent=None):
        super().__init__(parent)
        self.settings, self.repo = settings, repo
        self.setWindowTitle(TITULO)
        self.resize(900, 520)
        lay = QVBoxLayout(self)
        intro = QLabel("Modelos de IA de outros desenvolvedores ou treinados por você: o Ipê entrega a série (NIfTI, "
                       "PNG ou DICOM), roda o modelo e mostra o resultado (máscaras e achados) como as IAs do próprio "
                       "Ipê. O formato está no guia (Ajuda ▸ Guia) e no modelo de exemplo. Para usar um modelo: abra "
                       "um exame e use o botão IA (ou Aplicações) do visualizador, ou o botão direito na lista de "
                       "exames ▸ IA. Em Automático…, o modelo roda sozinho em todo exame que chega.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.c_ligado = QCheckBox("Permitir modelos externos neste computador (rodam código de terceiros)")
        self.c_ligado.setChecked(X.ligado(settings))
        self.c_remotos = QCheckBox("Permitir modelos remotos (as imagens, sem identificação, vão para outro servidor)")
        self.c_remotos.setChecked(X.remotos_ligados(settings))
        self.c_remotos.setToolTip(AVISO_REMOTO)
        lay.addWidget(self.c_ligado)
        lay.addWidget(self.c_remotos)
        self.tabela = QTableWidget(0, len(self.COLUNAS))
        self.tabela.setHorizontalHeaderLabels(self.COLUNAS)
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabela.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabela.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabela.verticalHeader().setVisible(False)
        self.tabela.horizontalHeader().setStretchLastSection(True)
        for c, w in enumerate((220, 80, 200, 100, 150)):
            self.tabela.setColumnWidth(c, w)
        self.tabela.itemSelectionChanged.connect(self._botoes)
        lay.addWidget(self.tabela, 1)
        self.erros = QLabel()
        self.erros.setWordWrap(True)
        self.erros.setStyleSheet("color:#e06060")
        lay.addWidget(self.erros)
        bot = QHBoxLayout()
        self.b_importar = QPushButton("Importar IA…")          # 0.100.190
        self.b_importar.setToolTip("Uma IA treinada por você: modelo nnU-Net v2 (pasta do treino ou ZIP exportado) ou "
                                   f"uma pasta/ZIP com {X.ARQ_MANIFESTO}")
        self.b_pasta = QPushButton("Adicionar pasta…")
        self.b_pasta.setToolTip(f"Uma pasta com {X.ARQ_MANIFESTO} (modelo local ou Docker)")
        self.b_remoto = QPushButton("Adicionar remoto…")
        self.b_aceitar = QPushButton("Aceitar…")
        self.b_editar = QPushButton("Editar…")
        self.b_auto = QPushButton("Automático…")              # 0.100.192
        self.b_auto.setToolTip("Rodar o modelo sozinho em todo exame que chega (na série que serve)")
        self.b_remover = QPushButton("Remover")
        self.b_exemplo = QPushButton("Criar o modelo de exemplo…")
        for b in (self.b_importar, self.b_pasta, self.b_remoto, self.b_aceitar, self.b_editar, self.b_auto,
                  self.b_remover):
            bot.addWidget(b)
        bot.addStretch(1)
        bot.addWidget(self.b_exemplo)
        lay.addLayout(bot)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        lay.addWidget(bb)
        self.b_importar.clicked.connect(lambda: importar_ia(self, self.settings, self.repo) and self.atualizar())
        self.b_pasta.clicked.connect(self.adicionar_pasta)
        self.b_remoto.clicked.connect(lambda: self.editar_remoto(None))
        self.b_aceitar.clicked.connect(self.aceitar_escolhido)
        self.b_editar.clicked.connect(lambda: self.editar_remoto(self.escolhido()))
        self.b_auto.clicked.connect(self.automatico_escolhido)
        self.tabela.doubleClicked.connect(lambda _i: self.automatico_escolhido())
        self.b_remover.clicked.connect(self.remover_escolhido)
        self.b_exemplo.clicked.connect(self.criar_exemplo)
        self.c_ligado.toggled.connect(self._ligar)
        self.c_remotos.toggled.connect(self._ligar_remotos)
        pode = _pode_configurar()
        for w in (self.c_ligado, self.c_remotos, self.b_importar, self.b_pasta, self.b_remoto, self.b_aceitar,
                  self.b_editar, self.b_auto, self.b_remover):
            w.setEnabled(pode)
        if not pode:
            self.erros.setText("Só quem pode configurar o programa (administrador) muda esta lista.")
        self.atualizar()

    def _ligar(self, on: bool) -> None:
        if on and not X.ligado(self.settings):
            if QMessageBox.warning(self, tr(TITULO), tr(AVISO_LOCAL) + "\n\n" + tr("Ligar os modelos externos?"),
                                   QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
                self.c_ligado.blockSignals(True)
                self.c_ligado.setChecked(False)
                self.c_ligado.blockSignals(False)
                return
        X._settings_set(self.settings, X.CHAVE_LIGADO, bool(on))
        from ipe.auth import session as S
        S.audit(self.repo, "modelos externos", "ligados" if on else "desligados")
        self.atualizar()

    def _ligar_remotos(self, on: bool) -> None:
        if on and not X.remotos_ligados(self.settings):
            if QMessageBox.warning(self, tr(TITULO), tr(AVISO_REMOTO) + "\n\n" + tr("Ligar os modelos remotos?"),
                                   QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
                self.c_remotos.blockSignals(True)
                self.c_remotos.setChecked(False)
                self.c_remotos.blockSignals(False)
                return
        X._settings_set(self.settings, X.CHAVE_REMOTOS, bool(on))
        from ipe.auth import session as S
        S.audit(self.repo, "modelos remotos", "ligados" if on else "desligados")
        self.atualizar()

    def atualizar(self) -> None:
        self.lista, erros = X.modelos(self.settings, com_erros=True)
        self.tabela.setRowCount(len(self.lista))
        for r, m in enumerate(self.lista):
            if not X.confiavel(self.settings, m):
                sit = "Aceite para usar"
            elif not X.ligado(self.settings) or (m.tipo == "remoto" and not X.remotos_ligados(self.settings)):
                sit = "Aceito (desligado acima)"
            else:
                sit = "Pronto"
            for c, v in enumerate((f"{m.nome} {m.versao}".strip(), {"local": "Programa", "docker": "Docker",
                                                                     "remoto": "Remoto"}[m.tipo],
                                   m.destino(), ", ".join(m.modalidades) or "todas", _texto_auto(self.settings, m),
                                   sit)):
                it = QTableWidgetItem(v)
                it.setToolTip(m.descricao or m.nome)
                self.tabela.setItem(r, c, it)
        self.erros.setText("\n".join(f"{o}: {tr(e)}" for o, e in erros) if erros else
                           ("" if _pode_configurar() else self.erros.text()))
        self._botoes()

    def escolhido(self) -> X.Manifesto | None:
        r = self.tabela.currentRow()
        return self.lista[r] if 0 <= r < len(self.lista) and self.tabela.selectedItems() else None

    def _botoes(self) -> None:
        m = self.escolhido()
        pode = _pode_configurar()
        self.b_aceitar.setEnabled(pode and m is not None and not X.confiavel(self.settings, m))
        self.b_editar.setEnabled(pode and m is not None and m.tipo == "remoto")
        self.b_auto.setEnabled(pode and m is not None and X.pode_automatizar(m)[0])
        if m is not None and not X.pode_automatizar(m)[0]:
            self.b_auto.setToolTip(X.pode_automatizar(m)[1])
        else:
            self.b_auto.setToolTip("Rodar o modelo sozinho em todo exame que chega (na série que serve)")
        self.b_remover.setEnabled(pode and m is not None)

    def adicionar_pasta(self) -> None:
        d = QFileDialog.getExistingDirectory(self, f"Pasta com {X.ARQ_MANIFESTO}")
        if not d:
            return
        try:
            m = X.ler_manifesto(d)
        except X.Erro as e:
            QMessageBox.warning(self, tr(TITULO), tr(str(e)))
            return
        X.adicionar(self.settings, m)
        self.atualizar()
        if confirmar_confianca(self, self.settings, m):
            self.atualizar()

    def editar_remoto(self, atual: X.Manifesto | None) -> None:
        dlg = RemotoDialog(self, atual, X.token(self.settings, atual.id) if atual else "")
        if dlg.exec() != QDialog.Accepted or dlg.manifesto is None:
            return
        m = dlg.manifesto
        if atual is not None and atual.id != m.id:
            X.remover(self.settings, atual.id)
        X.adicionar(self.settings, m)
        X.guardar_token(self.settings, m.id, dlg.token.text().strip())
        self.atualizar()
        if not X.confiavel(self.settings, m):
            confirmar_confianca(self, self.settings, m)
            self.atualizar()

    def automatico_escolhido(self) -> None:
        m = self.escolhido()
        if m is None or not _pode_configurar() or not X.pode_automatizar(m)[0]:
            return
        if AutomaticoDialog(self.settings, m, self.repo, self).exec() == QDialog.Accepted:
            self.atualizar()

    def aceitar_escolhido(self) -> None:
        m = self.escolhido()
        if m is not None and confirmar_confianca(self, self.settings, m):
            self.atualizar()

    def remover_escolhido(self) -> None:
        m = self.escolhido()
        if m is None:
            return
        if QMessageBox.question(self, TITULO, f"Tirar “{m.nome}” da lista? (os arquivos do modelo não são apagados)") \
                != QMessageBox.Yes:
            return
        X.remover(self.settings, m.id)
        self.atualizar()

    def criar_exemplo(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Onde criar a pasta do modelo de exemplo")
        if not d:
            return
        p = X.criar_exemplo(Path(d) / "modelo_exemplo_ipe")
        QMessageBox.information(self, TITULO, f"Criado em\n{p}\n\n{X.ARQ_MANIFESTO} descreve o modelo; modelo.py é o "
                                              "código (precisa de Python com NumPy e nibabel). Para usar: Adicionar "
                                              "pasta…")


def _texto_auto(settings, m: X.Manifesto) -> str:
    if not X.pode_automatizar(m)[0]:
        return "—"
    a = X.auto_config(settings, m.id)
    from ipe.core.i18n import tr
    if not a["ligado"]:
        return tr("Não")
    return tr("Sim · {}").format(a["serie"]) if a["serie"] else tr("Sim")


class AutomaticoDialog(QDialog):
    """0.100.192: o modelo roda sozinho em todo exame que chega (uma vez por exame), na série que serve."""

    def __init__(self, settings, m: X.Manifesto, repo=None, parent=None):
        super().__init__(parent)
        self.settings, self.m, self.repo = settings, m, repo
        from ipe.core.i18n import tr
        self.setWindowTitle(tr("{} — automático").format(m.nome))
        self.setMinimumWidth(520)
        a = X.auto_config(settings, m.id)
        lay = QVBoxLayout(self)
        self.c_auto = QCheckBox("Rodar sozinho em todo exame que chega")
        self.c_auto.setChecked(a["ligado"])
        lay.addWidget(self.c_auto)
        form = QFormLayout()
        self.e_serie = QLineEdit(a["serie"])
        self.e_serie.setPlaceholderText("ex.: STIR, T2 (vazio = qualquer série)")
        form.addRow("Série com (na descrição):", self.e_serie)
        lay.addLayout(form)
        mods = ", ".join(m.modalidades) or tr("qualquer modalidade")
        nota = QLabel(tr("Roda numa série de {} com pelo menos {} imagem(ns); com vários termos "
                         "(separados por vírgula), vale qualquer um. Entre as que servem, a de mais imagens. Um exame "
                         "que já tem o resultado do modelo não é refeito. O andamento aparece em Tarefas de IA. "
                         "Também vale para a série escolhida no botão direito ▸ IA da lista de exames.").format(
                             mods, m.min_imagens))
        nota.setWordWrap(True)
        lay.addWidget(nota)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self) -> None:
        if self.c_auto.isChecked() and not X.confiavel(self.settings, self.m):
            if not confirmar_confianca(self, self.settings, self.m):
                return
        X.definir_auto(self.settings, self.m.id, self.c_auto.isChecked(), self.e_serie.text())
        from ipe.auth import session as S
        S.audit(self.repo, "modelo externo automático",
                f"{self.m.nome}: {'ligado' if self.c_auto.isChecked() else 'desligado'}"
                + (f" (série: {self.e_serie.text().strip()})" if self.e_serie.text().strip() else ""))
        if self.c_auto.isChecked() and not X.ligado(self.settings):
            QMessageBox.information(self, self.windowTitle(), "Marcado. Para rodar, ligue também “Permitir modelos "
                                                              "externos neste computador”.")
        self.accept()


def abrir_lista(parent, settings, repo=None) -> None:
    ModelosExternosDialog(settings, repo, parent).exec()


# ================================================================== 0.100.190: importar uma IA própria
def importar_ia(parent, settings, repo=None) -> bool:
    """Configurações ▸ CAD/IA ▸ Importar uma IA: pasta ou ZIP com o manifesto do Ipê, ou um modelo nnU-Net v2
    treinado. Copia para a pasta dos modelos externos, cadastra e pede para aceitar. True se cadastrou."""
    from PySide6.QtWidgets import QApplication, QInputDialog

    from ipe.ai import importar_ia as IM
    if not _pode_configurar():
        QMessageBox.information(parent, TITULO, "Só quem pode configurar o programa (administrador) importa uma IA.")
        return False
    caixa = QMessageBox(QMessageBox.Question, "Importar IA",
                        tr("O que você quer importar?\n\n• Um modelo nnU-Net v2 treinado: a pasta do treino (com "
                           "dataset.json, plans.json e fold_0…), a pasta DatasetXXX acima dela ou o ZIP do "
                           "nnUNetv2_export_model_to_zip.\n• Uma IA no formato do Ipê: pasta ou ZIP com {}.")
                        .format(X.ARQ_MANIFESTO), QMessageBox.NoButton, parent)
    b_pasta = caixa.addButton("Pasta…", QMessageBox.AcceptRole)
    b_zip = caixa.addButton("Arquivo ZIP ou .tar.gz…", QMessageBox.AcceptRole)
    caixa.addButton("Cancelar", QMessageBox.RejectRole)
    caixa.exec()
    if caixa.clickedButton() is b_pasta:
        caminho = QFileDialog.getExistingDirectory(parent, "Pasta da IA")
    elif caixa.clickedButton() is b_zip:
        caminho, _f = QFileDialog.getOpenFileName(parent, "ZIP da IA", "", "ZIP ou tar.gz (*.zip *.tar.gz *.tgz *.tar)")
    else:
        return False
    if not caminho:
        return False
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        an = IM.analisar(caminho)
    except X.Erro as e:
        QApplication.restoreOverrideCursor()
        QMessageBox.warning(parent, tr("Importar IA"), tr(str(e)))
        return False
    QApplication.restoreOverrideCursor()
    try:
        destino = X.pasta_padrao()
        if an.tipo == "ipe":
            m = IM.copiar_modelo_ipe(an.raiz, destino)
        else:
            t = an.treinos[0]
            if len(an.treinos) > 1:
                nomes = [f"{x.nome} — {x.trainer}, fold(s) {', '.join(x.folds)}" for x in an.treinos]
                escolha, ok = QInputDialog.getItem(parent, "Importar IA", "Qual configuração treinada importar?",
                                                   nomes, 0, False)
                if not ok:
                    return False
                t = an.treinos[nomes.index(escolha)]
            if len(t.canais) > 1:
                raise IM.ErroImportar(f"o modelo pede {len(t.canais)} canais ({', '.join(t.canais.values())}); o "
                                      "Ipê entrega uma série só — por enquanto só modelos de um canal")
            nome, ok = QInputDialog.getText(parent, "Importar IA", "Nome da IA (aparece no menu IA):", text=t.dataset)
            if not ok:
                return False
            prog = QProgressDialog("Copiando o modelo…", None, 0, 100, parent)
            prog.setWindowTitle("Importar IA")
            prog.setWindowModality(Qt.WindowModal)
            prog.setMinimumDuration(0)

            def andamento(p, texto):
                prog.setValue(int(p))
                prog.setLabelText(texto)
                QApplication.processEvents()

            try:
                m = IM.preparar_nnunet(t, destino, nome=nome.strip() or t.dataset, progresso=andamento)
            finally:
                prog.close()
    except X.Erro as e:
        QMessageBox.warning(parent, "Importar IA", str(e))
        return False
    finally:
        an.limpar()
    X.adicionar(settings, m)
    from ipe.auth import session as S
    S.audit(repo, "IA importada", f"{m.nome} ({m.pasta})")
    rot = ", ".join(f"{k} = {v}" for k, v in sorted(m.rotulos.items())[:12]) or "—"
    from ipe.core.i18n import tr
    QMessageBox.information(parent, tr("Importar IA"), (
        tr("“{}” foi importada para\n{}\n\nRótulos: {}\nModalidades: {}\n\nAgora é preciso aceitá-la (você vai ver o "
           "comando que ela roda).").format(m.nome, m.pasta, rot, ", ".join(m.modalidades) or tr("todas"))
        + ("" if an.tipo == "ipe" else "\n\n" + tr("Ela roda no ambiente da segmentação (o do TotalSegmentator), que "
                                                    "já tem o nnU-Net."))))
    confirmar_confianca(parent, settings, m)
    if not X.ligado(settings):
        if QMessageBox.question(parent, tr("Importar IA"), tr(AVISO_LOCAL) + "\n\n" + tr(
                "Os modelos externos estão desligados neste computador. Ligar agora?")) == QMessageBox.Yes:
            X._settings_set(settings, X.CHAVE_LIGADO, True)
            S.audit(repo, "modelos externos", "ligados")
    return True


# ================================================================== rodar em segundo plano
class _Ponte(QObject):
    progresso = Signal(int, int, str)
    fim = Signal(object, object)


_rodando: list = []


class Rodar:
    """Roda um modelo (ou abre um resultado) fora da linha da tela; mostra o andamento e registra em Tarefas de IA."""

    def __init__(self, tab, titulo: str, study_uid: str, trabalho):
        self.tab, self.titulo, self.study_uid, self.trabalho = tab, titulo, study_uid, trabalho
        self.cancelado = False
        self.ponte = _Ponte()
        self.ponte.progresso.connect(self._andou)
        self.ponte.fim.connect(self._terminou)
        self.dlg = None
        self.tarefa = None

    def iniciar(self) -> None:
        from ipe.ai import tarefas as TA
        try:
            info = self.tab.repo.study_info(self.study_uid) or {}
        except Exception:  # noqa: BLE001
            info = {}
        self.tarefa = TA.REGISTRO.nova(self.titulo, self.study_uid,
                                       f"{info.get('patient_name', '')} {info.get('description', '')}".strip(),
                                       "manual", TA.RODANDO, cancelar=self.cancelar).id
        self.dlg = QProgressDialog("Preparando…", "Cancelar", 0, 100, self.tab)
        self.dlg.setWindowTitle(self.titulo)
        self.dlg.setWindowModality(Qt.NonModal)
        self.dlg.setMinimumDuration(0)
        self.dlg.setMinimumWidth(460)
        self.dlg.canceled.connect(self.cancelar)
        self.dlg.show()
        _rodando.append(self)

        def trabalho():
            try:
                out = self.trabalho(lambda f, t, txt="": self.ponte.progresso.emit(int(f), int(t or 1), str(txt)),
                                    lambda: self.cancelado)
                self.ponte.fim.emit(out, None)
            except Exception as e:  # noqa: BLE001
                if not isinstance(e, X.Erro):
                    log.exception("modelo externo")
                self.ponte.fim.emit(None, e)
        threading.Thread(target=trabalho, name="modelo-externo", daemon=True).start()

    def cancelar(self) -> None:
        self.cancelado = True

    def _andou(self, f: int, t: int, txt: str) -> None:
        from ipe.ai import tarefas as TA
        if self.dlg is not None:
            self.dlg.setMaximum(max(t, 1))
            self.dlg.setValue(min(f, t))
            if txt:
                self.dlg.setLabelText(txt)
        TA.REGISTRO.mudar(self.tarefa, etapa=txt)

    def _terminou(self, out, err) -> None:
        from ipe.ai import tarefas as TA
        if self in _rodando:
            _rodando.remove(self)
        if self.dlg is not None:
            self.dlg.blockSignals(True)
            self.dlg.close()
            self.dlg = None
        if isinstance(err, X.Cancelado) or (err is not None and self.cancelado):
            TA.REGISTRO.mudar(self.tarefa, TA.CANCELADO, etapa="", mensagem="cancelado; nada gravado")
            return
        if err is not None:
            TA.REGISTRO.mudar(self.tarefa, TA.ERRO, etapa="", mensagem=str(err).splitlines()[0][:200])
            QMessageBox.warning(self.tab, self.titulo, str(err))
            return
        TA.REGISTRO.mudar(self.tarefa, TA.PRONTO, etapa="", mensagem=X.texto_do_resultado(out).splitlines()[0])
        atualizar_aba(self.tab, self.study_uid)
        QMessageBox.information(self.tab, self.titulo, X.texto_do_resultado(out))


def atualizar_aba(tab, study_uid: str) -> None:
    vistos = getattr(tab, "_overlay_studies", None)
    if isinstance(vistos, set):
        vistos.discard(study_uid)
    for nome in ("recarregar_series", "carregar_overlays", "achados_mudaram"):
        fn = getattr(tab, nome, None)
        if fn is not None:
            try:
                fn()
            except Exception:  # noqa: BLE001
                log.debug("atualizar a aba depois do modelo externo: %s", nome, exc_info=True)


def _serie_do_quadro(tab):
    vp = getattr(tab, "active", None) or next((v for v in getattr(tab, "viewports", []) if v.frames), None)
    if vp is None:
        return None, None, ""
    f = vp.current_frame() if hasattr(vp, "current_frame") else None
    serie = (f.series_uid if f is not None and getattr(f, "series_uid", "") else "") or getattr(vp, "series_uid", "")
    if f is not None and getattr(f, "is_virtual", False):
        serie = getattr(vp, "series_uid", "") or serie
    return vp, serie, (getattr(vp, "study_uid", "") or getattr(tab, "study_uid", ""))


def _storage(tab):
    st = getattr(tab, "storage_root", None)
    if st is None:
        QMessageBox.information(tab, TITULO, "Neste modo (Ipê cliente) o resultado não pode ser gravado aqui: rode o "
                                             "modelo no servidor central (Ipê Web ▸ IA ▸ Modelos externos).")
    return st


def abrir_resultado(tab, pasta: bool = False) -> None:
    """Etapa 1: o resultado de um modelo rodado por fora, sobre a série do quadro ativo."""
    from ipe.auth import session as S
    if not S.require("ai", tab):
        return
    _vp, serie, study = _serie_do_quadro(tab)
    if not serie:
        QMessageBox.information(tab, TITULO, "Abra a série no quadro ativo primeiro.")
        return
    storage = _storage(tab)
    if storage is None:
        return
    if pasta:
        d = QFileDialog.getExistingDirectory(tab, "Pasta com o resultado (mascara.nii.gz, mascaras/, achados.json)")
        caminhos = [d] if d else []
    else:
        caminhos, _ = QFileDialog.getOpenFileNames(
            tab, "Resultado do modelo (máscara e/ou achados)", "",
            "Resultado (*.nii *.nii.gz *.png *.json);;NIfTI (*.nii *.nii.gz);;PNG (*.png);;JSON (*.json)")
    if not caminhos:
        return
    nome = Path(caminhos[0]).parent.name if not pasta else Path(caminhos[0]).name
    nome = nome if nome and nome.lower() not in ("saida", "output", "") else "Modelo externo"
    repo = tab.repo
    S.audit(repo, "modelo externo: abrir resultado", ", ".join(Path(c).name for c in caminhos)[:200], study_uid=study)
    Rodar(tab, "Abrir resultado de modelo externo", study,
          lambda progresso, cancelar: X.importar(repo, repo.db, storage, study, serie, caminhos, nome,
                                                 progresso)).iniciar()


def rodar_modelo(tab, m: X.Manifesto) -> None:
    """Etapas 2 e 3: roda o modelo na série do quadro ativo."""
    from ipe.auth import session as S
    if not S.require("ai", tab):
        return
    settings = tab.settings
    ok, motivo = X.pode_rodar(settings, m)
    if not ok:
        if not X.confiavel(settings, m) and X.ligado(settings) and _pode_configurar():
            if not confirmar_confianca(tab, settings, m):
                return
            ok, motivo = X.pode_rodar(settings, m)
        if not ok:
            QMessageBox.information(tab, m.nome, tr(motivo))
            return
    _vp, serie, study = _serie_do_quadro(tab)
    if not serie:
        QMessageBox.information(tab, m.nome, "Abra a série no quadro ativo primeiro.")
        return
    info = tab.repo.series_info(serie) or {}
    ok, motivo = X.serve(m, str(info.get("modality") or ""), len(tab.repo.instances_for_series(serie)))
    if not ok:
        QMessageBox.information(tab, m.nome, f"{m.nome}: {tr(motivo)}.")
        return
    if m.tipo == "remoto":
        caixa = QMessageBox(QMessageBox.Warning, m.nome,
                            tr("A série “{}” vai para <b>{}</b> ({}, sem nome, ID, datas ou UIDs).<br><br>{}")
                            .format(info.get('description') or '', m.destino(), m.formato.upper(), tr(AVISO_REMOTO)),
                            QMessageBox.NoButton, tab)
        caixa.setTextFormat(Qt.RichText)
        sim = caixa.addButton("Enviar", QMessageBox.AcceptRole)
        caixa.addButton("Cancelar", QMessageBox.RejectRole)
        caixa.exec()
        if caixa.clickedButton() is not sim:
            return
    storage = _storage(tab)
    if storage is None:
        return
    repo = tab.repo
    usuario = S.get().username
    Rodar(tab, m.nome, study,
          lambda progresso, cancelar: X.rodar(repo, repo.db, storage, settings, study, serie, m, progresso, cancelar,
                                              usuario)).iniciar()


def encher_menu(tab, menu) -> None:
    """A parte "Modelos externos" do botão IA do visualizador."""
    from PySide6.QtGui import QAction
    settings = tab.settings
    if hasattr(menu, "addSection"):
        menu.addSection("Modelos externos")
    _vp, serie, _study = _serie_do_quadro(tab)
    mod = ""
    n = 0
    if serie:
        try:
            mod = str((tab.repo.series_info(serie) or {}).get("modality") or "")
            n = len(tab.repo.instances_for_series(serie))
        except Exception:  # noqa: BLE001
            pass
    if X.ligado(settings):
        for m in X.modelos(settings):
            if m.tipo == "remoto" and not X.remotos_ligados(settings):
                continue
            ok, motivo = X.serve(m, mod, n)
            rot = m.nome + (" — remoto" if m.tipo == "remoto" else "")
            if not X.confiavel(settings, m):
                rot += " (aceitar…)"
            rot = tr(rot)
            a = QAction(rot if ok else f"{rot} — {tr(motivo)}", menu)
            a.setEnabled(ok)
            a.setToolTip(m.descricao or m.nome)
            a.triggered.connect(lambda _=False, mm=m: rodar_modelo(tab, mm))
            menu.addAction(a)
    a = QAction("Abrir resultado de modelo externo (arquivos)…", menu)
    a.setToolTip("Máscara NIfTI ou PNG e/ou achados em JSON, sobre a série do quadro ativo")
    a.triggered.connect(lambda: abrir_resultado(tab, False))
    menu.addAction(a)
    a = QAction("Abrir resultado de modelo externo (pasta)…", menu)
    a.triggered.connect(lambda: abrir_resultado(tab, True))
    menu.addAction(a)
    a = QAction("Modelos externos…", menu)
    a.triggered.connect(lambda: abrir_lista(tab, settings, tab.repo))
    menu.addAction(a)
