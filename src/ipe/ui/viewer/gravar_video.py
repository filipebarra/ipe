"""Gravar vídeo do quadro (0.100.183).

Pedido dele (10/12/2026), depois de ver o Inobitec: gravar em vídeo o que o quadro mostra — a rolagem dos cortes
(e do MPR, que também é uma série de cortes), as fases (dinâmica, 4D), o giro do 3D, ou a tela ao vivo enquanto
ele mexe (janela, MPR oblíquo, 3D). Serve para aula, para o curso com casos e para divulgar.

- O vídeo é o quadro **como está na tela** (`imagem_da_tela`): imagem, medidas e as anotações do nível de saída —
  com "Ocultar" ligado, o paciente não aparece. Sem a moldura amarela e o ícone do mouse.
- **MP4** pelo Qt Multimedia (o FFmpeg que já vem com o PySide6; nada para instalar). Onde o H.264 não existir,
  o Qt usa o MPEG-4 — os dois abrem no Windows, no macOS, no celular e no LinkedIn.
- Ou **imagens PNG** numa pasta (uma por quadro), para montar em outro programa.
- O tamanho do vídeo é fixo (o do primeiro quadro, com lados pares e no máximo 1920 px); cada quadro é encaixado
  nele com faixa preta, sem esticar.
"""
from __future__ import annotations

import logging
import time
from collections import deque
from pathlib import Path

from PySide6.QtCore import QEventLoop, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressDialog,
                               QPushButton, QRadioButton, QSpinBox, QVBoxLayout, QWidget)

log = logging.getLogger(__name__)

LADO_MAX = 1920
MODOS = (("serie", "Rolar os cortes (ou as imagens) da série"),
         ("fases", "Passar as fases (dinâmica, 4D, multifase)"),
         ("giro3d", "Giro do 3D (uma volta)"),
         ("ao_vivo", "Gravar o quadro ao vivo, enquanto eu mexo"))


# ---------------------------------------------------------------------------------------------- tamanho
def tamanho_do_video(w: int, h: int, lado_max: int = LADO_MAX) -> tuple[int, int]:
    """Lados pares (o codificador exige) e no máximo `lado_max` px, mantendo a proporção."""
    w, h = max(2, int(w)), max(2, int(h))
    k = min(1.0, lado_max / max(w, h))
    w, h = int(round(w * k)), int(round(h * k))
    return max(2, w - w % 2), max(2, h - h % 2)


