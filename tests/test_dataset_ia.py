"""0.100.179: exportar para treinar IA — NIfTI/nnU-Net (3D), COCO (2D) e medidas em JSON."""
import csv
import json

import numpy as np
import pytest

from ipe.importer.scanner import Importer


def _por_acc(repo):
    return {r.accession: r.study_uid for r in repo.search_studies()}


def _marcar(repo):
    st = _por_acc(repo)
    ct = st["ACC1001"]
    se = next(s for s in repo.series_for_study(ct) if s.modality == "CT")
    insts = repo.instances_for_series(se.series_uid)
    sop = insts[10]["sop_uid"]
    roi = {"points": [[100, 100], [140, 130]], "text": "nódulo"}
    repo.save_annotation(db_id=None, study_uid=ct, series_uid=se.series_uid, sop_uid=sop, frame_index=0,
                         kind="ellipse", data=json.dumps(roi))
    repo.save_annotation(db_id=None, study_uid=ct, series_uid=se.series_uid, sop_uid=sop, frame_index=0,
                         kind="line", data=json.dumps({"points": [[10, 10], [40, 50]]}))
    repo.save_annotation(db_id=None, study_uid=ct, series_uid=se.series_uid, sop_uid=sop, frame_index=0,
                         kind="line", data=json.dumps({"points": [[1, 1], [2, 2]], "meta": {"rascunho": True}}))
    mg = next(u for a, u in st.items() if any(s.modality == "MG" for s in repo.series_for_study(u)))
    smg = next(s for s in repo.series_for_study(mg) if s.modality == "MG")
    imgs = repo.instances_for_series(smg.series_uid)
    repo.save_annotation(db_id=None, study_uid=mg, series_uid=smg.series_uid, sop_uid=imgs[0]["sop_uid"],
                         frame_index=0, kind="polygon",
                         data=json.dumps({"points": [[20, 20], [60, 20], [60, 70], [20, 70]], "text": "massa"}))
    repo.save_annotation(db_id=None, study_uid=mg, series_uid=smg.series_uid, sop_uid=imgs[0]["sop_uid"],
                         frame_index=0, kind="arrow", data=json.dumps({"points": [[5, 5], [30, 30]], "text": "calc"}))
    repo.save_annotation(db_id=None, study_uid=mg, series_uid=smg.series_uid, sop_uid=imgs[0]["sop_uid"],
                         frame_index=0, kind="tarja", data=json.dumps({"points": [[0, 0], [9, 9]],
                                                                         "meta": {"escopo": "imagem"}}))
    return ct, se, sop, mg, smg


def test_exporta_nnunet_coco_e_medidas(env, sample_dir, tmp_path):
    from ipe.exporter.core import ExportItem
    from ipe.exporter.dataset_ia import Opcoes, exportar
    from ipe.imaging import nifti as NI
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    ct, se, sop, mg, smg = _marcar(repo)
    out = tmp_path / "ds"
    res = exportar(repo, [ExportItem(ct), ExportItem(mg)], out, Opcoes(formato_2d="png16"))
    assert not res.errors, res.errors
    assert res.casos_3d == 1 and res.imagens_2d == 1
    ds = json.loads((out / "nnUNet_raw/Dataset001_Ipe/dataset.json").read_text())
    assert ds["labels"] == {"background": 0, "nódulo": 1} and ds["channel_names"] == {"0": "CT"}
    img = NI.ler(out / "nnUNet_raw/Dataset001_Ipe/imagesTr/caso_0001_0000.nii.gz")
    lab = NI.ler(out / "nnUNet_raw/Dataset001_Ipe/labelsTr/caso_0001.nii.gz")
    assert img.dados.shape == lab.dados.shape and np.allclose(img.afim, lab.afim)
    ks = np.flatnonzero(lab.dados.reshape(lab.dados.shape[0], -1).any(axis=1))
    assert len(ks) == 1                               # a elipse num corte só
    assert img.dados.min() < -500                     # HU de verdade (ar)
    coco = json.loads((out / "coco/annotations.json").read_text())
    assert [c["name"] for c in coco["categories"]] == ["massa"]
    an = coco["annotations"][0]
    assert an["bbox"] == [20.0, 20.0, 40.0, 50.0] and len(an["segmentation"][0]) == 8
    assert (out / "coco/masks" / coco["images"][0]["file_name"]).exists()
    from PIL import Image
    px = np.asarray(Image.open(out / "coco/images" / coco["images"][0]["file_name"]))
    assert px.dtype == np.uint16 and px[:9, :9].max() == 0        # a tarja saiu preta
    med = json.loads((out / "medidas.json").read_text())["medidas"]
    tipos = sorted(m["tipo"] for m in med)
    assert tipos == ["arrow", "line"]                 # o rascunho não sai
    linha = next(m for m in med if m["tipo"] == "line")
    assert len(linha["pontos_voxel"][0]) == 3 and len(linha["pontos_mm"][0]) == 3 and linha["valores"]
    assert linha["arquivo"].endswith("caso_0001_0000.nii.gz")
    rows = list(csv.reader(open(out / "casos.csv", encoding="utf-8-sig"), delimiter=";"))
    assert rows[0][-1] == "arquivo" and len(rows) == 3
    texto = "".join(p.read_text(errors="ignore") for p in out.rglob("*.json")) + (out / "casos.csv").read_text()
    assert "TESTE" not in texto and "FANT001" not in texto       # sem identificação


