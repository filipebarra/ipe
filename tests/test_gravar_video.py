"""0.100.183: gravar vídeo do quadro (rolagem, giro 3D, ao vivo) — ideia do Inobitec."""
import subprocess
import shutil

import pytest
from PySide6.QtGui import QColor, QImage

from test_pet_onco import janela  # noqa: F401

from ipe.ui.viewer import gravar_video as GV


def _quadros_do_mp4(caminho) -> int | None:
    if not shutil.which("ffprobe"):
        return None
    r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_frames,width,height", "-of", "csv=p=0", str(caminho)],
                       capture_output=True, text=True)
    w, h, n = r.stdout.strip().split(",")
    return int(n)


def test_tamanho_par_e_limitado():
    assert GV.tamanho_do_video(1001, 777) == (1000, 776)
    w, h = GV.tamanho_do_video(4000, 2000)
    assert w <= 1920 and w % 2 == 0 and h % 2 == 0
    img = QImage(100, 50, QImage.Format_RGB32)
    img.fill(QColor(255, 0, 0))
    out = GV.encaixar(img, 200, 200)
    assert (out.width(), out.height()) == (200, 200)
    assert out.pixelColor(100, 10) == QColor(0, 0, 0) and out.pixelColor(100, 100) == QColor(255, 0, 0)


def test_rolagem_vira_mp4_e_png(janela, tmp_path):  # noqa: F811
    app, w, repo, st = janela
    w.handle_external({"accession": "PET001"})
    tab = w.tabs.currentWidget()
    tab.set_layout(1, 1)
    app.processEvents()
    vp = tab.viewports[0]
    assert len(vp.frames) > 5
    idx0 = vp.index
    assert GV.modos_possiveis(vp)["serie"] and not GV.modos_possiveis(vp)["giro3d"]
    mp4 = tmp_path / "rolagem.mp4"
    ok, n, erro = GV.gravar(vp, str(mp4), "serie", 10, inicio=0, fim=6, ida_e_volta=True)
    assert ok, erro
    assert n == 6 + 4 and mp4.stat().st_size > 1000
    assert vp.index == idx0, "o quadro volta ao corte em que estava"
    contados = _quadros_do_mp4(mp4)
    assert contados is None or contados == n
    pasta = tmp_path / "png"
    ok, n, _ = GV.gravar(vp, str(pasta), "serie", 10, inicio=2, fim=5)
    assert ok and n == 3 and len(list(pasta.glob("quadro_*.png"))) == 3


def test_giro_3d_e_ao_vivo(janela, tmp_path):  # noqa: F811
    app, w, repo, st = janela
    w.handle_external({"accession": "PET001"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    assert tab.leitura_pet()
    for _ in range(10):
        app.processEvents()
    v3 = [v for v in tab._shown() if getattr(v, "render3d", None) is not None][-1]
    v3.render3d.cine(False)
    az0 = v3.render3d.az
    assert GV.modos_possiveis(v3)["giro3d"]
    ok, n, erro = GV.gravar(v3, str(tmp_path / "giro.mp4"), "giro3d", 12, passos_giro=8)
    assert ok and n == 8, erro
    assert v3.render3d.az == pytest.approx(az0)
    # ao vivo: alguns quadros e parar
    vivo_ok = []
    g = GV.GravacaoAoVivo(tab.viewports[0], str(tmp_path / "vivo.mp4"), 20, lambda ok, n, e: vivo_ok.append((ok, n)))
    for _ in range(5):
        g._quadro()
    g.parar()
    assert vivo_ok and vivo_ok[0][0] and vivo_ok[0][1] == 5