def encaixar(img: QImage, w: int, h: int) -> QImage:
    """O quadro no tamanho do vídeo: proporção mantida, faixa preta no que sobra."""
    if img.width() == w and img.height() == h and img.format() == QImage.Format_RGB32:
        return img
    out = QImage(w, h, QImage.Format_RGB32)
    out.fill(QColor(0, 0, 0))
    s = img.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    p = QPainter(out)
    try:
        p.drawImage((w - s.width()) // 2, (h - s.height()) // 2, s)
    finally:
        p.end()
    return out


# ---------------------------------------------------------------------------------------------- saídas
class SaidaPNG:
    """Uma imagem por quadro numa pasta (quadro_0001.png…)."""

    def __init__(self, pasta: str | Path, fps: int, w: int, h: int):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.w, self.h, self.n = w, h, 0
        self.erro = ""

    def adicionar(self, img: QImage) -> None:
        self.n += 1
        encaixar(img, self.w, self.h).save(str(self.pasta / f"quadro_{self.n:04d}.png"))

    def fechar(self) -> bool:
        return self.n > 0


class SaidaMP4:
    """MP4 pelo Qt Multimedia: os quadros entram numa fila e vão para o codificador quando ele está pronto."""

    def __init__(self, caminho: str | Path, fps: int, w: int, h: int):
        from PySide6.QtMultimedia import (QMediaCaptureSession, QMediaFormat, QMediaRecorder, QVideoFrameInput)
        self.caminho = str(caminho)
        self.fps, self.w, self.h = max(1, int(fps)), w, h
        self.n = 0
        self.erro = ""
        self._fila: deque[QImage] = deque()
        self._pronto = False
        self._parado = False
        self.sessao = QMediaCaptureSession()
        self.entrada = QVideoFrameInput()
        self.sessao.setVideoFrameInput(self.entrada)
        self.rec = QMediaRecorder()
        self.sessao.setRecorder(self.rec)
        fmt = QMediaFormat(QMediaFormat.MPEG4)
        suportados = fmt.supportedVideoCodecs(QMediaFormat.Encode)
        if QMediaFormat.VideoCodec.H264 in suportados:
            fmt.setVideoCodec(QMediaFormat.VideoCodec.H264)
        self.rec.setMediaFormat(fmt)
        self.rec.setQuality(QMediaRecorder.VeryHighQuality)
        self.rec.setVideoFrameRate(float(self.fps))
        self.rec.setVideoResolution(QSize(w, h))
        self.rec.setOutputLocation(QUrl.fromLocalFile(self.caminho))
        self.rec.errorOccurred.connect(self._deu_erro)
        self.rec.recorderStateChanged.connect(self._estado)
        self.entrada.readyToSendVideoFrame.connect(self._pode_mandar)
        self.rec.record()

    def _deu_erro(self, _e, texto: str) -> None:
        self.erro = texto or "erro no codificador de vídeo"
        log.warning("vídeo: %s", self.erro)

    def _estado(self, st) -> None:
        from PySide6.QtMultimedia import QMediaRecorder
        if st == QMediaRecorder.StoppedState:
            self._parado = True

    def _pode_mandar(self) -> None:
        self._pronto = True
        self._mandar()

    def _mandar(self) -> None:
        from PySide6.QtMultimedia import QVideoFrame
        while self._fila and self._pronto:
            img = self._fila[0]
            fr = QVideoFrame(img)
            us = 1_000_000 // self.fps
            fr.setStartTime(self.n * us)
            fr.setEndTime((self.n + 1) * us)
            if hasattr(fr, "setStreamFrameRate"):
                fr.setStreamFrameRate(float(self.fps))
            if not self.entrada.sendVideoFrame(fr):
                self._pronto = False          # o codificador avisa de novo (readyToSendVideoFrame)
                return
            self._fila.popleft()
            self.n += 1

    def adicionar(self, img: QImage) -> None:
        self._fila.append(encaixar(img, self.w, self.h))
        self._mandar()
        if len(self._fila) > 8:               # não deixar a fila crescer: espera o codificador
            self._esperar(lambda: len(self._fila) <= 2, 10.0)

    def _esperar(self, ok, segundos: float) -> bool:
        fim = time.monotonic() + segundos
        while not ok() and not self.erro and time.monotonic() < fim:
            QApplication.processEvents(QEventLoop.AllEvents, 50)
            self._mandar()
        return ok()

    def fechar(self) -> bool:
        self._esperar(lambda: not self._fila, 60.0)
        self.rec.stop()
        self._esperar(lambda: self._parado, 60.0)
        return not self.erro and self.n > 0 and Path(self.caminho).exists()


def abrir_saida(caminho: str, fps: int, w: int, h: int):
    if caminho.lower().endswith(".mp4"):
        return SaidaMP4(caminho, fps, w, h)
    return SaidaPNG(caminho, fps, w, h)


# ---------------------------------------------------------------------------------------------- quadros
def escala_do_video(vp, lado_max: int = LADO_MAX) -> float:
    """Escala da cópia do quadro para o vídeo: a da cópia em boa resolução, limitada a `lado_max`."""
    w, h = max(1, vp.width()), max(1, vp.height())
    try:
        k = float(vp.escala_da_copia())
    except Exception:  # noqa: BLE001
        k = 1.0
    return max(0.5, min(k, lado_max / max(w, h)))


def modos_possiveis(vp) -> dict[str, bool]:
    v3 = getattr(vp, "render3d", None)
    fases = bool(getattr(vp, "phases", None)) or (hasattr(vp, "is_4d") and vp.is_4d())
    return {"serie": v3 is None and len(getattr(vp, "frames", []) or []) > 1,
            "fases": v3 is None and fases,
            "giro3d": v3 is not None,
            "ao_vivo": bool(getattr(vp, "frames", None))}


def quadros(vp, modo: str, *, inicio: int = 0, fim: int | None = None, ida_e_volta: bool = False,
            voltas: int = 1, passos_giro: int = 72, escala: float | None = None):
    """Gera as QImage do vídeo e devolve o quadro ao que era no fim. `voltas` repete a sequência."""
    k = escala_do_video(vp) if escala is None else escala
    if modo == "serie":
        n = len(vp.frames)
        fim = n if fim is None else max(inicio + 1, min(n, fim))
        idx0 = vp.index
        ordem = list(range(inicio, fim))
        if ida_e_volta and len(ordem) > 2:
            ordem = ordem + ordem[-2:0:-1]
        try:
            for _ in range(max(1, voltas)):
                for i in ordem:
                    vp.set_index_silently(i)
                    yield vp.imagem_da_tela(k)
        finally:
            vp.set_index_silently(idx0)
    elif modo == "fases":
        if getattr(vp, "phases", None):
            p0, n = vp.phase, len(vp.phases)
            try:
                for _ in range(max(1, voltas)):
                    for p in range(n):
                        vp.set_phase(p)
                        yield vp.imagem_da_tela(k)
            finally:
                vp.set_phase(p0)
        else:                                   # 4D cardíaco: as fases do corte atual
            _c, f0 = vp.cardiac_where()
            n = vp.cardiac.n_phases
            try:
                for _ in range(max(1, voltas)):
                    for p in range(n):
                        vp.set_cardiac_phase(p, wrap=False)
                        yield vp.imagem_da_tela(k)
            finally:
                vp.set_cardiac_phase(f0, wrap=False)
    elif modo == "giro3d":
        v3 = vp.render3d
        az0, fast0 = v3.az, v3.fast
        try:
            for _ in range(max(1, voltas)):
                for s in range(passos_giro):
                    v3.az = (az0 + 360.0 * s / passos_giro) % 360
                    v3.fast = False
                    v3._cine_guarda.clear() if hasattr(v3, "_cine_guarda") else None
                    vp._qimage_key = None
                    vp._load_current()
                    yield vp.imagem_da_tela(k)
        finally:
            v3.az, v3.fast = az0, fast0
            v3.refresh(fast=False)
    else:
        raise ValueError(modo)


def total_de_quadros(vp, modo: str, *, inicio=0, fim=None, ida_e_volta=False, voltas=1, passos_giro=72) -> int:
    if modo == "serie":
        n = len(vp.frames)
        fim = n if fim is None else max(inicio + 1, min(n, fim))
        m = fim - inicio
        if ida_e_volta and m > 2:
            m += m - 2
        return m * max(1, voltas)
    if modo == "fases":
        n = len(vp.phases) if getattr(vp, "phases", None) else vp.cardiac.n_phases
        return n * max(1, voltas)
    if modo == "giro3d":
        return passos_giro * max(1, voltas)
    return 0


def gravar(vp, caminho: str, modo: str, fps: int = 10, progresso=None, **kw) -> tuple[bool, int, str]:
    """Grava o vídeo (ou a pasta de PNG). Devolve (ok, quadros, erro). `progresso(k, n) -> bool` (False cancela)."""
    n = total_de_quadros(vp, modo, **{c: v for c, v in kw.items() if c != "escala"})
    saida = None
    k = 0
    try:
        for img in quadros(vp, modo, **kw):
            if saida is None:
                w, h = tamanho_do_video(img.width(), img.height())
                saida = abrir_saida(caminho, fps, w, h)
            saida.adicionar(img)
            k += 1
            if progresso is not None and progresso(k, n) is False:
                break
            if getattr(saida, "erro", ""):
                break
    except Exception as e:  # noqa: BLE001
        log.exception("gravar vídeo")
        return False, k, str(e)
    if saida is None:
        return False, 0, "nada para gravar"
    ok = saida.fechar()
    return ok, k, getattr(saida, "erro", "")


# ---------------------------------------------------------------------------------------------- ao vivo
class GravacaoAoVivo(QWidget):
    """Grava o quadro na velocidade escolhida até ele clicar em Parar (uma barrinha por cima do quadro)."""

    def __init__(self, vp, caminho: str, fps: int = 15, ao_terminar=None, limite_s: int = 600):
        super().__init__(vp.window(), Qt.Tool | Qt.WindowStaysOnTopHint)
        self.vp, self.caminho, self.fps = vp, caminho, max(1, int(fps))
        self.ao_terminar = ao_terminar
        self.limite_s = limite_s
        self.saida = None
        self.k = escala_do_video(vp)
        self.t0 = time.monotonic()
        self.setWindowTitle("Gravando vídeo")
        lay = QHBoxLayout(self)
        self.lbl = QLabel("● Gravando 0:00")
        self.lbl.setStyleSheet("color:#e33; font-weight:bold")
        lay.addWidget(self.lbl)
        b = QPushButton("Parar e salvar")
        b.clicked.connect(self.parar)
        lay.addWidget(b)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._quadro)
        self.timer.start(int(1000 / self.fps))
        self.move(vp.mapToGlobal(vp.rect().topLeft()) + vp.rect().topLeft())
        self.show()

    def _quadro(self) -> None:
        if not self.vp.frames:
            return
        img = self.vp.imagem_da_tela(self.k)
        if self.saida is None:
            w, h = tamanho_do_video(img.width(), img.height())
            self.saida = abrir_saida(self.caminho, self.fps, w, h)
        self.saida.adicionar(img)
        s = int(time.monotonic() - self.t0)
        self.lbl.setText(f"● Gravando {s // 60}:{s % 60:02d}")
        if s >= self.limite_s:
            self.parar()

    def parar(self) -> None:
        if not self.timer.isActive():
            return
        self.timer.stop()
        ok, n, erro = False, 0, "nada gravado"
        if self.saida is not None:
            ok = self.saida.fechar()
            n = self.saida.n
            erro = getattr(self.saida, "erro", "")
        self.close()
        if self.ao_terminar is not None:
            self.ao_terminar(ok, n, erro)


