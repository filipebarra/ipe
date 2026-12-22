"""Confirmar o traçador do PET (0.100.192), como a altura, o peso e a glicemia: antes da carga tumoral e na janela PET.

O nome do radiofármaco é opcional no DICOM; a janela mostra o melhor palpite (confirmado, cabeçalho, descrição) e de
onde ele veio, e grava a escolha no exame (o arquivo não muda). As IAs que rodam sozinhas não perguntam: usam o palpite
e, se a imagem discordar, avisam no resultado.
"""
from __future__ import annotations

import logging

from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QVBoxLayout

from ipe.imaging import tracador as TR

log = logging.getLogger(__name__)

CHAVE_PERGUNTAR = "carga_pet.perguntar_tracador"


def cabecalho_pet(repo, study_uid: str):
    """O cabeçalho do PET do exame (sem os pixels), ou None."""
    import pydicom

    from ipe.ai import carga_pet as CP
    try:
        se = CP.serie_pet(repo, study_uid)
        inst = repo.instances_for_series(se.series_uid) if se is not None else []
        return pydicom.dcmread(str(inst[0]["path"]), stop_before_pixels=True, force=True) if inst else None
    except Exception:  # noqa: BLE001
        log.debug("cabeçalho do PET para o traçador", exc_info=True)
        return None


def texto_da_previa(e: TR.Escolha) -> str:
    from ipe.core.i18n import tr
    if e.fonte == "padrao" or not e.tracador:
        s = tr("O traçador não está no cabeçalho nem na descrição do exame.")
    else:
        s = tr("Sugerido pelo {}: {}.").format(tr(TR.FONTES[e.fonte]), tr(e.nome))
    if e.nuclideo:
        s += " " + tr("Radionuclídeo no cabeçalho: {}.").format(e.nuclideo.replace("F18", "F-18")
                                                                .replace("GA68", "Ga-68").replace("CU64", "Cu-64")
                                                                .replace("C11", "C-11"))
    return s


class TracadorDialog(QDialog):
    def __init__(self, previa: TR.Escolha, parent=None, perguntar: bool | None = None):
        super().__init__(parent)
        from ipe.core.i18n import tr
        self.setWindowTitle(tr("Traçador do PET"))
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        txt = QLabel(tr("O limiar e a captação fisiológica da carga tumoral dependem do traçador. O nome do "
                        "radiofármaco é opcional no DICOM; confirme aqui. Fica guardado neste exame (o arquivo não "
                        "muda)."))
        txt.setWordWrap(True)
        lay.addWidget(txt)
        info = QLabel(texto_da_previa(previa))
        info.setWordWrap(True)
        lay.addWidget(info)
        form = QFormLayout()
        self.combo = QComboBox()
        for k in TR.ORDEM:
            self.combo.addItem(tr(TR.NOMES[k]), k)
        atual = "psma1007" if previa.tracador == "psma" and previa.ligante == "1007" else (previa.tracador or "fdg")
        self.combo.setCurrentIndex(max(0, self.combo.findData(atual)))
        form.addRow(tr("Traçador:"), self.combo)
        lay.addLayout(form)
        self.c_perguntar = None
        if perguntar is not None:
            self.c_perguntar = QCheckBox(tr("Perguntar antes da carga tumoral quando o traçador não estiver "
                                            "confirmado"))
            self.c_perguntar.setChecked(bool(perguntar))
            lay.addWidget(self.c_perguntar)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def tracador(self) -> str:
        return self.combo.currentData() or ""

    def perguntar(self) -> bool:
        return self.c_perguntar is None or self.c_perguntar.isChecked()


def pedir(parent, repo, study_uid: str, settings=None, sempre: bool = False) -> bool:
    """Antes de rodar a carga tumoral à mão: se o traçador ainda não foi confirmado neste exame, pergunta. False =
    cancelou. Com "perguntar" desligado nas Configurações, só passa (a imagem decide e avisa)."""
    perguntar = True
    if settings is not None:
        try:
            v = settings.get(CHAVE_PERGUNTAR, True)
            perguntar = True if v is None else bool(v)
        except Exception:  # noqa: BLE001
            perguntar = True
    if not sempre and (not perguntar or TR.confirmado(repo, study_uid)):
        return True
    previa = TR.previa(repo, study_uid, cabecalho_pet(repo, study_uid))
    d = TracadorDialog(previa, parent, perguntar=perguntar)
    if d.exec() != QDialog.Accepted:
        return False
    from ipe.auth import session as S
    try:
        quem = getattr(S.get(), "username", "") or ""
    except Exception:  # noqa: BLE001
        quem = ""
    TR.confirmar(repo, study_uid, d.tracador(), quem)
    if settings is not None and d.perguntar() != perguntar:
        try:
            settings.set(CHAVE_PERGUNTAR, d.perguntar())
            settings.save()
        except Exception:  # noqa: BLE001
            log.debug("guardar perguntar traçador", exc_info=True)
    return True
