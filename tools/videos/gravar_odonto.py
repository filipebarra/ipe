r"""Clipes do site para a odontologia (0.100.175): gravados do próprio Ipê, sem janela (Qt offscreen).

Usa a CBCT sintética de `fantoma_cbct.py` (não é exame de ninguém) — ou, com `--exame PASTA`, uma CBCT
anonimizada sua; nesse caso os pontos clicados (canal, implante, dente) precisam ser ajustados.

Uso:  python tools/videos/gravar_odonto.py [--exame PASTA] en|pt|es [clipe ...]
      clipes: odonto, odonto_canal, odonto_fdi, odonto_mar, odonto_rx  (sem nomes: todos)
      (a CBCT sintética é refeita a cada vez; leva ~20 s)

Saída: site/media/clipes/<língua>/<clipe>.mp4 (janela de 1600×960 reduzida a 1280×768, 20 qps, H.264, sem som) e o pôster .jpg.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["IPE_SEM_GITHUB"] = "1"
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(Path(__file__).parent))
LARGURA, ALTURA, QPS = 1280, 768, 20
GRAV_L, GRAV_A = 1600, 960       # a janela é gravada maior (o botão do dente cabe na barra) e reduzida

import numpy as np  # noqa: E402

import fantoma_cbct as F  # noqa: E402


def esperar(app, s: float) -> None:
    fim = time.monotonic() + s
    while time.monotonic() < fim:
        app.processEvents()
        time.sleep(0.005)


class Gravador:
    def __init__(self, w, app, nome: str, lingua: str):
        self.w, self.app, self.nome, self.lingua = w, app, nome, lingua
        self.pasta = Path(tempfile.mkdtemp(prefix=f"clipe_{nome}_"))
        self.n = 0
        self.marca = None          # (QPoint no w, rótulo)
        self.menu = None           # (QMenu, QPoint)
        self.poster = 0

    def quadro(self) -> None:
        from PySide6.QtCore import QPoint, QRectF, Qt
        from PySide6.QtGui import QColor, QPainter, QPen
        img = self.w.grab().toImage()
        if self.menu is not None or self.marca is not None:
            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing)
            if self.menu is not None:
                m, pos = self.menu
                pm = m.grab()
                pos = QPoint(min(pos.x(), img.width() - pm.width() - 4), pos.y())
                p.drawPixmap(pos, pm)
            if self.marca is not None:
                c, fase = self.marca
                r = 9 + 7 * fase
                p.setPen(QPen(QColor(255, 200, 40, int(255 * (1 - 0.6 * fase))), 3))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r))
                p.setBrush(QColor(255, 200, 40))
                p.drawEllipse(QRectF(c.x() - 3, c.y() - 3, 6, 6))
            p.end()
        img.save(str(self.pasta / f"{self.n:05d}.png"))
        self.n += 1

    def segurar(self, s: float) -> None:
        for _ in range(max(1, int(round(s * QPS)))):
            esperar(self.app, 1.0 / QPS * 0.6)
            self.quadro()

    def clique(self, vp, P, s: float = 0.7) -> None:
        """Marca de clique no ponto P (mm do paciente) do quadro vp."""
        from PySide6.QtCore import QPointF
        u, v = ir_ao_ponto(vp, P)
        q = vp.image_to_widget(QPointF(u, v)).toPoint()
        c = vp.mapTo(self.w, q)
        k = max(1, int(s * QPS))
        for i in range(k):
            self.marca = (c, i / k)
            esperar(self.app, 0.01)
            self.quadro()
        self.marca = None

    def abrir_menu(self, tab, texto: str, s: float = 1.3, sub: str | None = None) -> None:
        """Mostra o menu do dente com o item `texto` em destaque (o menu é pintado sobre a tela)."""
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QToolButton
        from ipe.ui.qt_i18n import mesmo
        btn = next(b for b in tab.findChildren(QToolButton)
                   if b.defaultAction() is not None and b.defaultAction().data() == "odonto.menu")
        m = btn.menu()
        pos = btn.mapTo(self.w, QPoint(0, btn.height()))
        m.popup(btn.mapToGlobal(QPoint(0, btn.height())))
        esperar(self.app, 0.1)
        alvo = m
        if sub:
            a_sub = next(a for a in m.actions() if a.menu() is not None and mesmo(a.text(), sub))
            m.setActiveAction(a_sub)
            self.menu = (m, pos)
            self.segurar(0.5)
            alvo = a_sub.menu()
            geo = m.actionGeometry(a_sub)
            alvo.popup(m.mapToGlobal(geo.topRight()))
            esperar(self.app, 0.1)
        a = next(a for a in alvo.actions() if mesmo(a.text().replace("&", ""), texto))
        alvo.setActiveAction(a)
        esperar(self.app, 0.05)
        if sub:
            # os dois menus: o principal e o submenu ao lado
            from PySide6.QtGui import QPainter, QPixmap
            pm1, pm2 = m.grab(), alvo.grab()
            geo = m.actionGeometry(a_sub)
            junto = QPixmap(pm1.width() + pm2.width(), max(pm1.height(), geo.top() + pm2.height()))
            junto.fill(Qt_transparent())
            p = QPainter(junto)
            p.drawPixmap(0, 0, pm1)
            p.drawPixmap(pm1.width(), geo.top(), pm2)
            p.end()

            class _M:
                def grab(self_):
                    return junto
            self.menu = (_M(), pos)
        else:
            self.menu = (m, pos)
        self.segurar(s)
        self.menu = None
        if sub:
            alvo.hide()
        m.hide()
        esperar(self.app, 0.1)

    def salvar(self, poster: int | None = None) -> Path:
        dest = RAIZ / "site" / "media" / "clipes" / self.lingua
        dest.mkdir(parents=True, exist_ok=True)
        mp4 = dest / f"{self.nome}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(QPS), "-i", str(self.pasta / "%05d.png"),
                        "-vf", f"scale={LARGURA}:{ALTURA}:flags=lanczos,format=yuv420p", "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "27", "-movflags", "+faststart", "-an", str(mp4)], check=True)
        i = self.n - 1 if poster is None else max(0, min(self.n - 1, poster))
        from PIL import Image
        Image.open(self.pasta / f"{i:05d}.png").convert("RGB").resize((LARGURA, ALTURA), Image.LANCZOS).save(
            dest / f"{self.nome}.jpg", quality=82)
        shutil.rmtree(self.pasta, ignore_errors=True)
        print(f"  {mp4.relative_to(RAIZ)}  {self.n / QPS:.1f} s  {mp4.stat().st_size / 1e6:.2f} MB")
        return mp4


def ir_ao_ponto(vp, P) -> tuple[float, float]:
    """Leva o quadro ao corte que passa por P e devolve o pixel (u, v) de P — também na panorâmica e nos
    cortes transversais da arcada, que não são planos comuns."""
    from ipe.imaging.dental import CortesTransversais, PanoramicaArcada
    P = np.asarray(P, float)
    pl = getattr(vp, "mpr_plane", None)
    if isinstance(pl, CortesTransversais):
        idx = int(np.argmin([abs(pl.projetar(i, P)[2]) for i in range(pl.n)]))
        if idx != vp.index:
            vp.go_to(idx)
        u, v, _ = pl.projetar(idx, P)
        return u, v
    if isinstance(pl, PanoramicaArcada):
        u, v, d = pl.projetar(P)
        idx = int(max(0, min(pl.n - 1, round(pl.DEPTH + d))))
        if idx != vp.index:
            vp.go_to(idx)
        return u, v
    vp.go_to_point(P)
    u, v, _d = vp.patient_to_pixel(P)
    return u, v


def Qt_transparent():
    from PySide6.QtCore import Qt
    return Qt.transparent


class Sessao:
    def __init__(self, lingua: str, exames: Path):
        home = Path(tempfile.mkdtemp(prefix="ipe_videos_"))
        os.environ["DICOMVIEWER_HOME"] = str(home)
        from ipe.core import i18n
        i18n.load({"pt": "pt-BR"}.get(lingua, lingua))
        from ipe.ui import qt_i18n
        qt_i18n.install()
        from PySide6.QtWidgets import QApplication, QMessageBox
        self.app = QApplication.instance() or QApplication(sys.argv)
        # nada de caixa de diálogo parando a gravação
        QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
        from ipe.auth import session as S
        S.set_current(S.UserSession())
        from ipe.core.config import Settings, get_paths
        from ipe.db.repository import Repository
        from ipe.db.session import Database
        from ipe.importer.scanner import Importer
        from ipe.importer.thumbnails import generate_thumbnails
        self.paths = get_paths()
        self.db = Database(self.paths.database)
        self.repo = Repository(self.db)
        self.settings = Settings(self.paths.settings_file)
        r = Importer(self.db, self.paths.storage).import_paths([exames])
        generate_thumbnails(self.repo, r.new_series)
        from ipe.ui.main_window import MainWindow
        self.w = MainWindow(self.paths, self.settings, repo=self.repo, db=self.db)
        self.w.resize(GRAV_L, GRAV_A)
        self.w.show()
        esperar(self.app, 1.0)

    def abrir(self):
        while self.w.tabs.count() > 1:
            self.w._close_tab(self.w.tabs.count() - 1)
            esperar(self.app, 0.2)
        rows = self.repo.search_studies(limit=100)
        uid = next((r.study_uid for r in rows if r.patient_id == "EXODONTO1"), rows[0].study_uid)
        self.w.open_study(uid)
        esperar(self.app, 1.5)
        tab = self.w.tabs.currentWidget()
        tab.set_layout(1, 1)
        esperar(self.app, 0.3)
        a = tab.viewports[0]
        tab._activate(a)
        a.go_to_point(np.array([0.0, 0.0, 26.0]))
        a.set_window(3200, 700)
        esperar(self.app, 0.4)
        return tab, a


# ------------------------------------------------------------------ pontos do fantoma
def ponto_do_dente(num: int, z: float) -> np.ndarray:
    th, _ = F._thetas_dos_dentes()
    x, y = F.arco(th[F.FDI_INF.index(num)])
    return np.array([x, y, z])


def ponto_do_canal(lado: int, theta: float = 1.25) -> np.ndarray:
    x, y = F.arco(lado * theta)
    return np.array([x, y, 9.5 + 3.0 * (theta - 0.75)])


def rolar(g, vp, de: int, ate: int, s: float) -> None:
    k = max(2, int(s * QPS))
    for i in range(k):
        vp.go_to(int(round(de + (ate - de) * i / (k - 1))))
        esperar(g.app, 0.005)
        g.quadro()


# ------------------------------------------------------------------ clipes
def clipe_odonto(S, lingua):
    """Principal: CBCT → arcada detectada sozinha → panorâmica e cortes transversais, rolando pela arcada."""
    tab, a = S.abrir()
    g = Gravador(S.w, S.app, "odonto", lingua)
    g.segurar(0.8)
    rolar(g, a, a.index, a.index + 6, 0.5)
    g.abrir_menu(tab, "Arcada: detectar sozinha (no corte axial ativo)")
    tab.arcada_automatica()
    esperar(S.app, 0.8)
    pan, cts = a._arcada_alvos
    for v in (pan, cts):
        v.set_window(3200, 700)
    g.segurar(1.0)
    i0 = cts.index
    rolar(g, cts, i0, max(0, i0 - 40), 1.4)
    g.poster = g.n
    rolar(g, cts, max(0, i0 - 40), min(len(cts.frames) - 1, i0 + 40), 2.2)
    g.segurar(0.6)
    return g.salvar(poster=g.poster)


def _com_arcada(S):
    """Arcada traçada pelos pontos (como com a ferramenta Arcada), simétrica: no fantoma, a detecção automática
    pega o ramo de um lado só e desloca a linha média."""
    tab, a = S.abrir()
    th = np.linspace(-1.75, 1.75, 9)
    x, y = F.arco(th)
    a.go_to_point(np.array([0.0, 0.0, 40.0]))
    tab.create_arch(a, np.stack([x, y, np.full_like(x, 40.0)], 1), extras={"pan_altura": 84})
    esperar(S.app, 0.8)
    pan, cts = a._arcada_alvos
    for v in (pan, cts):
        v.set_window(3200, 700)
    return tab, a, pan, cts


def clipe_canal(S, lingua):
    """Canal em 1 clique (lado direito), implante na falta do 45 e o planejamento no 3D."""
    tab, a, pan, cts = _com_arcada(S)
    g = Gravador(S.w, S.app, "odonto_canal", lingua)
    for lado in (-1,):
        P = ponto_do_canal(lado, 1.0)
        ir_ao_ponto(cts, P)
        esperar(S.app, 0.2)
        if True:
            g.segurar(0.5)
            g.abrir_menu(tab, tab.tool_actions["canal1"].text().replace("&", ""))
        g.clique(cts, P)
        tab.canal_automatico(cts, P)
        esperar(S.app, 0.4)
        g.segurar(0.9)
    # implante no espaço do 45 (sem dente): Ø4,0 × 10 mm
    tab._impl_dim = (4.0, 10.0)
    topo = ponto_do_dente(F.FALTA, 31.0)
    ir_ao_ponto(cts, topo)
    esperar(S.app, 0.2)
    g.segurar(0.5)
    g.clique(cts, topo)
    tab.colocar_implante(cts, topo, None)
    esperar(S.app, 0.4)
    g.segurar(1.2)
    tab.planejamento_no_3d()
    esperar(S.app, 2.0)
    g.segurar(0.8)
    v3 = next((v for v in tab._shown() if getattr(v, "render3d", None) is not None), None)
    r3 = getattr(v3, "render3d", None) if v3 is not None else None
    if r3 is not None:
        tab.toggle_maximize(v3)
        esperar(S.app, 0.3)
        r3.zoom_by(5)
        r3.set_view(-30.0, 20.0)
        esperar(S.app, 0.8)
    g.poster = g.n
    n = int(3.0 * QPS)
    for i in range(n):
        if r3 is not None:
            r3.set_view(-30.0 + 90.0 * i / (n - 1), 20.0)
        esperar(S.app, 0.01)
        g.quadro()
    g.segurar(0.5)
    return g.salvar(poster=g.poster)


def clipe_fdi(S, lingua):
    """Numerar os dentes (FDI) com um clique no 17; depois "ir ao dente" 26."""
    tab, a, pan, cts = _com_arcada(S)
    g = Gravador(S.w, S.app, "odonto_fdi", lingua)
    P = ponto_do_dente(47, 54.0)                       # o 17 fica acima do 47 (espelho do fantoma)
    ir_ao_ponto(pan, P)
    g.segurar(0.6)
    g.abrir_menu(tab, "Numerar os dentes (FDI): clique num dente da panorâmica…")
    tab.numerar_dentes("17")
    g.clique(pan, P)
    tab.regiao_clicada(pan, P)
    esperar(S.app, 0.4)
    g.poster = g.n
    g.segurar(1.6)
    g.abrir_menu(tab, "Ir ao dente (número FDI)…")
    tab.ir_ao_dente("26")
    esperar(S.app, 0.3)
    g.segurar(1.8)
    return g.salvar(poster=g.poster)


def clipe_mar(S, lingua):
    """Redução de artefato metálico: série nova, lado a lado com a original, no corte das coroas."""
    tab, a = S.abrir()
    P = np.array([0.0, 0.0, 36.0])
    a.go_to_point(P)
    a.set_window(2500, 500)
    g = Gravador(S.w, S.app, "odonto_mar", lingua)
    g.segurar(1.0)
    g.abrir_menu(tab, "Reduzir o artefato metálico (série nova)")
    orig = tab._source_series(a)
    s_uid = tab.reduzir_artefato_metalico()
    esperar(S.app, 0.5)
    tab.set_layout(1, 2)
    esperar(S.app, 0.3)
    v0, v1 = tab._shown()[:2]
    tab.load_series_into(v0, orig)
    tab.load_series_into(v1, s_uid)
    esperar(S.app, 0.6)
    for v in (v0, v1):
        v.go_to_point(P)
        v.set_window(2500, 500)
    esperar(S.app, 0.3)
    g.poster = g.n
    g.segurar(1.5)
    for z in np.linspace(36.0, 26.0, int(1.6 * QPS)):
        for v in (v0, v1):
            v.go_to_point(np.array([0.0, 0.0, z]))
        esperar(S.app, 0.005)
        g.quadro()
    g.segurar(1.0)
    return g.salvar(poster=g.poster)


def clipe_rx(S, lingua):
    """Panorâmica sintética (pela faixa focal da arcada), gravada como série do exame. A ceph lateral não entra:
    o fantoma não tem crânio."""
    tab, a, pan, cts = _com_arcada(S)
    g = Gravador(S.w, S.app, "odonto_rx", lingua)
    g.segurar(0.6)
    g.abrir_menu(tab, "Panorâmica sintética (pela faixa focal da arcada)", sub="Radiografias sintéticas")
    tab.panoramica_sintetica()
    esperar(S.app, 0.6)
    livre = next((v for v in tab._shown() if v not in (a, pan, cts)), None)
    if livre is not None:
        tab.toggle_maximize(livre)
        esperar(S.app, 0.4)
    g.poster = g.n
    g.segurar(2.5)
    return g.salvar(poster=g.poster)


CLIPES = {"odonto": clipe_odonto, "odonto_canal": clipe_canal, "odonto_fdi": clipe_fdi, "odonto_mar": clipe_mar,
          "odonto_rx": clipe_rx}


def main() -> None:
    args = sys.argv[1:]
    exames = None
    if "--exame" in args:
        i = args.index("--exame")
        exames = Path(args[i + 1])
        del args[i:i + 2]
    lingua = args[0]
    nomes = args[1:] or list(CLIPES)
    if exames is None:
        exames = Path(tempfile.mkdtemp(prefix="cbct_fantoma_"))
        F.gravar(exames)
    S = Sessao(lingua, exames)
    for n in nomes:
        CLIPES[n](S, lingua)
    S.w.close()


if __name__ == "__main__":
    main()
