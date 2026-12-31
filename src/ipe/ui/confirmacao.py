"""Janelas de confirmação pelo teclado em todo o Ipê (0.100.198).

Em toda caixa de mensagem com botões (QMessageBox):
- a letra do botão responde — Y/N em inglês, S/N em português, S/N em espanhol (a primeira letra do texto do botão,
  ou a sublinhada); se duas começam com a mesma letra, a tecla não faz nada;
- o **Sim** (Yes) fica em destaque e é o que o Enter aperta, mesmo que a janela tenha sido aberta com outro botão
  padrão — pedido do Filipe (31/12/2026). Esc continua sendo Não/Cancelar.

Fica num filtro de eventos da aplicação, sem mexer nas ~100 chamadas de QMessageBox espalhadas pelo programa.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractButton, QApplication, QMessageBox

_PADRAO = (QMessageBox.Yes, QMessageBox.YesToAll, QMessageBox.Ok, QMessageBox.Save)


def _letra(texto: str) -> str:
    t = (texto or "").strip()
    i = t.find("&")
    if 0 <= i < len(t) - 1 and t[i + 1] != "&":
        return t[i + 1].lower()
    t = t.replace("&", "")
    return t[:1].lower()


def botao_da_letra(caixa: QMessageBox, letra: str) -> QAbstractButton | None:
    """O único botão da caixa cuja letra é `letra` (None se nenhum ou mais de um)."""
    letra = (letra or "").lower()
    if not letra:
        return None
    achados = [b for b in caixa.buttons() if b.isVisible() and b.isEnabled() and _letra(b.text()) == letra]
    return achados[0] if len(achados) == 1 else None


def destacar_sim(caixa: QMessageBox) -> None:
    for padrao in _PADRAO:
        b = caixa.button(padrao)
        if b is not None:
            caixa.setDefaultButton(b)
            b.setFocus()
            return


class Confirmacao(QObject):
    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        t = ev.type()
        if t == QEvent.Show and isinstance(obj, QMessageBox):
            destacar_sim(obj)
        elif t == QEvent.KeyPress and isinstance(obj, (QAbstractButton, QMessageBox)):
            caixa = obj if isinstance(obj, QMessageBox) else obj.window()
            if isinstance(caixa, QMessageBox) and not (ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier
                                                                        | Qt.MetaModifier)):
                b = botao_da_letra(caixa, ev.text())
                if b is not None:
                    b.click()
                    return True
        return False


_filtro: Confirmacao | None = None


def ligar(app: QApplication | None = None) -> Confirmacao:
    """Liga uma vez para a aplicação inteira."""
    global _filtro
    app = app or QApplication.instance()
    if _filtro is None:
        _filtro = Confirmacao(app)
        app.installEventFilter(_filtro)
    return _filtro
