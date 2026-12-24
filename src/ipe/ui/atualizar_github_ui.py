"""Procurar e instalar versão nova pelo GitHub (0.99.70); o trabalho fica em core/atualizar_github.py."""
from __future__ import annotations

import logging
import os
import threading
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QCheckBox, QMessageBox, QProgressDialog

from ipe.core import atualizar_github as GH

log = logging.getLogger(__name__)

CHAVE_LIGADO = "atualizacao.github"
CHAVE_DIA = "atualizacao.github_dia"
CHAVE_PULADA = "atualizacao.github_pulada"


class _Ponte(QObject):
    pronto = Signal(object, object)          # (info, erro)


def procurar(win, silencioso: bool = False, consultar=None) -> None:
    """Consulta o GitHub numa thread (a tela não trava) e responde na janela."""
    s = win.settings
    if silencioso:
        if os.environ.get("IPE_SEM_GITHUB"):          # testes e quem não quer rede nenhuma ao abrir
            return
        if not s.get(CHAVE_LIGADO, True) or getattr(win, "_central", None) is not None:
            return                                   # no modo cliente quem manda nas versões é o servidor
        hoje = time.strftime("%Y-%m-%d")
        if s.get(CHAVE_DIA, "") == hoje:
            return
        s.set(CHAVE_DIA, hoje)
        s.save()
    ponte = _Ponte(win)
    win._ponte_github = ponte                       # não deixar o Python recolher antes da resposta
    ponte.pronto.connect(lambda info, erro: responder(win, info, erro, silencioso))
    consultar = consultar or GH.consultar

    def trabalho():
        try:
            ponte.pronto.emit(consultar(), None)
        except Exception as e:  # noqa: BLE001
            ponte.pronto.emit(None, e)
    threading.Thread(target=trabalho, name="ipe-github", daemon=True).start()


def responder(win, info, erro, silencioso: bool) -> str:
    from ipe import __version__
    titulo = "Versão nova"
    if erro is not None:
        log.info("GitHub: %s", erro)
        if not silencioso:
            QMessageBox.warning(win, titulo, str(erro))
        return "erro"
    if not GH.ha_nova(info, __version__):
        if not silencioso:
            QMessageBox.information(win, titulo, f"Você já está na versão mais nova ({__version__}).")
        return ""
    if silencioso and win.settings.get(CHAVE_PULADA, "") == info["versao"]:
        return "pulada"
    modo = GH.modo_desta_instalacao()
    pacote = GH.pacote_para(info, modo)
    caixa = QMessageBox(win)
    caixa.setWindowTitle(titulo)
    caixa.setText(f"Saiu a versão {info['versao']} do Ipê (você está na {__version__}).")
    notas = (info.get("notas") or "").strip()
    if notas:
        caixa.setDetailedText(notas)
    b_pagina = caixa.addButton("Ver a página", QMessageBox.HelpRole)
    b_agora = None
    if modo == "codigo":
        caixa.setInformativeText("Este programa roda do código-fonte: atualize pelo git (ou pelo pacote de "
                                 "atualização), não pelo GitHub.")
    elif pacote is None:
        caixa.setInformativeText("O release não tem o pacote deste tipo de instalação. Baixe pela página.")
    elif modo == "instalado":
        mb = pacote["tamanho"] / 1024 / 1024
        caixa.setInformativeText(f"Baixar ({mb:.0f} MB) e instalar agora? O programa fecha, instala e abre de novo; "
                                 "pastas, banco, idioma e usuários continuam como estão.")
        b_agora = caixa.addButton("Baixar e instalar", QMessageBox.AcceptRole)
    elif modo == "macos" and GH.mac_troca_sozinho(GH.app_do_mac()):
        mb = pacote["tamanho"] / 1024 / 1024
        caixa.setInformativeText(f"Baixar ({mb:.0f} MB) e instalar agora? O programa fecha, troca o aplicativo e abre "
                                 "de novo; banco, idioma e usuários continuam como estão.")
        b_agora = caixa.addButton("Baixar e instalar", QMessageBox.AcceptRole)
    elif modo == "macos":
        mb = pacote["tamanho"] / 1024 / 1024
        caixa.setInformativeText(f"Baixar o pacote ({mb:.0f} MB)? Aqui o aplicativo não pode ser trocado sozinho "
                                 "(mova o Ipe para a pasta Aplicativos): o .dmg abre quando terminar.")
        b_agora = caixa.addButton("Baixar", QMessageBox.AcceptRole)
    else:
        mb = pacote["tamanho"] / 1024 / 1024
        caixa.setInformativeText(f"Baixar o pacote ({mb:.0f} MB)? A versão portátil se troca à mão: a pasta abre "
                                 "quando terminar.")
        b_agora = caixa.addButton("Baixar", QMessageBox.AcceptRole)
    b_pular = caixa.addButton("Pular esta versão", QMessageBox.RejectRole)
    caixa.addButton("Mais tarde", QMessageBox.RejectRole)   # 0.100.195: "Depois" é "Then" (coluna das regras de impressão)
    from ipe.core.i18n import tr
    nunca = QCheckBox(tr("Não me notificar mais"))                        # 0.100.121
    caixa.setCheckBox(nunca)
    apagar = None
    if b_agora is not None:                    # 0.100.197: apagar as versões anteriores ao instalar a nova
        from ipe.core import apagar_anteriores as AA
        apagar = QCheckBox(tr("Apagar versões anteriores"))
        apagar.setObjectName("ipe_apagar_anteriores")
        apagar.setToolTip(tr("Ao instalar a versão nova, apaga os arquivos das versões de antes: a sobra delas na "
                             "pasta do programa, outras cópias do Ipê nos lugares de sempre e os pacotes baixados. "
                             "Banco, exames, configurações e IAs ficam."))
        apagar.setChecked(bool(win.settings.get(AA.CHAVE, False)))
        _por_antes_dos_botoes(caixa, apagar)
    caixa.exec()
    clicado = caixa.clickedButton()
    if apagar is not None:
        win.settings.set(AA.CHAVE, apagar.isChecked())
        win.settings.save()
    if nunca.isChecked():
        win.settings.set(CHAVE_LIGADO, False)             # o mesmo de Ajuda ▸ Avisar quando sair versão nova
        win.settings.save()
    if clicado is b_pagina:
        QDesktopServices.openUrl(QUrl(info.get("pagina") or GH.PAGINA))
        return "pagina"
    if clicado is b_pular:
        win.settings.set(CHAVE_PULADA, info["versao"])
        win.settings.save()
        return "pulada"
    if b_agora is None or clicado is not b_agora:
        return "depois"
    return baixar_e_instalar(win, pacote, modo, apagar_anteriores=bool(apagar and apagar.isChecked()),
                             versao=info.get("versao", ""))


