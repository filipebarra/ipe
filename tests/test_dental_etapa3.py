"""Odontologia, etapa 3 do pacote (0.100.174): biblioteca de implantes, plano oclusal automático e FDI
semiautomático."""
import numpy as np
import pytest

from ipe.imaging import dental_oclusal as DO
from ipe.imaging import fdi as F
from ipe.imaging import implantes_catalogo as IC

INCL_Y, INCL_X = 0.10, 0.05          # o plano oclusal sintético: z = 0,10·(y − y0) + 0,05·x


def _dentes_sinteticos(faltando=("36",), vox=0.6):
    """Arcadas superior e inferior em ferradura, coroas de 2500 com vãos de 1,5 mm, plano oclusal inclinado,
    osso de 1200 abaixo e acima das coroas. Devolve (Volume, pontos da arcada, y0)."""
    from ipe.imaging.volume import Volume
    nx, ny, nz = 180, 150, 100
    x = (np.arange(nx) - nx / 2) * vox
    y = (np.arange(ny) - ny / 2) * vox
    z = (np.arange(nz) - nz / 2) * vox
    t = np.linspace(-50, 50, 600)
    ap = np.stack([t, -20 + 0.025 * t ** 2], 1)
    seg = np.linalg.norm(np.diff(ap, axis=0), axis=1)
    s_ap = np.concatenate([[0], np.cumsum(seg)])
    s_mid = float(s_ap[np.argmin(np.abs(t))])
    X, Y = np.meshgrid(x, y, indexing="xy")
    P = np.stack([X.ravel(), Y.ravel()], 1)
    d2 = ((P[:, None, :] - ap[None, :, :]) ** 2).sum(-1)
    j = d2.argmin(1)
    dist = np.sqrt(d2[np.arange(len(P)), j]).reshape(ny, nx)
    sj = s_ap[j].reshape(ny, nx)
    y0 = -20.0
    zocc = INCL_Y * (Y - y0) + INCL_X * X
    Z = z[:, None, None]
    vol = np.zeros((nz, ny, nx), np.float32)
    perto = dist[None] < 5.5
    vol[perto & (Z < zocc[None] - 7) & (Z > zocc[None] - 22)] = 1200
    vol[perto & (Z > zocc[None] + 7) & (Z < zocc[None] + 20)] = 1200
    for superior in (True, False):
        for lado in (-1, 1):                          # −1 = direita do paciente (x negativo)
            acc = 0.0
            for n, w in enumerate(F.LARGURAS[:7], start=1):
                q = (1 if lado < 0 else 2) if superior else (4 if lado < 0 else 3)
                num = f"{q}{n}"
                c = s_mid + lado * (acc + w / 2)
                acc += w
                if num in faltando:
                    continue
                dente = (np.abs(sj - c) < w / 2 - 0.75) & (dist < 4.0)
                if superior:
                    m = dente[None] & (Z > zocc[None] + 0.5) & (Z < zocc[None] + 7.5)
                else:
                    m = dente[None] & (Z < zocc[None] - 0.5) & (Z > zocc[None] - 7.5)
                vol[m] = 2500
    vol += np.random.default_rng(0).normal(0, 30, vol.shape).astype(np.float32)
    V = Volume(vol, np.array([x[0], y[0], z[0]]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]),
               np.array([0, 0, vox]), vox, vox, None, "")
    tt = np.array([-45, -22, 0, 22, 45], float)
    pts = np.stack([tt, -20 + 0.025 * tt ** 2, INCL_Y * (0.025 * tt ** 2) + INCL_X * tt], 1)
    return V, pts, ap, s_ap, s_mid


def test_catalogo_e_cadastro():
    linhas = IC.todas()
    assert len(linhas) >= 25 and {"Neodent", "Straumann", "Nobel Biocare", "S.I.N."} <= set(IC.marcas(linhas))
    blt = next(x for x in linhas if x["linha"].startswith("Bone Level Tapered"))
    assert blt["diametros"] == [2.9, 3.3, 4.1, 4.8] and 18 in blt["comprimentos"] and not blt["conferir"]
    for x in linhas:
        assert x["diametros"] == sorted(x["diametros"]) and all(1.5 < d < 8 for d in x["diametros"])
        assert all(4 <= c <= 26 for c in x["comprimentos"])
        assert x["conferir"] or x["fonte"].startswith("http")        # o que não foi conferido fica marcado
    cad = IC.todas([{"marca": "Minha", "linha": "X", "diametros": [4.0, 3.5], "comprimentos": [10]}, {"marca": "ruim"}])
    assert cad[0]["servico"] and cad[0]["diametros"] == [3.5, 4.0] and len(cad) == len(linhas) + 1
    assert IC.numeros("3,5; 4.0 4,3 / 5") == [3.5, 4.0, 4.3, 5.0]
    assert IC.rotulo(blt, 4.1, 10) == "Straumann Bone Level Tapered (BLT) Ø4.1×10"


