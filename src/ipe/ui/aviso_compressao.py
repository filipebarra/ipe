"""0.100.181: o aviso "o banco está com compressão" na primeira abertura.

Pedido dele (09/12/2026): *"ativar compressão automática ao chegar o exame como padrão. Quando o usuário abrir o
programa pela 1ª vez, avisar que o banco está com compressão e mostrar onde ele pode alterar ou desativar. Assim como
a IA, deixar em vermelho um botão (Entendi, não mostrar mais)."*

Aparece enquanto a compressão estiver ligada e ele não tiver apertado "Entendi, não mostrar mais" (também para quem
já usava o Ipê: a compressão passou a vir ligada nesta versão). No Ipê cliente não aparece: quem comprime é o
servidor central.
"""
from __future__ import annotations

import os

from PySide6.QtWidgets import QMessageBox

from ipe.core import compress as K
from ipe.core.i18n import tr

CHAVE_VISTO = "compress.aviso_visto"
#: o estilo do botão "Entendi, não mostrar mais" (o mesmo do aviso das IAs)
ESTILO_VERMELHO = ("QPushButton{background:#c62828;color:white;font-weight:600;border:1px solid #8e0000;"
                   "border-radius:4px;padding:4px 12px}QPushButton:hover{background:#d84343}")


def precisa_avisar(settings, repo=None) -> bool:
    if os.environ.get("IPE_SEM_GITHUB"):            # testes e quem não quer nada ao abrir
        return False
    if repo is not None and getattr(repo, "remote", False):
        return False
    if settings.get(CHAVE_VISTO, False):
        return False
    return K.Politica.from_settings(settings).ligada


def texto(settings) -> str:
    pol = K.Politica.from_settings(settings)
    from ipe.core import acervo as A
    quando = (tr("alguns minutos depois de chegar") if pol.ao_chegar
              else tr("{} dias depois de chegar").format(pol.dias))
    return tr("Os exames deste computador são comprimidos automaticamente, {}, em {}. É compressão sem perda: "
              "cada imagem é conferida pixel a pixel antes de trocar o arquivo, e o banco ocupa bem menos disco. "
              "Exames protegidos não são mexidos.\n\nPara mudar o formato, o prazo e as modalidades, ou para "
              "desligar: Configurações ▸ Banco de dados ▸ Compressão do acervo.").format(quando, A.sintaxe(pol.sintaxe).nome)


def avisar(win) -> str:
    """Devolve "" (nada a avisar), "depois", "configurar" ou "entendi"."""
    s = win.settings
    if not precisa_avisar(s, getattr(win, "repo", None)):
        return ""
    caixa = QMessageBox(win)
    caixa.setIcon(QMessageBox.Information)
    caixa.setWindowTitle(tr("Compressão do banco de dados"))
    caixa.setText(tr("O banco de dados está com compressão automática."))
    caixa.setInformativeText(texto(s))
    b_conf = caixa.addButton(tr("Abrir as configurações"), QMessageBox.ActionRole)
    caixa.addButton(tr("Mais tarde"), QMessageBox.RejectRole)
    b_ok = caixa.addButton(tr("Entendi, não mostrar mais"), QMessageBox.AcceptRole)
    b_ok.setStyleSheet(ESTILO_VERMELHO)
    caixa.setDefaultButton(b_ok)
    caixa.exec()
    clicado = caixa.clickedButton()
    if clicado is b_ok:
        s.set(CHAVE_VISTO, True)
        s.save()
        return "entendi"
    if clicado is b_conf:
        s.set(CHAVE_VISTO, True)                     # ele já viu onde fica
        s.save()
        abrir = getattr(win, "abrir_compressao", None)
        if abrir is not None:
            abrir()
        return "configurar"
    return "depois"