# ---------------------------------------------------------------------------------------------- janela
class GravarVideoDialog(QDialog):
    def __init__(self, vp, settings=None, parent=None):
        super().__init__(parent)
        self.vp, self.settings = vp, settings
        self.setWindowTitle("Gravar vídeo do quadro")
        lay = QVBoxLayout(self)
        poss = modos_possiveis(vp)
        self.radios = {}
        primeiro = None
        for chave, rot in MODOS:
            r = QRadioButton(rot)
            r.setEnabled(poss.get(chave, False))
            self.radios[chave] = r
            lay.addWidget(r)
            if primeiro is None and r.isEnabled():
                primeiro = r
        if primeiro is not None:
            primeiro.setChecked(True)
        form = QFormLayout()
        n = max(1, len(getattr(vp, "frames", []) or []))
        self.de = QSpinBox()
        self.de.setRange(1, n)
        self.de.setValue(1)
        self.ate = QSpinBox()
        self.ate.setRange(1, n)
        self.ate.setValue(n)
        faixa = QHBoxLayout()
        faixa.addWidget(self.de)
        faixa.addWidget(QLabel("até"))
        faixa.addWidget(self.ate)
        b_aqui = QPushButton("começar no corte atual")
        b_aqui.clicked.connect(lambda: self.de.setValue(vp.index + 1))
        faixa.addWidget(b_aqui)
        form.addRow("Cortes:", faixa)
        self.ida = QCheckBox("Ida e volta")
        form.addRow("", self.ida)
        self.fps = QSpinBox()
        self.fps.setRange(1, 60)
        self.fps.setValue(int(settings.get("video.fps", 10)) if settings is not None else 10)
        self.fps.setSuffix(" quadros/s")
        form.addRow("Velocidade:", self.fps)
        self.voltas = QSpinBox()
        self.voltas.setRange(1, 20)
        self.voltas.setValue(1)
        form.addRow("Repetir:", self.voltas)
        self.formato = QComboBox()
        self.formato.addItem("Vídeo MP4", "mp4")
        self.formato.addItem("Imagens PNG numa pasta", "png")
        form.addRow("Formato:", self.formato)
        cam = QHBoxLayout()
        self.caminho = QLineEdit()
        b = QPushButton("Escolher…")
        b.clicked.connect(self._escolher)
        cam.addWidget(self.caminho, 1)
        cam.addWidget(b)
        form.addRow("Salvar em:", cam)
        lay.addLayout(form)
        dica = QLabel("O vídeo mostra o quadro como está na tela, com as medidas e as anotações; com "
                      "<b>Ocultar</b> ligado, os dados do paciente não aparecem.")
        dica.setWordWrap(True)
        dica.setStyleSheet("color:#999")
        lay.addWidget(dica)
        bb = QDialogButtonBox()
        self.b_ok = bb.addButton("Gravar", QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Cancel)
        bb.accepted.connect(self._validar)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        for r in self.radios.values():
            r.toggled.connect(self._ajustar)
        self.formato.currentIndexChanged.connect(self._sugerir)
        self._ajustar()
        self._sugerir()

    def modo(self) -> str:
        return next((c for c, r in self.radios.items() if r.isChecked()), "serie")

    def _ajustar(self) -> None:
        m = self.modo()
        for w in (self.de, self.ate, self.ida):
            w.setEnabled(m == "serie")
        self.voltas.setEnabled(m != "ao_vivo")

    def _sugerir(self) -> None:
        pasta = Path(self.settings.get("video.pasta", str(Path.home())) if self.settings is not None
                     else str(Path.home()))
        nome = time.strftime("ipe_%Y%m%d_%H%M%S")
        self.caminho.setText(str(pasta / (nome + (".mp4" if self.formato.currentData() == "mp4" else ""))))

    def _escolher(self) -> None:
        if self.formato.currentData() == "mp4":
            p, _ = QFileDialog.getSaveFileName(self, "Salvar vídeo", self.caminho.text(), "Vídeo MP4 (*.mp4)")
            if p and not p.lower().endswith(".mp4"):
                p += ".mp4"
        else:
            p = QFileDialog.getExistingDirectory(self, "Pasta para as imagens", str(Path(self.caminho.text()).parent))
        if p:
            self.caminho.setText(p)

    def _validar(self) -> None:
        if not self.caminho.text().strip():
            return
        if self.settings is not None:
            self.settings.set("video.fps", self.fps.value())
            self.settings.set("video.pasta", str(Path(self.caminho.text()).parent))
        self.accept()