def test_angulos_da_vertical_batem_com_a_arcada():
    from ipe.imaging.dental import Arcada
    V, pts, *_ = _dentes_sinteticos(faltando=())
    n = np.array([-0.2, 0.3, 1.0])
    n /= np.linalg.norm(n)
    p, r = DO.angulos_da_vertical(n)
    arco = Arcada(V, pts, up=(0, 0, 1), pitch=p, roll=r)
    assert np.allclose(arco.up, n, atol=1e-6)


def test_plano_oclusal_acha_a_inclinacao():
    from ipe.imaging.dental import Arcada
    V, pts, *_ = _dentes_sinteticos(faltando=())
    arco = Arcada(V, pts)
    out = DO.plano_oclusal(arco)
    n_esp = np.array([-INCL_X, -INCL_Y, 1.0])
    n_esp /= np.linalg.norm(n_esp)
    ang = np.degrees(np.arccos(np.clip(np.dot(out["normal"], n_esp), -1, 1)))
    assert ang < 2.0, (out, ang)
    assert out["residuo_mm"] < 1.5


def test_numerar_com_dente_faltando():
    from ipe.imaging.dental import Arcada
    V, pts, ap, s_ap, s_mid = _dentes_sinteticos(faltando=("36",))
    arco = Arcada(V, pts)
    # clique no 45 (segundo pré-molar inferior direito)
    c45 = s_mid - (sum(F.LARGURAS[:4]) + F.LARGURAS[4] / 2)
    i = int(np.argmin(np.abs(arco.s - (c45 - s_ap[0] + arco.s[0]))))
    col = arco.coluna_mais_proxima(np.array([*ap[np.argmin(np.abs(s_ap - c45))], 0.0]))
    P = arco.path[col] - 3.0 * arco.up
    out = DO.numerar_pela_arcada(arco, P, "45")
    assert {"47", "46", "45", "44", "43", "42", "41", "31", "32", "33", "34", "35", "37"} <= set(out), sorted(out)
    assert "36" not in out
    # ordem ao longo da arcada: direita → esquerda
    ss = [out[k]["s"] for k in ("47", "41", "31", "37")]
    assert ss == sorted(ss)
    with pytest.raises(ValueError):
        DO.numerar_pela_arcada(arco, P, "99")
    _ = i


def test_numerar_pula_os_que_faltam():
    dentes = [{"ini": 0, "fim": 7, "centro": 3.5}, {"ini": 8.5, "fim": 15, "centro": 11.5},
              {"ini": 25, "fim": 33, "centro": 29}]                      # vão de 10 mm entre o 2º e o 3º
    out = DO.numerar(dentes, 0, "11")                                    # 11 → 21 → (vão) …
    assert out[0] == "11" and out[1] == "21" and out[2] == "23"


def test_extras_guardam_modelo_e_dentes():
    from ipe.imaging.dental import Arcada
    from ipe.imaging.dental_canal import Implante
    V, pts, *_ = _dentes_sinteticos(faltando=())
    arco = Arcada(V, pts)
    arco.implantes.append(Implante([0, 0, 0], [0, 0, -1], 4.1, 10, "Straumann BLT"))
    arco.dentes = {"36": {"s": 12.345}}
    d = arco.extras_dict()
    outro = Arcada(V, pts)
    outro.aplicar_extras(d)
    assert outro.implantes[0].modelo == "Straumann BLT" and outro.dentes == {"36": {"s": 12.35}}
    assert "modelo" not in Implante([0, 0, 0], [0, 0, -1]).como_dict()


