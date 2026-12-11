r"""Vídeos das novidades da 0.100.183, gravados do próprio Ipê sem janela (Qt offscreen), com legenda na tela.

Clipes (cada um explica uma função, passo a passo, com a legenda embaixo):
  video       Gravar vídeo do quadro           emenda      Emendar séries (coluna total)
  protocolos  Exportar/importar protocolos     perfusao    Perfusão de crânio
  osso        Tirar o osso na angio-TC         anotacao    Anotar para treinar IA
  fluxo       Fluxo por contraste de fase      ecg         ECG em DICOM
  dti         DTI e tratografia                endoscopia  Endoscopia virtual

Os exames são fantomas desenhados (`fantomas_183.py`, paciente EXEMPLO^NOVIDADES) e os exames de exemplo do Ipê.

Uso:   python tools/videos/gravar_novidades_183.py en|pt|es [clipe ...]
       python tools/videos/gravar_novidades_183.py tutorial en|pt|es     (junta os clipes num vídeo só, com abertura)
Saída: site/media/clipes/<língua>/n183_<clipe>.mp4 + .jpg; o tutorial em site/media/tutoriais/n183-<língua>.mp4.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["IPE_SEM_GITHUB"] = "1"
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(Path(__file__).parent))

import numpy as np  # noqa: E402

from gravar_odonto import ALTURA, LARGURA, QPS, esperar  # noqa: E402
from gravar_novidades import Gravador2, Sessao, _ancora, _botao_de, exames_de_exemplo  # noqa: E402

VERSAO = "0.100.183"


def L(pt: str, en: str, es: str) -> dict:
    return {"pt": pt, "en": en, "es": es}


TITULOS = {
    "video": L("Gravar vídeo do quadro", "Record a video of the viewport", "Grabar vídeo del cuadro"),
    "emenda": L("Emendar séries", "Stitch series", "Unir series"),
    "protocolos": L("Protocolos de exibição em arquivo", "Hanging protocols as files",
                    "Protocolos de visualización en archivo"),
    "perfusao": L("Perfusão de crânio", "Brain perfusion", "Perfusión cerebral"),
    "osso": L("Tirar o osso na angio-TC", "Remove bone in CT angiography", "Quitar el hueso en la angio-TC"),
    "anotacao": L("Anotar para treinar IA", "Annotate to train AI", "Anotar para entrenar IA"),
    "fluxo": L("Fluxo por contraste de fase", "Phase-contrast flow", "Flujo por contraste de fase"),
    "ecg": L("ECG em DICOM", "DICOM ECG", "ECG en DICOM"),
    "dti": L("DTI e tratografia", "DTI and tractography", "DTI y tractografía"),
    "endoscopia": L("Endoscopia virtual", "Virtual endoscopy", "Endoscopia virtual"),
}
FANTOMA = L("Exame sintético (fantoma desenhado), não é paciente.", "Synthetic study (drawn phantom), not a patient.",
            "Estudio sintético (fantoma dibujado), no es paciente.")


class Gravador3(Gravador2):
    """Gravador2 + legenda embaixo (o que está acontecendo) e o título da função no alto."""

    def __init__(self, w, app, nome, lingua, titulo: str):
        super().__init__(w, app, "n183_" + nome, lingua)
        self.legenda = ""
        self.titulo = titulo
        self.rodape = ""

    def diz(self, texto: dict, s: float = 0.0) -> None:
        self.legenda = texto[self.lingua]
        if s:
            self.segurar(s)

    def quadro(self) -> None:
        from PySide6.QtCore import QPoint, QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QPainter, QPen
        img = self.w.grab().toImage()
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        for jan in self.janelas:
            pm = jan.grab()
            pos = getattr(jan, "_pos_no_video", None)
            if pos is None:
                x = (img.width() - pm.width()) // 2
                y = max(40, (img.height() - pm.height()) // 2 - 30)
            else:
                x, y = pos
            p.fillRect(x + 6, y + 6, pm.width(), pm.height(), QColor(0, 0, 0, 110))
            p.drawPixmap(QPoint(x, y), pm)
        if self.menu is not None:
            m, pos = self.menu
            pm = m.grab()
            pos = QPoint(min(pos.x(), img.width() - pm.width() - 4), pos.y())
            p.drawPixmap(pos, pm)
        if self.marca is not None:
            c, fase = self.marca
            r = 11 + 9 * fase
            p.setPen(QPen(QColor(255, 200, 40, int(255 * (1 - 0.6 * fase))), 4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r))
            p.setBrush(QColor(255, 200, 40))
            p.drawEllipse(QRectF(c.x() - 4, c.y() - 4, 8, 8))
        W, H = img.width(), img.height()
        # título (canto de cima, à direita)
        f = QFont()
        f.setPixelSize(22)
        f.setBold(True)
        p.setFont(f)
        tw = p.fontMetrics().horizontalAdvance(self.titulo) + 36
        caixa = QRectF(W - tw - 16, H - 150, tw, 40)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(46, 125, 50, 235))
        p.drawRoundedRect(caixa, 8, 8)
        p.setPen(QColor(255, 255, 255))
        p.drawText(caixa, Qt.AlignCenter, self.titulo)
        # legenda
        if self.legenda:
            f.setPixelSize(30)
            f.setBold(False)
            p.setFont(f)
            r = QRectF(40, H - 100, W - 80, 84)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 200))
            p.drawRoundedRect(r, 10, 10)
            p.setPen(QColor(255, 255, 255))
            p.drawText(r.adjusted(20, 4, -20, -4), Qt.AlignCenter | Qt.TextWordWrap, self.legenda)
        if self.rodape:
            f.setPixelSize(17)
            p.setFont(f)
            p.setPen(QColor(230, 230, 230, 220))
            p.drawText(QRectF(40, H - 124, W - 80, 22), Qt.AlignLeft | Qt.AlignVCenter, self.rodape)
        p.end()
        img.save(str(self.pasta / f"{self.n:05d}.png"))
        self.n += 1

    # ---------------------------------------------------------------- ajudas
    def clicar_widget(self, widget, s: float = 0.6, acao=None) -> None:
        """Marca de clique no centro de um widget da janela principal (ou de uma janela pintada por cima)."""
        from PySide6.QtCore import QPoint
        c = self._centro_no_video(widget)
        k = max(1, int(s * QPS))
        for i in range(k):
            self.marca = (c, i / k)
            esperar(self.app, 0.01)
            self.quadro()
            if acao is not None and i == k // 2:
                acao()
        self.marca = None
        _ = QPoint

    def _centro_no_video(self, widget):
        from PySide6.QtCore import QPoint
        top = widget.window()
        c = widget.mapTo(top, QPoint(widget.width() // 2, widget.height() // 2))
        if top is self.w:
            return c
        if top in self.janelas:
            pm = top.grab()
            pos = getattr(top, "_pos_no_video", None)
            if pos is None:
                x = (self.w.width() - pm.width()) // 2
                y = max(40, (self.w.height() - pm.height()) // 2 - 30)
            else:
                x, y = pos
            return QPoint(x + c.x(), y + c.y())
        return c

    def botao_do_app(self, tab, action_id: str):
        from PySide6.QtWidgets import QToolButton
        for b in tab.findChildren(QToolButton):
            a = b.defaultAction()
            if a is not None and a.data() == action_id and b.isVisible():
                return b
        return None

    def rolar(self, vp, de: int, ate: int, s: float) -> None:
        n = max(1, int(s * QPS))
        for k in range(n):
            vp.go_to(int(round(de + (ate - de) * k / max(n - 1, 1))))
            esperar(self.app, 0.005)
            self.quadro()


def mostrar_app(S, tab, ids: list[str]) -> None:
    """Liga os botões das aplicações (o exame de fantoma pode não casar com a regra) e mostra a barra."""
    for i in ids:
        S.settings.set(f"aplicacoes.{i}", "sempre")
    for f in ("_atualizar_aplicacoes", "atualizar_aplicacoes", "_refresh_apps"):
        if hasattr(tab, f):
            try:
                getattr(tab, f)()
            except Exception:  # noqa: BLE001
                pass
    esperar(S.app, 0.3)


# ====================================================================================== clipes
def clipe_video(S, lingua):
    from ipe.ui.viewer.gravar_video import GravarVideoDialog, gravar
    tab, a = S.abrir("ACC1001")
    a.go_to(0)
    g = Gravador3(S.w, S.app, "video", lingua, TITULOS["video"][lingua])
    g.diz(L("Um quadro com uma TC. Queremos mandar a rolagem para alguém, em vídeo.",
            "A viewport with a CT. We want to send the scroll to someone, as a video.",
            "Un cuadro con una TC. Queremos enviar el desplazamiento a alguien, en vídeo."), 2.0)
    acao = tab.actions_by_id["view.video"] if hasattr(tab, "actions_by_id") else None
    if acao is None:
        from PySide6.QtGui import QAction
        acao = next(x for x in tab.findChildren(QAction) if x.data() == "view.video")
    botao = _botao_de(tab, acao)
    g.diz(L("Menu da rolagem ▸ Gravar vídeo do quadro…", "Scroll menu ▸ Record video of the viewport…",
            "Menú del desplazamiento ▸ Grabar vídeo del cuadro…"))
    g.menu_com(botao.menu(), _ancora(g, botao), [acao], 2.2)
    d = GravarVideoDialog(a, S.settings, S.w)
    d.caminho.setText(str(Path(tempfile.gettempdir()) / "tc_rolagem.mp4"))
    d.show()
    esperar(S.app, 0.2)
    g.janelas = [d]
    g.diz(L("Escolha o que gravar: os cortes, as fases de uma dinâmica, uma volta no 3D — ou ao vivo, enquanto mexe.",
            "Choose what to record: the slices, the phases of a dynamic study, a 3D turn — or live, while you work.",
            "Elija qué grabar: los cortes, las fases de una dinámica, una vuelta en 3D — o en vivo, mientras trabaja."),
          3.4)
    g.clicar_widget(d.ida, 0.5, lambda: d.ida.setChecked(True))
    g.diz(L("Velocidade, ida e volta, repetir; sai em MP4 ou numa pasta de PNG.",
            "Speed, back and forth, repeat; it comes out as MP4 or a folder of PNGs.",
            "Velocidad, ida y vuelta, repetir; sale en MP4 o en una carpeta de PNG."), 2.8)
    g.clicar_widget(d.b_ok, 0.6)
    d.hide()
    g.janelas = []
    g.diz(L("O vídeo mostra o quadro como está na tela — com medidas e anotações. Com Ocultar, sem o nome do paciente.",
            "The video shows the viewport as on screen — with measurements and annotations. With Hide, no patient name.",
            "El vídeo muestra el cuadro como está en pantalla — con medidas y anotaciones. Con Ocultar, sin el nombre "
            "del paciente."))
    n = len(a.frames)
    g.rolar(a, 0, n - 1, 2.5)
    g.rolar(a, n - 1, 0, 2.5)
    g.poster = g.n - 20
    ok, k, _e = gravar(a, str(Path(tempfile.gettempdir()) / "tc_rolagem.mp4"), "serie", fps=10)
    g.diz(L(f"Pronto: {k} quadros num MP4, para mandar a quem pediu ou para a aula.",
            f"Done: {k} frames in an MP4, to send to whoever asked or to use in class.",
            f"Listo: {k} cuadros en un MP4, para enviar a quien lo pidió o para la clase."), 2.6)
    return g.salvar(poster=g.poster)


def clipe_emenda(S, lingua):
    from ipe.ui.viewer.emenda_dialog import EmendaDialog
    tab, a = S.abrir("EMD183")
    tab.set_layout(1, 3)
    esperar(S.app, 0.4)
    mr = sorted([s for s in S.repo.series_for_study(tab.study_uid) if s.modality == "MR"],
                key=lambda s: s.series_number)
    for vp, se in zip(tab.viewports, mr):
        tab._activate(vp)
        tab.load_series_into(vp, se.series_uid)
        esperar(S.app, 0.3)
        vp.go_to(len(vp.frames) // 2)
        vp.fit()
    esperar(S.app, 0.4)
    g = Gravador3(S.w, S.app, "emenda", lingua, TITULOS["emenda"][lingua])
    g.rodape = FANTOMA[lingua]
    g.diz(L("RM de coluna total em três estações. Cada uma com um brilho, por causa da bobina.",
            "Whole-spine MR in three stations. Each has its own brightness, because of the coil.",
            "RM de columna total en tres estaciones. Cada una con un brillo, por la bobina."), 3.0)
    mostrar_app(S, tab, ["emenda"])
    b = g.botao_do_app(tab, "emenda.abrir")
    g.diz(L("Botão Emendar.", "The Stitch button.", "Botón Unir."))
    if b is not None:
        g.clicar_widget(b, 0.8)
    else:
        g.segurar(0.8)
    tab.set_layout(1, 1)
    d = EmendaDialog(tab, S.w)
    d.resize(1100, 720)
    d.show()
    esperar(S.app, 0.3)
    g.janelas = [d]
    d.marcar([s.series_uid for s in mr])
    esperar(S.app, 0.2)
    g.diz(L("Marque as séries de cima para baixo. Estações de RM/TC se juntam pela posição no espaço.",
            "Tick the series from top to bottom. MR/CT stations are joined by their position in space.",
            "Marque las series de arriba hacia abajo. Las estaciones de RM/TC se unen por la posición en el espacio."),
          3.2)
    d.calcular()
    esperar(S.app, 0.3)
    g.diz(L("A prévia: uma coluna só, com o brilho igualado entre as partes.",
            "The preview: one spine, with brightness matched between the parts.",
            "La vista previa: una sola columna, con el brillo igualado entre las partes."), 3.6)
    g.poster = g.n - 10
    g.diz(L("Radiografias em partes também: o Ipê acha a região em comum, e a junção pode ser corrigida.",
            "Radiographs in parts too: Ipê finds the overlapping region, and the junction can be corrected.",
            "Radiografías en partes también: Ipê encuentra la región en común, y la unión se puede corregir."), 3.0)
    uid = None
    r = d.salvar()
    if r:
        uid = r[0]
    d.hide()
    g.janelas = []
    if uid:
        tab.recarregar_series()
        esperar(S.app, 0.4)
        try:
            tab.load_series_into(tab.active, uid)
        except Exception:  # noqa: BLE001
            pass
        esperar(S.app, 0.4)
        tab.active.go_to(len(tab.active.frames) // 2)
        tab.active.fit()
    g.diz(L("Salva como série nova do exame: mede, vai para o filme e para o PACS.",
            "Saved as a new series of the study: you can measure it, print it and send it to PACS.",
            "Guardada como serie nueva del estudio: se mide, va a la película y al PACS."), 3.2)
    return g.salvar(poster=g.poster)


def clipe_protocolos(S, lingua):
    from PySide6.QtWidgets import QPushButton
    from ipe.imaging import mammo as M
    from ipe.ui.protocolos_arquivo_ui import EscolherProtocolos
    from ipe.ui.viewer.protocolos_editor import ProtocolosDialog
    tab, a = S.abrir("ACC1001")
    g = Gravador3(S.w, S.app, "protocolos", lingua, TITULOS["protocolos"][lingua])
    dlg = ProtocolosDialog(S.settings, S.w)
    dlg.setMinimumSize(0, 0)
    dlg.resize(1200, 700)
    dlg.show()
    esperar(S.app, 0.4)
    dlg._pos_no_video = ((S.w.width() - dlg.width()) // 2, 70)
    g.janelas = [dlg]
    g.diz(L("Configurações ▸ Protocolos de exibição: agora com Exportar… e Importar….",
            "Settings ▸ Hanging protocols: now with Export… and Import….",
            "Configuración ▸ Protocolos de visualización: ahora con Exportar… e Importar…."), 2.4)
    from ipe.ui.qt_i18n import mesmo
    bexp = next((b for b in dlg.findChildren(QPushButton) if mesmo(b.text(), "Exportar…")), None)
    if bexp is not None:
        g.clicar_widget(bexp, 0.8)
    genericos = dlg.editor.protocolos()
    if not genericos:
        genericos = [{"name": n} for n in ("TC tórax — atual × anterior", "RM crânio 2×2", "RM mama dinâmica")]
    mg = M.mg_protocols(S.settings) or [{"name": "Mamografia 4 incidências"}]
    e = EscolherProtocolos("Exportar protocolos", genericos, mg,
                           "Marque os protocolos que vão no arquivo. Ele pode ser importado no Ipê de outro "
                           "computador (Configurações ▸ Protocolos de exibição ▸ Importar…).", parent=S.w)
    e.show()
    esperar(S.app, 0.3)
    g.janelas = [dlg, e]
    g.diz(L("Marque os que vão no arquivo (.ipeprot.json) — os gerais e os da mamografia.",
            "Tick the ones that go in the file (.ipeprot.json) — general and mammography ones.",
            "Marque los que van en el archivo (.ipeprot.json) — los generales y los de mamografía."), 3.4)
    g.poster = g.n - 5
    g.diz(L("No outro computador, Importar…: nada é apagado; o de mesmo nome entra como “(importado)”.",
            "On the other computer, Import…: nothing is deleted; one with the same name comes in as “(imported)”.",
            "En el otro equipo, Importar…: nada se borra; el del mismo nombre entra como “(importado)”."), 3.4)
    g.diz(L("Assim a clínica inteira lê com os mesmos protocolos, em todas as estações.",
            "So the whole practice reads with the same protocols, on every workstation.",
            "Así toda la clínica lee con los mismos protocolos, en todas las estaciones."), 2.6)
    e.hide()
    dlg.hide()
    g.janelas = []
    return g.salvar(poster=g.poster)


def clipe_perfusao(S, lingua):
    from ipe.ui.viewer.perfusao_dialog import PerfusaoDialog
    tab, a = S.abrir("PERF183")
    a.go_to(2)
    g = Gravador3(S.w, S.app, "perfusao", lingua, TITULOS["perfusao"][lingua])
    g.rodape = FANTOMA[lingua]
    g.diz(L("TC de perfusão: os mesmos cortes repetidos no tempo, durante a passagem do contraste.",
            "CT perfusion: the same slices repeated over time, while the contrast goes through.",
            "TC de perfusión: los mismos cortes repetidos en el tiempo, durante el paso del contraste."))
    n = len(a.frames)
    g.rolar(a, 2, min(n - 1, 2 + 4 * 14), 2.6)
    mostrar_app(S, tab, ["perfusao"])
    b = g.botao_do_app(tab, "perfusao.abrir")
    g.diz(L("Botão Perfusão.", "The Perfusion button.", "Botón Perfusión."))
    if b is not None:
        g.clicar_widget(b, 0.8)
    d = PerfusaoDialog(tab, S.w)
    d.resize(1200, 800)
    d.show()
    esperar(S.app, 0.3)
    g.janelas = [d]
    g.diz(L("O Ipê acha sozinho a artéria (AIF) e a veia (VOF) e mostra as curvas.",
            "Ipê finds the artery (AIF) and the vein (VOF) by itself and shows the curves.",
            "Ipê encuentra solo la arteria (AIF) y la vena (VOF) y muestra las curvas."), 0.6)
    d.calcular()
    esperar(S.app, 0.3)
    g.segurar(2.6)
    g.diz(L("CBF, CBV, MTT, Tmax e TTP por deconvolução SVD. Aqui: Tmax alto no território da ACM esquerda.",
            "CBF, CBV, MTT, Tmax and TTP by SVD deconvolution. Here: high Tmax in the left MCA territory.",
            "CBF, CBV, MTT, Tmax y TTP por deconvolución SVD. Aquí: Tmax alto en el territorio de la ACM izquierda."),
          3.8)
    g.poster = g.n - 10
    d.salvar_e_mostrar()
    d.hide()
    g.janelas = []
    esperar(S.app, 0.4)
    mapas = sorted([s for s in S.repo.series_for_study(tab.study_uid) if s.series_number == 945],
                   key=lambda s: s.description)
    tab.set_layout(1, 3)
    esperar(S.app, 0.4)
    quero = ("CBF", "CBV", "Tmax")
    for vp, nome in zip(tab.viewports, quero):
        se = next((s for s in mapas if nome in (s.description or "")), None)
        if se is None:
            continue
        tab._activate(vp)
        tab.load_series_into(vp, se.series_uid)
        esperar(S.app, 0.3)
        vp.go_to(min(2, len(vp.frames) - 1))
        try:
            vp.set_colormap("cardiac")
        except Exception:  # noqa: BLE001
            pass
        vp.fit()
    esperar(S.app, 0.4)
    g.diz(L("Os mapas viram séries coloridas do exame. É ferramenta de pesquisa: sem limiares de núcleo/penumbra.",
            "The maps become color series of the study. It is a research tool: no core/penumbra thresholds.",
            "Los mapas se vuelven series en color del estudio. Es herramienta de investigación: sin umbrales de "
            "núcleo/penumbra."), 3.6)
    return g.salvar(poster=g.poster)


def clipe_osso(S, lingua):
    tab, a = S.abrir("ANG183")
    uid = a.series_uid
    S.settings.set("viewer.render3d_size", 200)
    v = tab.abrir_3d_no_quadro(a, uid, "vr")
    esperar(S.app, 0.6)
    vp = tab.viewports[0]
    v3 = getattr(vp, "render3d", None) or v
    try:
        v3.apply_preset("vessels")
    except Exception:  # noqa: BLE001
        pass
    g = Gravador3(S.w, S.app, "osso", lingua, TITULOS["osso"][lingua])
    g.rodape = FANTOMA[lingua]

    def girar(az0, az1, s, el=12.0):
        k = max(2, int(s * QPS))
        for i in range(k):
            v3.set_view(az0 + (az1 - az0) * i / (k - 1), el)
            v3.refresh(fast=True)
            esperar(S.app, 0.005)
            g.quadro()
    g.diz(L("Angio-TC em 3D: a aorta e os ramos ficam escondidos atrás da coluna e das costelas.",
            "CT angiography in 3D: the aorta and its branches hide behind the spine and the ribs.",
            "Angio-TC en 3D: la aorta y sus ramas quedan escondidas detrás de la columna y las costillas."))
    girar(0, 120, 4.0)
    g.diz(L("Menu de esculpir ▸ Tirar o osso (angio-TC).", "Sculpt menu ▸ Remove bone (CT angiography).",
            "Menú de esculpir ▸ Quitar el hueso (angio-TC)."), 1.6)
    v3.remove_bone()
    esperar(S.app, 0.3)
    g.diz(L("O osso cortical é achado, cresce para o trabecular e sai do volume. Ficam os vasos.",
            "Cortical bone is found, grows into trabecular bone and leaves the volume. The vessels stay.",
            "Se encuentra el hueso cortical, crece al trabecular y sale del volumen. Quedan los vasos."))
    girar(120, 380, 6.0)
    g.poster = g.n - 30
    g.diz(L("Confira as artérias encostadas no osso; “Volume inteiro” desfaz.",
            "Check the arteries touching bone; “Whole volume” undoes it.",
            "Revise las arterias pegadas al hueso; “Volumen entero” lo deshace."), 2.6)
    return g.salvar(poster=g.poster)


def clipe_anotacao(S, lingua):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from ipe.ui.viewer.anotacao_painel import AnotacaoPainel
    tab, a = S.abrir("ACC1001")
    a.go_to(len(a.frames) // 2)
    esperar(S.app, 0.3)
    g = Gravador3(S.w, S.app, "anotacao", lingua, TITULOS["anotacao"][lingua])
    d = AnotacaoPainel(tab, S.w)
    d.resize(520, d.height())
    d.show()
    d.move(S.w.mapToGlobal(QPoint(90, 120)))
    esperar(S.app, 0.3)
    d._pos_no_video = (90, 110)
    g.janelas = [d]
    g.diz(L("Anotar p/ IA: uma árvore de classes, cada uma com cor e rótulo numérico.",
            "Annotate for AI: a tree of classes, each with a color and a numeric label.",
            "Anotar p/ IA: un árbol de clases, cada una con color y etiqueta numérica."), 1.0)
    nomes = {"pt": ("Pulmão", "nódulo", "linfonodo"), "en": ("Lung", "nodule", "lymph node"),
             "es": ("Pulmón", "nódulo", "ganglio")}[lingua]
    d.novo_grupo(nomes[0])
    esperar(S.app, 0.2)
    g.segurar(0.8)
    d.nova_classe(nomes[1], nomes[0])
    esperar(S.app, 0.2)
    g.segurar(0.8)
    d.nova_classe(nomes[2], nomes[0])
    esperar(S.app, 0.2)
    g.segurar(1.0)
    # escolhe a classe "nódulo"
    try:
        it = d.arvore.findItems(nomes[1], Qt.MatchRecursive | Qt.MatchExactly)[0]
        d.arvore.setCurrentItem(it)
    except Exception:  # noqa: BLE001
        pass
    esperar(S.app, 0.2)
    try:
        d.arvore.setColumnWidth(0, 220)
    except Exception:  # noqa: BLE001
        pass
    g.diz(L("Com a classe escolhida, cada elipse, retângulo ou polígono novo já nasce com o nome e a cor.",
            "With a class chosen, each new ellipse, rectangle or polygon is born with its name and color.",
            "Con la clase elegida, cada elipse, rectángulo o polígono nuevo nace con el nombre y el color."), 1.2)
    tab.set_left_tool("ellipse")
    esperar(S.app, 0.2)
    from PySide6.QtCore import QPointF
    p0 = a.image_to_widget(QPointF(171, 104)).toPoint()
    p1 = a.image_to_widget(QPointF(190, 123)).toPoint()
    QTest.mousePress(a, Qt.LeftButton, Qt.NoModifier, p0)
    k = int(0.8 * QPS)
    for i in range(1, k + 1):
        t = i / k
        q = QPoint(int(p0.x() + (p1.x() - p0.x()) * t), int(p0.y() + (p1.y() - p0.y()) * t))
        QTest.mouseMove(a, q)
        g.marca = (a.mapTo(S.w, q), 0.0)
        esperar(S.app, 0.01)
        g.quadro()
    QTest.mouseRelease(a, Qt.LeftButton, Qt.NoModifier, p1)
    g.marca = None
    esperar(S.app, 0.3)
    g.segurar(2.0)
    g.poster = g.n - 5
    g.diz(L("A árvore e os contornos vão e voltam em JSON — anônimos — para quem treina o modelo.",
            "The tree and the contours go out and come back as JSON — anonymous — for whoever trains the model.",
            "El árbol y los contornos van y vuelven en JSON — anónimos — para quien entrena el modelo."), 3.0)
    g.diz(L("E Exportar ▸ Para treinar IA usa as classes como rótulos (nnU-Net e COCO).",
            "And Export ▸ To train AI uses the classes as labels (nnU-Net and COCO).",
            "Y Exportar ▸ Para entrenar IA usa las clases como etiquetas (nnU-Net y COCO)."), 3.0)
    d.close()
    g.janelas = []
    return g.salvar(poster=g.poster)


def clipe_fluxo(S, lingua):
    from PySide6.QtCore import QPointF
    from ipe.imaging.measure import Annotation
    from ipe.ui.viewer.fluxo_dialog import FluxoDialog
    tab, a = S.abrir("FLX183")
    esperar(S.app, 0.3)
    a.fit()
    g = Gravador3(S.w, S.app, "fluxo", lingua, TITULOS["fluxo"][lingua])
    g.rodape = FANTOMA[lingua]
    g.diz(L("RM de contraste de fase: magnitude e fase, 25 fases do ciclo cardíaco.",
            "Phase-contrast MR: magnitude and phase, 25 phases of the cardiac cycle.",
            "RM de contraste de fase: magnitud y fase, 25 fases del ciclo cardíaco."))
    n = len(a.frames)
    g.rolar(a, 0, n - 1, 2.6)
    a.go_to(8)
    g.diz(L("Desenhe uma ROI na aorta ascendente e selecione-a.", "Draw an ROI on the ascending aorta and select it.",
            "Dibuje una ROI en la aorta ascendente y selecciónela."), 0.5)
    roi = Annotation("ellipse", a.frame_key(), [(42.0, 36.0), (70.0, 64.0)], study_uid=a.study_uid,
                     series_uid=a.series_uid)
    a.annotations.append(roi)
    a.selected = roi
    a.update()
    g.clique_px(a, 56, 50, 0.6, real=False)
    g.segurar(1.0)
    mostrar_app(S, tab, ["fluxo"])
    b = g.botao_do_app(tab, "fluxo.abrir")
    g.diz(L("Botão Fluxo.", "The Flow button.", "Botón Flujo."))
    if b is not None:
        g.clicar_widget(b, 0.8)
    d = FluxoDialog(tab, S.w)
    d.resize(1100, 760)
    d.show()
    esperar(S.app, 0.2)
    d.calcular()
    esperar(S.app, 0.3)
    g.janelas = [d]
    g.diz(L("O VENC vem do cabeçalho. Velocidade e vazão no ciclo, volumes e fração regurgitante.",
            "VENC comes from the header. Velocity and flow rate over the cycle, volumes and regurgitant fraction.",
            "El VENC viene de la cabecera. Velocidad y caudal en el ciclo, volúmenes y fracción regurgitante."), 4.2)
    g.poster = g.n - 10
    g.diz(L("Uma segunda ROI em tecido parado corrige o fundo; avisa quando chega perto do VENC (aliasing).",
            "A second ROI in static tissue corrects the background; it warns when close to VENC (aliasing).",
            "Una segunda ROI en tejido estático corrige el fondo; avisa cuando se acerca al VENC (aliasing)."), 3.2)
    d.hide()
    g.janelas = []
    _ = QPointF
    return g.salvar(poster=g.poster)


def clipe_ecg(S, lingua):
    from ipe.ui.viewer.ecg_dialog import EcgDialog
    tab, a = S.abrir("ECG183")
    vp = next(v for v in tab.viewports if v.frames)
    tab._activate(vp)
    vp.fit()
    esperar(S.app, 0.3)
    g = Gravador3(S.w, S.app, "ecg", lingua, TITULOS["ecg"][lingua])
    g.rodape = FANTOMA[lingua]
    g.diz(L("Um ECG em DICOM (Waveform) abre no quadro, no papel milimetrado: 12 derivações e o ritmo.",
            "A DICOM ECG (Waveform) opens in the viewport, on grid paper: 12 leads and the rhythm strip.",
            "Un ECG en DICOM (Waveform) se abre en el cuadro, en papel milimetrado: 12 derivaciones y el ritmo."), 3.4)
    from PySide6.QtCore import QPointF
    c = QPointF(vp.width() / 2, vp.height() / 2)
    for t in np.linspace(0, 1, int(0.8 * QPS)):
        z = 1.0 + 1.3 * float(t)
        vp.set_zoom_pan(z, QPointF(c.x() * 0.0, 0) * float(t))
        esperar(S.app, 0.005)
        g.quadro()
    g.diz(L("Zoom à vontade; a régua mede em mm do papel.", "Zoom as you like; the ruler measures paper mm.",
            "Zoom a gusto; la regla mide en mm del papel."), 2.0)
    vp.fit()
    mostrar_app(S, tab, ["ecg"])
    b = g.botao_do_app(tab, "ecg.abrir")
    g.diz(L("Botão ECG: velocidade, ganho, filtro e a frequência cardíaca.",
            "ECG button: speed, gain, filter and heart rate.", "Botón ECG: velocidad, ganancia, filtro y frecuencia."))
    if b is not None:
        g.clicar_widget(b, 0.8)
    d = EcgDialog(tab, S.w)
    d.show()
    esperar(S.app, 0.3)
    d._pos_no_video = (S.w.width() - d.width() - 30, 120)
    g.janelas = [d]
    g.segurar(1.6)
    g.clicar_widget(d.vel, 0.6, lambda: d.vel.setCurrentIndex(d.vel.findData(50.0)))
    d.aplicar()
    esperar(S.app, 0.3)
    g.diz(L("A 50 mm/s o traçado abre. O Ipê não interpreta o ECG.", "At 50 mm/s the trace spreads out. Ipê does not "
            "interpret the ECG.", "A 50 mm/s el trazado se abre. Ipê no interpreta el ECG."), 3.4)
    g.poster = g.n - 10
    d.hide()
    g.janelas = []
    return g.salvar(poster=g.poster)


def clipe_dti(S, lingua):
    from ipe.ui.viewer.dti_dialog import DtiDialog
    tab, a = S.abrir("DTI183")
    t1 = next(s for s in S.repo.series_for_study(tab.study_uid) if "T1" in (s.description or ""))
    tab.load_series_into(a, t1.series_uid)
    esperar(S.app, 0.4)
    a.go_to(12)
    a.fit()
    g = Gravador3(S.w, S.app, "dti", lingua, TITULOS["dti"][lingua])
    g.rodape = FANTOMA[lingua]
    g.diz(L("RM de crânio com uma série de tensor de difusão (b0 + 12 direções).",
            "Brain MR with a diffusion tensor series (b0 + 12 directions).",
            "RM de cráneo con una serie de tensor de difusión (b0 + 12 direcciones)."), 2.4)
    mostrar_app(S, tab, ["dti"])
    b = g.botao_do_app(tab, "dti.abrir")
    g.diz(L("Botão DTI ▸ Calcular o tensor.", "DTI button ▸ Fit the tensor.", "Botón DTI ▸ Calcular el tensor."))
    if b is not None:
        g.clicar_widget(b, 0.8)
    d = DtiDialog(tab, S.w)
    d.resize(1250, 760)
    d.show()
    esperar(S.app, 0.2)
    d.calcular()
    d.corte.setValue(12)
    esperar(S.app, 0.3)
    g.janelas = [d]
    g.diz(L("FA, MD e FA colorido: vermelho = esquerda-direita, verde = frente-trás, azul = cima-baixo.",
            "FA, MD and color FA: red = left-right, green = front-back, blue = up-down.",
            "FA, MD y FA color: rojo = izquierda-derecha, verde = adelante-atrás, azul = arriba-abajo."), 3.6)
    d.semente.setCurrentIndex(1)
    d.tratos()
    esperar(S.app, 0.3)
    g.diz(L("Tratografia: sementes numa ROI ou no cérebro inteiro. Os tratos giram em 3D.",
            "Tractography: seeds in an ROI or the whole brain. The tracts rotate in 3D.",
            "Tractografía: semillas en una ROI o en el cerebro entero. Los tractos giran en 3D."))
    for az in np.linspace(30, 210, int(4.5 * QPS)):
        d.v3d.az = float(az)
        d.v3d.redesenhar()
        esperar(S.app, 0.003)
        g.quadro()
    g.poster = g.n - 5
    d.b_quadro.setChecked(True)
    esperar(S.app, 0.3)
    d.hide()
    g.janelas = []
    g.diz(L("Com “Tratos nos quadros”, aparecem sobre as imagens. Salva FA como série e exporta .trk.",
            "With “Tracts in the viewports”, they appear over the images. FA is saved as a series; .trk export.",
            "Con “Tractos en los cuadros”, aparecen sobre las imágenes. Guarda el FA como serie y exporta .trk."))
    g.rolar(a, 12, 6, 1.4)
    g.rolar(a, 6, 14, 2.0)
    g.segurar(1.0)
    d.b_quadro.setChecked(False)
    return g.salvar(poster=g.poster)


def clipe_endoscopia(S, lingua):
    from ipe.ui.viewer.endoscopia_dialog import abrir_endoscopia
    tab, a = S.abrir("COL183")
    tab.set_layout(1, 1)
    esperar(S.app, 0.3)
    z0 = 14
    a.go_to(z0)
    a.fit()
    g = Gravador3(S.w, S.app, "endoscopia", lingua, TITULOS["endoscopia"][lingua])
    g.rodape = FANTOMA[lingua]
    g.diz(L("Colonografia por TC. Com o cursor 3D (X), marque um ponto dentro da luz do cólon.",
            "CT colonography. With the 3D cursor (X), mark a point inside the colon lumen.",
            "Colonografía por TC. Con el cursor 3D (X), marque un punto dentro de la luz del colon."), 1.2)
    P = None
    try:
        import pydicom
        ds = pydicom.dcmread(a.frames[a.index].path, stop_before_pixels=True)
        zmm = float(ds.ImagePositionPatient[2])
        k = -zmm                                     # o corte k do fantoma fica em z = −k mm
        cx = 64 + 26 * np.sin(k / 40.0)
        cy = 64 + 14 * np.cos(k / 33.0)
        P = np.array([-64.0 + cx, -64.0 + cy, zmm])
    except Exception:  # noqa: BLE001
        pass
    u, v, _d = a.patient_to_pixel(P)
    g.clique_px(a, u, v, 0.7, real=False)
    a.cursor_point = P
    a.update()
    g.segurar(0.8)
    mostrar_app(S, tab, ["endoscopia"])
    b = g.botao_do_app(tab, "endoscopia.abrir")
    g.diz(L("Botão Endoscopia.", "The Endoscopy button.", "Botón Endoscopia."))
    if b is not None:
        g.clicar_widget(b, 0.8)
    tab.set_layout(1, 2)
    esperar(S.app, 0.4)
    for vp in tab.viewports:
        if not vp.frames:
            tab._activate(vp)
            tab.load_series_into(vp, a.series_uid)
            esperar(S.app, 0.3)
            try:
                tab.set_mpr_orientation(vp, "coronal")
            except Exception:  # noqa: BLE001
                pass
    tab._activate(tab.viewports[0])
    a = tab.viewports[0]
    a.cursor_point = P
    d = abrir_endoscopia(tab)
    d.resize(640, 700)
    esperar(S.app, 0.3)
    d._pos_no_video = (S.w.width() - 700, 70)
    g.janelas = [d]
    g.diz(L("A câmera nasce ali, olhando para o lado mais livre. W/S anda, A/D vira, arrastar olha em volta.",
            "The camera starts there, looking toward the most open side. W/S moves, A/D turns, dragging looks around.",
            "La cámara nace allí, mirando hacia el lado más libre. W/S avanza, A/D gira, arrastrar mira alrededor."), 3.0)
    g.diz(L("Piloto (espaço): segue a luz sozinho, pelo meio. Os quadros 2D acompanham a câmera.",
            "Autopilot (space): it follows the lumen by itself, through the middle. The 2D viewports follow.",
            "Piloto (espacio): sigue la luz solo, por el medio. Los cuadros 2D siguen a la cámara."))
    from ipe.imaging import endoscopia as EN
    for i in range(int(9 * QPS)):
        q = d.renderizar(rapido=True)
        if not EN.piloto(d.cam, q, d.g, float(d.limiar.value()), d.modo, anda_mm=0.7):
            break
        d.atualizar(rapido=True)
        if i % 3 == 0:
            d.sincronizar()
        esperar(S.app, 0.003)
        g.quadro()
    g.poster = g.n - 20
    d.atualizar()
    g.diz(L("Também nas vias aéreas, nos seios da face e dentro de um vaso com contraste.",
            "Also in the airways, the sinuses and inside a contrast-filled vessel.",
            "También en las vías aéreas, los senos paranasales y dentro de un vaso con contraste."), 2.6)
    d.close()
    g.janelas = []
    return g.salvar(poster=g.poster)


CLIPES = {"video": clipe_video, "emenda": clipe_emenda, "protocolos": clipe_protocolos, "perfusao": clipe_perfusao,
          "osso": clipe_osso, "anotacao": clipe_anotacao, "fluxo": clipe_fluxo, "ecg": clipe_ecg, "dti": clipe_dti,
          "endoscopia": clipe_endoscopia}


# ====================================================================================== tutorial (todos juntos)
def cartao(texto_grande: str, texto_pequeno: str, caminho: Path, W=LARGURA, H=ALTURA) -> None:
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (W, H), (20, 32, 24))
    dr = ImageDraw.Draw(im)
    fontes = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    fb = ImageFont.truetype(fontes[0], 54)
    fs = ImageFont.truetype(fontes[1], 30)
    dr.rectangle([0, H - 12, W, H], fill=(46, 125, 50))
    lb = dr.textbbox((0, 0), texto_grande, font=fb)
    dr.text(((W - (lb[2] - lb[0])) / 2, H / 2 - 70), texto_grande, font=fb, fill=(255, 255, 255))
    import textwrap
    linhas = textwrap.wrap(texto_pequeno, 60)
    y = H / 2 + 10
    for ln in linhas:
        b = dr.textbbox((0, 0), ln, font=fs)
        dr.text(((W - (b[2] - b[0])) / 2, y), ln, font=fs, fill=(205, 225, 210))
        y += 42
    im.save(caminho)


def tutorial(lingua: str) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="tut183_"))
    abertura = L(f"Ipê {VERSAO} — o que há de novo", f"Ipê {VERSAO} — what's new", f"Ipê {VERSAO} — qué hay de nuevo")
    sub = L("Dez ferramentas novas: vídeo, emenda, protocolos, perfusão, osso, anotação para IA, fluxo, ECG, DTI e "
            "endoscopia virtual.",
            "Ten new tools: video, stitching, protocols, perfusion, bone removal, annotation for AI, flow, ECG, DTI "
            "and virtual endoscopy.",
            "Diez herramientas nuevas: vídeo, unión, protocolos, perfusión, hueso, anotación para IA, flujo, ECG, DTI "
            "y endoscopia virtual.")
    fim = L("Baixe em filipebarra.github.io/ipe — gratuito e de código aberto.",
            "Download at filipebarra.github.io/ipe — free and open source.",
            "Descárguelo en filipebarra.github.io/ipe — gratuito y de código abierto.")
    partes = []

    def de_imagem(png: Path, s: float) -> Path:
        out = tmp / (png.stem + ".mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", str(s), "-framerate", str(QPS), "-i",
                        str(png), "-vf", f"scale={LARGURA}:{ALTURA},format=yuv420p", "-c:v", "libx264", "-preset",
                        "veryfast", "-crf", "24", "-r", str(QPS), "-an", str(out)], check=True)
        return out
    cartao(abertura[lingua], sub[lingua], tmp / "00_abertura.png")
    partes.append(de_imagem(tmp / "00_abertura.png", 4.0))
    for i, nome in enumerate(CLIPES, 1):
        clipe = RAIZ / "site" / "media" / "clipes" / lingua / f"n183_{nome}.mp4"
        if not clipe.exists():
            print("falta", clipe)
            continue
        cartao(f"{i}. {TITULOS[nome][lingua]}", "", tmp / f"{i:02d}_cartao.png")
        partes.append(de_imagem(tmp / f"{i:02d}_cartao.png", 1.6))
        partes.append(clipe)
    cartao("Ipê", fim[lingua], tmp / "99_fim.png")
    partes.append(de_imagem(tmp / "99_fim.png", 3.5))
    lista = tmp / "lista.txt"
    lista.write_text("".join(f"file '{p}'\n" for p in partes))
    dest = RAIZ / "site" / "media" / "tutoriais"
    dest.mkdir(parents=True, exist_ok=True)
    mp4 = dest / f"n183-{lingua}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-vf",
                    f"scale={LARGURA}:{ALTURA},fps={QPS},format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "26", "-movflags", "+faststart", "-an", str(mp4)], check=True)
    shutil.copy(tmp / "00_abertura.png", tmp / "poster.png")
    from PIL import Image
    Image.open(tmp / "00_abertura.png").convert("RGB").save(dest / f"n183-{lingua}.jpg", quality=85)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(mp4)], capture_output=True, text=True).stdout.strip() or 0)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"  {mp4.relative_to(RAIZ)}  {dur:.1f} s  {mp4.stat().st_size / 1e6:.1f} MB")
    return mp4


def main() -> None:
    if sys.argv[1] == "tutorial":
        tutorial(sys.argv[2])
        return
    lingua = sys.argv[1]
    nomes = sys.argv[2:] or list(CLIPES)
    if len(nomes) > 1:                 # cada clipe num processo
        for n in nomes:
            subprocess.run([sys.executable, __file__, lingua, n], check=False)
        return
    import fantomas_183 as F
    pasta = Path(tempfile.mkdtemp(prefix="exemplos183_"))
    exames_de_exemplo(pasta / "exemplos")
    F.gravar_todos(pasta / "fantomas")
    S = Sessao(lingua, pasta)
    S.lingua = lingua
    for n in nomes:
        CLIPES[n](S, lingua)
    S.w.close()


if __name__ == "__main__":
    main()
