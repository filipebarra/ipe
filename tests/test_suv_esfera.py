"""0.100.146: esfera de SUV (ferramenta do PET) — o cálculo, o rótulo e o clique."""
import numpy as np

from test_pet_onco import janela  # noqa: F401  (fixture)

from ipe.imaging import measure as M
from ipe.imaging import pet_onco as PO
from ipe.imaging.volume import Volume


def _vol(n=40, esp=4.0):
    data = np.zeros((n, n, n), np.float32)
    data += 1.0                                              # fundo: 1,0
    zz, yy, xx = np.mgrid[0:n, 0:n, 0:n]
    dentro = (zz - 20) ** 2 + (yy - 20) ** 2 + (xx - 20) ** 2 <= (3.0) ** 2   # lesão de raio 12 mm
    data[dentro] = 10.0
    data[20, 20, 20] = 15.0                                  # um voxel mais quente
    return Volume(data=data, origin=np.zeros(3), row_dir=np.array([1.0, 0, 0]), col_dir=np.array([0, 1.0, 0]),
                  slice_vec=np.array([0, 0, esp]), dx=esp, dy=esp, window=None, source_path="")


def test_esfera_mede_max_medio_e_volume():
    vol = _vol()
    r = PO.esfera_suv(vol, vol.voxel_to_patient(20, 20, 20), 8.0, 0.5)
    assert abs(r["suvmax"] - 7.5) < 1e-6                     # 15 × 0,5
    assert 4.5 < r["suvmean"] < 5.1                          # quase tudo 10 × 0,5, um voxel 7,5
    assert abs(r["ml"] - r["n"] * 0.064) < 1e-6              # voxel de 4 mm = 0,064 mL
    assert r["suvpeak"] is not None and r["suvpeak"] <= r["suvmax"]
    assert abs(r["tlg"] - r["suvmean"] * r["ml"]) < 1e-6


def test_esfera_no_fundo_e_fora_do_volume():
    vol = _vol()
    r = PO.esfera_suv(vol, vol.voxel_to_patient(5, 5, 5), 8.0, 1.0)
    assert abs(r["suvmax"] - 1.0) < 1e-6 and abs(r["suvmean"] - 1.0) < 1e-6
    assert PO.esfera_suv(vol, vol.voxel_to_patient(90, 5, 5), 8.0, 1.0) is None


def test_esfera_menor_que_o_voxel_mede_o_voxel():
    vol = _vol()
    r = PO.esfera_suv(vol, vol.voxel_to_patient(20, 20, 20), 0.5, 1.0)
    assert r["n"] == 1 and abs(r["suvmax"] - 15.0) < 1e-6


def test_rotulo_da_esfera():
    a = M.Annotation("ellipse", ("sop", 0), [(0, 0), (4, 4)])
    a.meta["suv_esfera"] = {"suvmax": 7.5, "suvmean": 4.8, "suvpeak": 6.1, "ml": 2.5, "raio_mm": 10.0, "unidade": "SUV"}
    l = M.labels(a, np.zeros((8, 8)), (1.0, 1.0), "PT", 1.0)
    assert l[0] == "SUVmáx 7.50 · SUVméd 4.80"
    assert "SUVpeak 6.10" in l[1] and "Ø 20 mm" in l[1] and "2.5 mL" in l[1]


def test_clique_da_esfera_na_tela(janela):  # noqa: F811
    app, w, repo, st = janela
    w.handle_external({"accession": "PET001"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    tab.settings.set("viewer.suv_esfera_raio_mm", 8.0)
    assert tab.raio_esfera_mm() == 8.0
    vp = next(v for v in tab._shown() if v.frames)
    vp.go_to(12)
    tab.active = vp
    n0 = len(vp.annotations)
    tab.suv_esfera_at(vp, 30.5, 20.5)                    # a lesão do exame de teste: coluna 30, linha 20, corte 12
    assert len(vp.annotations) == n0 + 1
    a = vp.annotations[-1]
    e = a.meta["suv_esfera"]
    assert a.kind == "ellipse" and a.done and e["suvmax"] >= e["suvmean"] > 0 and e["raio_mm"] == 8.0
    rot = M.labels(a, None, None, "PT", vp.suv_factor)
    assert rot[0].startswith("SUVmáx")
    a2 = M.Annotation.from_record({"kind": a.kind, "sop_uid": "x", "frame_index": 0, "data": a.data_json()})
    assert a2.meta["suv_esfera"]["suvmax"] == e["suvmax"]      # sobrevive ao banco