def test_gui_biblioteca_plano_e_fdi(env, sample_dir, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    from ipe.core.config import Settings
    from ipe.importer.scanner import Importer
    from ipe.imaging.dental import CortesTransversais
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer.odonto_biblioteca_aba import BibliotecaImplantesDialog
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    paths, db, repo = env
    app = QApplication.instance() or QApplication([])
    Importer(db, paths.storage).import_paths([sample_dir])
    w = MainWindow(paths, Settings(paths.settings_file))
    w.resize(1300, 800)
    w.show()
    w.browser.refresh()
    assert w.handle_external({"accession": "ACC1001"}) == "aberto"
    tab = w.tabs.currentWidget()
    tab.set_layout(1, 1)
    app.processEvents()
    a = tab.viewports[0]
    tab._activate(a)
    h, wd = a._img.pixels.shape
    pts = [a.pixel_to_patient(wd * fx, h * fy) for fx, fy in ((0.25, 0.7), (0.35, 0.4), (0.5, 0.3), (0.65, 0.4), (0.75, 0.7))]
    assert tab.create_arch(a, np.array(pts)) is True
    arco = a._arcada
    # biblioteca: o diálogo enche marca → linha → medidas; o cadastro do serviço entra e fica gravado
    dlg = BibliotecaImplantesDialog(IC.todas(), tab, tab.cadastrar_implante)
    dlg.c_marca.setCurrentText("Straumann")
    dlg.c_linha.setCurrentText("Bone Level Tapered (BLT)")
    assert dlg.c_diam.count() == 4 and dlg.escolha()[1] == 2.9
    novas = tab.cadastrar_implante({"marca": "Serviço", "linha": "Teste", "conexao": "", "diametros": [4.0],
                                    "comprimentos": [10.0]})
    assert novas[0]["marca"] == "Serviço" and repo.get_app_setting(IC.CHAVE_CADASTRO, [])[0]["linha"] == "Teste"
    blt = next(x for x in novas if x["linha"].startswith("Bone Level Tapered"))
    assert tab.biblioteca_de_implantes((blt, 4.1, 12.0)) is True
    assert tab._impl_dim == (4.1, 12.0) and tab._impl_modelo == "Straumann Bone Level Tapered (BLT)"
    cts_vp = next(v for v in tab._shown() if isinstance(v.mpr_plane, CortesTransversais))
    cts = cts_vp.mpr_plane
    topo = cts.ponto3d(cts_vp.index, cts.cols // 2, cts.rows // 2)
    assert tab.colocar_implante(cts_vp, topo, None) is True
    assert arco.implantes[-1].modelo.startswith("Straumann") and arco.implantes[-1].diametro == 4.1
    # plano oclusal: o exame de teste não é odontológico → avisa sem quebrar; com um resultado conhecido, aplica
    tab.plano_oclusal_automatico()
    monkeypatch.setattr(DO, "plano_oclusal", lambda arco_: {"pitch": 4.0, "roll": -2.0, "normal": [0, 0, 1],
                                                           "residuo_mm": 0.5, "n_pontos": 20, "centro": [0, 0, 0]})
    assert tab.plano_oclusal_automatico() is True
    assert a._arcada.pitch == pytest.approx(4.0) and a._arcada.roll == pytest.approx(-2.0)
    assert a._arcada.implantes and a._arcada.implantes[-1].modelo.startswith("Straumann")   # herdou
    # FDI: o clique numera e grava; ir ao dente usa a posição numerada; apagar limpa
    monkeypatch.setattr(DO, "numerar_pela_arcada", lambda arco_, pt, num: {
        "45": {"s": float(arco_.s_med) - 20, "col": 0, "nivel": 0}, "46": {"s": float(arco_.s_med) - 28, "col": 0, "nivel": 0}})
    assert tab.numerar_dentes("45") is True
    assert tab.regiao_clicada(a, pts[2]) is True
    assert set(a._arcada.dentes) == {"45", "46"}
    assert any(m.get("tipo") == "texto" and m["texto"] == "46" for m in a._arcada_alvos[0].marcas_img)
    assert tab.ir_ao_dente("46") is True and cts.numero(cts_vp.index) == -28
    assert repo.get_app_setting(f"arcada.{a._arcada_uid}", {})["dentes"]["45"]["s"] == pytest.approx(float(a._arcada.s_med) - 20, abs=0.01)
    tab.limpar_numeracao()
    assert a._arcada.dentes == {}
    w.close()


def test_limiar_dos_dentes_desconta_o_metal():
    """0.100.175: com coroa metálica, o limiar das coroas não pode subir para o metal."""
    from ipe.imaging.dental_oclusal import limiar_dos_dentes
    rng = np.random.default_rng(0)
    v = np.concatenate([rng.normal(400, 50, 9000), rng.normal(2400, 80, 600), np.full(400, 9000.0)])
    assert limiar_dos_dentes(v) > 5000                       # sem descontar: só o metal passaria
    assert 2000 < limiar_dos_dentes(v, t_metal=5000.0) < 2700