def gravar_video_do_quadro(tab, vp) -> None:
    """O botão: pergunta como gravar e grava (ou abre a barrinha do ao vivo)."""
    if vp is None or not vp.frames:
        tab.status_message.emit("Nada para gravar: clique num quadro com imagem.")
        return
    try:
        import PySide6.QtMultimedia  # noqa: F401
    except ImportError:
        QMessageBox.warning(tab, "Gravar vídeo", "Este computador não tem o Qt Multimedia; grave em imagens PNG.")
    dlg = GravarVideoDialog(vp, getattr(tab, "settings", None), tab)
    if dlg.exec() != QDialog.Accepted:
        return
    caminho, modo, fps = dlg.caminho.text().strip(), dlg.modo(), dlg.fps.value()

    def fim(ok: bool, n: int, erro: str) -> None:
        if ok:
            tab.status_message.emit(f"Vídeo salvo: {caminho} ({n} quadros).")
        else:
            QMessageBox.warning(tab, "Gravar vídeo", "Não consegui gravar o vídeo" + (f": {erro}" if erro else "."))

    if modo == "ao_vivo":
        tab._gravacao_ao_vivo = GravacaoAoVivo(vp, caminho, fps, fim)
        return
    kw = {"voltas": dlg.voltas.value()}
    if modo == "serie":
        kw.update(inicio=min(dlg.de.value(), dlg.ate.value()) - 1, fim=max(dlg.de.value(), dlg.ate.value()),
                  ida_e_volta=dlg.ida.isChecked())
    n = total_de_quadros(vp, modo, **kw)
    prog = QProgressDialog("Gravando o vídeo…", "Cancelar", 0, n, tab)
    prog.setWindowTitle("Gravar vídeo")
    prog.setWindowModality(Qt.WindowModal)
    prog.setMinimumDuration(300)

    def andar(k: int, total: int) -> bool:
        prog.setValue(k)
        QApplication.processEvents()
        return not prog.wasCanceled()
    ok, k, erro = gravar(vp, caminho, modo, fps, andar, **kw)
    prog.close()
    fim(ok, k, erro)