def _por_antes_dos_botoes(caixa, widget) -> None:
    """Uma linha a mais no QMessageBox, logo acima dos botões (ele só tem lugar para um checkbox)."""
    from PySide6.QtWidgets import QDialogButtonBox, QGridLayout
    grade = caixa.layout()
    caixa_botoes = caixa.findChild(QDialogButtonBox)
    if not isinstance(grade, QGridLayout) or caixa_botoes is None or grade.indexOf(caixa_botoes) < 0:
        grade.addWidget(widget) if grade is not None else None
        return
    r, c, rs, cs = grade.getItemPosition(grade.indexOf(caixa_botoes))
    cb = caixa.checkBox()
    if cb is not None and grade.indexOf(cb) >= 0:
        r1, c2, _rs, cs2 = grade.getItemPosition(grade.indexOf(cb))
        if r1 + 1 < r and grade.itemAtPosition(r1 + 1, c2) is None:     # logo abaixo do outro checkbox
            grade.addWidget(widget, r1 + 1, c2, 1, cs2)
            return
    else:
        c2, cs2 = c, cs
    grade.removeWidget(caixa_botoes)
    grade.addWidget(widget, r, c2, 1, cs2)
    grade.addWidget(caixa_botoes, r + 1, c, rs, cs)


def baixar_e_instalar(win, pacote: dict, modo: str, baixar=None, rodar=None, apagar_anteriores: bool = False,
                      versao: str = "") -> str:
    from ipe.central import atualizacoes as AT
    destino = win.paths.data / "Atualizacoes"
    prog = QProgressDialog("Baixando a versão nova…", "Cancelar", 0, 100, win)
    prog.setMinimumDuration(0)
    prog.setValue(0)

    def andou(feito, total):
        if total:
            prog.setValue(int(100 * feito / total))
        QApplication.processEvents()
        if prog.wasCanceled():
            raise GH.ErroAtualizacao("Download cancelado.")
    try:
        arq = (baixar or GH.baixar)(pacote, destino, andou)
    except GH.ErroAtualizacao as e:
        prog.close()
        if "cancelado" not in str(e):
            QMessageBox.warning(win, "Versão nova", str(e))
        return "erro"
    prog.close()
    GH.limpar_antigos(destino, manter=arq)
    if apagar_anteriores:                      # o resto (cópias antigas, o pacote baixado) na abertura da nova
        from ipe.core import apagar_anteriores as AA
        AA.marcar_pendente(win.settings, versao or AT.versao_do_nome(pacote.get("nome", "")) or "0")
    if modo == "instalado":
        try:
            if rodar is not None:
                rodar(arq)
            else:
                AT.rodar_instalador(arq, limpar=apagar_anteriores)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(win, "Versão nova", f"Não deu para abrir o instalador: {e}\n\n{arq}")
            return "baixada"
        win.settings.save()
        QTimer.singleShot(0, win.quit_app)
        return "instalando"
    if modo == "macos":
        if GH.mac_troca_sozinho(GH.app_do_mac()):
            try:
                (rodar or GH.instalar_no_mac)(arq)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(win, "Versão nova", f"Não deu para trocar o aplicativo: {e}\n\n{arq}")
                AT.abrir_pasta(arq.parent)
                return "baixada"
            win.settings.save()
            QTimer.singleShot(0, win.quit_app)
            return "instalando"
        QMessageBox.information(win, "Versão nova", f"Baixado em:\n{arq}\n\nFeche o Ipê, abra o .dmg e arraste o "
                                "Ipe para a pasta Aplicativos (substituir).")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(arq)))
        return "baixada"
    QMessageBox.information(win, "Versão nova", f"Baixado em:\n{arq}\n\nFeche o programa e troque a pasta pela do "
                            "pacote novo (o banco e as configurações ficam fora dela).")
    AT.abrir_pasta(arq.parent)
    return "baixada"
