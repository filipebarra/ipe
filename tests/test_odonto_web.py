"""0.100.178: a odontologia no Ipê Web — o servidor (central/odonto_web.py) com as contas do Ipê de mesa."""
import base64
import zlib

import numpy as np
import pytest

PX, DZ = 0.5, 0.5
NX = NY = 160
NZ = 60


def _fantoma():
    """Um "U" de osso (a mandíbula) com um canal escuro dentro e ar em cima (a boca), em HU."""
    v = np.full((NZ, NY, NX), -1000, np.int16)
    yy, xx = np.mgrid[0:NY, 0:NX]
    cx, cy = NX / 2, 40
    # parábola: y = cy + a (x − cx)²; o "U" abre para trás (+y)
    a = 0.012
    dist = np.abs(yy - (cy + a * (xx - cx) ** 2))
    osso = (dist < 10) & (yy < 140)
    for k in range(10, 45):
        fatia = v[k]
        fatia[osso] = 1200
        fatia[(dist < 2.5) & (yy < 130) & (k in range(22, 28))] = 200      # o canal (escuro dentro do osso)
    for k in range(45, 52):                                               # coroas dos dentes
        v[k][osso & ((xx // 9) % 2 == 0)] = 2500
    return v


@pytest.fixture()
def ambiente(env, tmp_path):
    from pydicom.uid import generate_uid

    from ipe.auth.backend import LocalAuth
    from ipe.core.sample_data import _base, _mono, _save
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    pat = {"name": "ODONTO^TESTE", "id": "OD1", "birth": "19800101", "sex": "M"}
    st = {"uid": generate_uid(), "date": "20261208", "accession": "ODCB", "description": "CBCT MANDIBULA", "for": generate_uid()}
    se = {"uid": generate_uid(), "number": 1, "description": "CBCT"}
    vol = _fantoma()
    for k in range(NZ):
        ds = _base("1.2.840.10008.5.1.4.1.1.2", pat, st, se, "CT")
        ds.ImagePositionPatient, ds.ImageOrientationPatient = [0, 0, DZ * k], [1, 0, 0, 0, 1, 0]
        ds.PixelSpacing, ds.SliceThickness, ds.InstanceNumber = [PX, PX], DZ, k + 1
        ds.RescaleSlope, ds.RescaleIntercept, ds.WindowCenter, ds.WindowWidth = 1, 0, 500, 3000
        _mono(ds, vol[k], signed=True)
        _save(ds, tmp_path / "d")
    Importer(db, paths.storage).import_paths([tmp_path / "d"])
    LocalAuth(repo).create_first_admin("admin", "Administrador", "admin123")

    class C:
        pass
    c = C()
    c.repo, c.storage = repo, paths.storage
    c.pode_ver = lambda s, study: True

    class S:
        username = "admin"

        def can(self, p):
            return True
    from ipe.central import odonto_web as OW
    with OW._LOCK:
        OW._VOLUMES.clear()
        OW._SESSOES.clear()
        OW._MAR.clear()
    return c, S(), st["uid"], se["uid"], repo


def _img(r):
    a = np.frombuffer(zlib.decompress(base64.b64decode(r["dados"])), "<i2").reshape(r["h"], r["w"])
    return a


def test_arcada_panoramica_cortes_e_planejamento(ambiente):
    from ipe.central import odonto_web as OW
    c, s, study, series, repo = ambiente
    q = {"study": [study], "series": [series]}
    e = OW.rota(c, s, "GET", "estado", q, {})
    assert e["forma"] == [NZ, NY, NX] and e["arcada"] is None and e["catalogo"]
    ax = OW.rota(c, s, "GET", "axial", {**q, "k": ["25"]}, {})
    assert _img(ax).shape == (NY, NX) and _img(ax).max() == 1200
    # a arcada detectada no corte dos dentes/osso
    det = OW.rota(c, s, "POST", "detectar", {}, {"study": study, "series": series, "k": 25})
    assert len(det["pontos"]) >= 5
    xs = [p[0] for p in det["pontos"]]
    assert min(xs) < NX / 2 - 30 and max(xs) > NX / 2 + 30
    # arcada pelos pontos da parábola (no meio do osso)
    pts = [[x + 0.5, 40 + 0.012 * (x - NX / 2) ** 2 + 0.5, 25] for x in (25, 45, 65, 80, 95, 115, 135)]
    r = OW.rota(c, s, "POST", "arcada", {}, {"study": study, "series": series, "pontos": pts, "pan_altura": 40, "pan_alcance": 10})
    arc = r["arcada"]
    assert arc["pan"]["n"] == 21 and arc["cortes"]["n"] > 50
    assert repo.get_app_setting(f"arcada.{series}")["pts"]                  # gravada onde o Ipê de mesa lê
    p = OW.rota(c, s, "GET", "pan", {**q, "idx": [str(arc["pan"]["idx0"])]}, {})
    img = _img(p)
    assert img.shape == (arc["pan"]["h"], arc["pan"]["w"])
    meio = img[:, img.shape[1] // 2]
    assert (meio > 1000).sum() * arc["pan"]["passo"] > 10                   # a folha passa no osso
    k0 = arc["cortes"]["idx0"]
    ct = OW.rota(c, s, "GET", "corte", {**q, "k": [str(k0)]}, {})
    assert ct["numero"] == 0 and _img(ct).max() >= 1200 and len(ct["no_axial"]) == 2
    # canal à mão (2 pontos na panorâmica, do lado direito) e implante no corte: a distância ao canal aparece
    idx0 = arc["pan"]["idx0"]
    h = arc["pan"]["h"]
    zc = 24.5 * DZ
    v_canal = h // 2 - (zc - 25 * DZ) / arc["pan"]["passo"] + 0.5
    r = OW.rota(c, s, "POST", "canal", {}, {"study": study, "series": series, "pontos": [
        {"plano": "pan", "idx": idx0, "u": 20, "v": v_canal}, {"plano": "pan", "idx": idx0, "u": arc["pan"]["w"] // 2 - 30, "v": v_canal}]})
    assert "D" in r["arcada"]["canais"]
    kd = k0 - 25                                                             # 25 mm para a direita do paciente
    ct = OW.rota(c, s, "GET", "corte", {**q, "k": [str(kd)]}, {})
    assert any(m["tipo"] == "circulo" and "Canal" in m.get("texto", "") for m in ct["marcas"])
    v_topo = ct["h"] // 2 - (40 * DZ - 25 * DZ) / arc["cortes"]["passo"]
    r = OW.rota(c, s, "POST", "implante", {}, {"study": study, "series": series, "diametro": 4, "comprimento": 8,
                                               "topo": {"plano": "corte", "idx": kd, "u": ct["w"] / 2, "v": v_topo}})
    assert r["arcada"]["implantes"] and "canal D" in r["mensagem"]
    ct = OW.rota(c, s, "GET", "corte", {**q, "k": [str(kd)]}, {})
    assert any(m["tipo"] == "poligono" for m in ct["marcas"])
    # estrutura de risco, altura óssea (até o ar acima do osso) e via aérea (o ar fora do U)
    r = OW.rota(c, s, "POST", "risco", {}, {"study": study, "series": series, "nome": "Forame mentual",
                                            "ponto": {"plano": "corte", "idx": kd, "u": ct["w"] / 2, "v": ct["h"] / 2}})
    assert "Forame mentual" in r["arcada"]["riscos"]
    r = OW.rota(c, s, "POST", "regiao", {}, {"study": study, "series": series, "tipo": "altura",
                                             "ponto": {"plano": "corte", "idx": k0, "u": ct["w"] / 2, "v": ct["h"] / 2}})
    assert "Altura óssea residual" in r["mensagem"] and r["relatorio"]
    # orientação e reabrir (outro usuário/sessão) traz canais e implantes de volta
    r = OW.rota(c, s, "POST", "orientar", {}, {"study": study, "series": series, "pitch": 5, "roll": 0})
    assert abs(r["arcada"]["pitch"] - 5) < 1e-6 and r["arcada"]["implantes"]
    with OW._LOCK:
        OW._SESSOES.clear()
    e = OW.rota(c, s, "GET", "estado", q, {})
    assert e["arcada"]["implantes"] and "D" in e["arcada"]["canais"] and abs(e["arcada"]["pitch"] - 5) < 1e-6


def test_atm_e_erros_viram_mensagem(ambiente):
    from ipe.central import odonto_web as OW
    c, s, study, series, _repo = ambiente
    q = {"study": [study], "series": [series]}
    with pytest.raises(ValueError):
        OW.rota(c, s, "GET", "pan", q, {})                                  # sem arcada ainda
    r = OW.rota(c, s, "POST", "atm", {}, {"study": study, "series": series, "p0": [20, 60, 30], "p1": [40, 62, 30]})
    assert r["n"] >= 20 and r["lado"] in ("direita", "esquerda")
    im = OW.rota(c, s, "GET", "atm_imagem", {**q, "n": [str(r["n"] // 2)]}, {})
    assert _img(im).shape == (r["h"], r["w"])
    with pytest.raises(LookupError):
        OW.rota(c, s, "GET", "nada", q, {})


def test_mar_grava_serie_nova(ambiente, monkeypatch):
    import time
    from ipe.central import odonto_web as OW
    c, s, study, series, repo = ambiente
    v = OW._volume(c, series)["vol"]
    v.data[40:46, 36:50, 72:88] = 8000                                      # uma restauração metálica
    r = OW.rota(c, s, "POST", "mar", {}, {"study": study, "series": series})
    assert r["mar"] is not None
    fim = time.time() + 120
    while time.time() < fim and not (OW._estado_mar(series) or {}).get("fim"):
        time.sleep(0.2)
    m = OW.rota(c, s, "GET", "mar_estado", {"study": [study], "series": [series]}, {})["mar"]
    assert m["fim"] and not m["erro"], m
    nova = [x for x in repo.series_for_study(study) if x.series_uid == m["serie_nova"]]
    assert nova and nova[0].description == OW.DESC_MAR