def test_so_medidas_e_identificado(env, sample_dir, tmp_path):
    from ipe.exporter.core import ExportItem
    from ipe.exporter.dataset_ia import Opcoes, exportar
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    st = _por_acc(repo)
    ct = st["ACC1001"]
    se = next(s for s in repo.series_for_study(ct) if s.modality == "CT")
    sop = repo.instances_for_series(se.series_uid)[5]["sop_uid"]
    repo.save_annotation(db_id=None, study_uid=ct, series_uid=se.series_uid, sop_uid=sop, frame_index=0,
                         kind="angle", data=json.dumps({"points": [[10, 10], [40, 50], [70, 10]]}))
    res = exportar(repo, [ExportItem(ct)], tmp_path / "d", Opcoes(identificar=True))
    assert res.casos_3d == 0 and res.casos_sem_mascara == 1
    assert (tmp_path / "d/volumes_sem_mascara/caso_0001_0000.nii.gz").exists()
    rows = list(csv.reader(open(tmp_path / "d/casos.csv", encoding="utf-8-sig"), delimiter=";"))
    assert "paciente" in rows[0] and rows[1][rows[0].index("id_paciente")] == "FANT001"


def test_rle_e_poligono():
    from ipe.exporter.dataset_ia import caixa, poligono_da_roi, rle
    m = np.zeros((4, 5), bool)
    m[1:3, 2:4] = True
    r = rle(m)
    assert r["size"] == [4, 5] and sum(r["counts"]) == 20
    # decodifica e confere
    v, x = [], False
    for c in r["counts"]:
        v += [x] * c
        x = not x
    assert np.array_equal(np.array(v).reshape(5, 4).T, m)
    assert caixa(m) == [2.0, 1.0, 2.0, 2.0]
    assert len(poligono_da_roi("ellipse", [(0, 0), (10, 10)])) == 64


def _volume(repo, se):
    from ipe.imaging.series import FrameCache, build_frames
    from ipe.imaging.volume import build_volume
    frames = build_frames(repo.instances_for_series(se.series_uid), se.series_uid)
    return build_volume(frames, FrameCache()), frames


def _gravar_seg(repo, db, paths, se, tmp_path, algoritmo):
    from types import SimpleNamespace

    from ipe.imaging.seg_writer import build_seg
    vol, frames = _volume(repo, se)
    m = np.zeros((3, 20, 30), bool)
    m[:, 5:15, 5:25] = True
    ds = build_seg(vol, [(SimpleNamespace(mask=m, offset=(20, 100, 100)), "Fígado", (200, 80, 80))],
                   vol.source_path, frames=frames, algoritmo=algoritmo)
    d = tmp_path / "seg"
    d.mkdir()
    ds.save_as(d / "seg.dcm", enforce_file_format=True)
    Importer(db, paths.storage).import_paths([d])
    return vol


@pytest.mark.parametrize("ia", [False, True])
def test_seg_vira_rotulo(env, sample_dir, tmp_path, ia):
    from ipe.exporter.core import ExportItem
    from ipe.exporter.dataset_ia import Opcoes, exportar
    from ipe.imaging import nifti as NI
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    ct = _por_acc(repo)["ACC1001"]
    se = next(s for s in repo.series_for_study(ct) if s.modality == "CT")
    alg = ("AUTOMATIC", "Modelo X") if ia else ("MANUAL", "Ipe")
    vol = _gravar_seg(repo, db, paths, se, tmp_path, alg)
    res = exportar(repo, [ExportItem(ct)], tmp_path / "d", Opcoes(mascaras_ia=True))
    assert res.casos_3d == 1, (res.errors, res.warnings)
    lab = NI.ler(tmp_path / "d/nnUNet_raw/Dataset001_Ipe/labelsTr/caso_0001.nii.gz").dados
    assert lab.shape == vol.data.shape and int((lab == 1).sum()) == 3 * 10 * 20
    assert np.flatnonzero(lab.reshape(lab.shape[0], -1).any(axis=1)).tolist() == [20, 21, 22]
    assert lab[21, 105, 105] == 1 and lab[21, 104, 105] == 0
    ds = json.loads((tmp_path / "d/nnUNet_raw/Dataset001_Ipe/dataset.json").read_text())
    assert ds["ipe_origem_dos_rotulos"]["Fígado"] == (["ia"] if ia else ["manual"])
    # sem as máscaras das IAs, a SEG automática some
    res = exportar(repo, [ExportItem(ct)], tmp_path / "e", Opcoes(mascaras_ia=False))
    assert res.casos_3d == (0 if ia else 1)


def test_dialogo_de_exportacao_modo_ia(env, sample_dir, tmp_path):
    import json as _j

    from PySide6.QtWidgets import QApplication

    from ipe.core.config import Settings
    from ipe.exporter.core import ExportItem
    from ipe.ui.export_dialog import ExportDialog, mensagem_ia
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    ct, se, sop, mg, smg = _marcar(repo)
    app = QApplication.instance() or QApplication([])
    st = Settings(paths.settings_file)
    d = ExportDialog(repo, st, [("1 exame", [ExportItem(ct)])])
    d.r_ia.setChecked(True)
    app.processEvents()
    assert d.mode() == "ia" and d.g_ia.isVisibleTo(d) and not d.g_img.isVisibleTo(d)
    assert d.newdir.text() == "Dataset_IA"
    d.dest.setText(str(tmp_path))
    d.c_newdir.setChecked(True)
    d.ia_fmt.setCurrentIndex(1)
    res = d.job()
    assert res.casos_3d == 1 and (res.dest / "nnUNet_raw/Dataset001_Ipe/dataset.json").exists()
    assert "nódulo" in mensagem_ia(res)
    d._save_prefs()
    assert st.get("export")["mode"] == "ia" and st.get("export")["ia"]["formato_2d"] == "png16"
    d2 = ExportDialog(repo, st, [("1 exame", [ExportItem(ct)])])
    assert d2.mode() == "ia" and d2.ia_fmt.currentData() == "png16" and d2.newdir.text() == "Dataset_IA"
    d.close()
    d2.close()
