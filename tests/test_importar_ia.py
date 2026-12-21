"""0.100.190: importar uma IA própria (nnU-Net v2 treinado ou pasta/ZIP do Ipê)."""
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from ipe.ai import externos as X
from ipe.ai import importar_ia as IM


def _treino(raiz: Path, dataset="Dataset501_Implante", config="3d_fullres", folds=("0", "1"), canais=None,
            ck="checkpoint_final.pth") -> Path:
    p = raiz / dataset / f"nnUNetTrainer__nnUNetPlans__{config}"
    p.mkdir(parents=True)
    (p / "dataset.json").write_text(json.dumps({
        "channel_names": canais or {"0": "MRI"},
        "labels": {"background": 0, "implante": 1, "liquido pericapsular": 2},
        "numTraining": 40, "file_ending": ".nii.gz"}))
    (p / "plans.json").write_text("{}")
    for f in folds:
        (p / f"fold_{f}").mkdir()
        (p / f"fold_{f}" / ck).write_bytes(b"pesos")
        (p / f"fold_{f}" / "debug.json").write_text("{}")          # não vai junto
    return p


def test_reconhece_o_treino_em_qualquer_nivel(tmp_path):
    p = _treino(tmp_path / "nnUNet_results")
    for alvo in (p, p.parent, tmp_path / "nnUNet_results"):
        an = IM.analisar(alvo)
        assert an.tipo == "nnunet" and len(an.treinos) == 1
        t = an.treinos[0]
        assert t.dataset == "Dataset501_Implante" and t.configuracao == "3d_fullres"
        assert t.folds == ["0", "1"] and t.rotulos == {1: "implante", 2: "liquido pericapsular"}


def test_varias_configuracoes_e_safetensors(tmp_path):
    _treino(tmp_path, config="3d_fullres")
    _treino(tmp_path, config="2d", ck="checkpoint_final.safetensors")
    an = IM.analisar(tmp_path / "Dataset501_Implante")
    assert sorted(t.configuracao for t in an.treinos) == ["2d", "3d_fullres"]
    t2 = next(t for t in an.treinos if t.configuracao == "2d")
    assert t2.checkpoint == "checkpoint_final.safetensors"


def test_prepara_o_modelo_no_contrato(tmp_path):
    t = IM.ler_treino(_treino(tmp_path / "r"))
    m = IM.preparar_nnunet(t, tmp_path / "modelos", nome="Implante de silicone")
    assert m.nome == "Implante de silicone" and m.tipo == "local" and m.formato == "nifti"
    assert m.modalidades == ["MR"] and m.rotulos == {1: "implante", 2: "liquido pericapsular"}
    assert m.comando[0] == "{python_ia}" and m.comando[1].endswith("rodar_nnunet.py")
    pasta = m.pasta
    cfg = json.loads((pasta / "ipe-nnunet.json").read_text())
    assert cfg["folds"] == ["0", "1"] and cfg["checkpoint"] == "checkpoint_final.pth"
    copiado = pasta / cfg["pasta"]
    assert (copiado / "fold_1" / "checkpoint_final.pth").is_file() and (copiado / "plans.json").is_file()
    assert not (copiado / "fold_0" / "debug.json").exists()            # só o que a inferência usa
    # um segundo import do mesmo treino ganha outro id
    m2 = IM.preparar_nnunet(t, tmp_path / "modelos")
    assert m2.id != m.id


def test_zip_exportado_pelo_nnunet(tmp_path):
    p = _treino(tmp_path / "src")
    z = tmp_path / "modelo.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for f in p.rglob("*"):
            zf.write(f, f.relative_to(tmp_path / "src"))
    an = IM.analisar(z)
    try:
        assert an.tipo == "nnunet" and an.temporario is not None
        m = IM.preparar_nnunet(an.treinos[0], tmp_path / "modelos")
        assert m.rotulos[1] == "implante"
    finally:
        an.limpar()
    assert an.temporario is None


def test_zip_com_caminho_para_fora_e_recusado(tmp_path):
    z = tmp_path / "mau.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../fora.txt", "x")
    with pytest.raises(X.Erro):
        IM.analisar(z)


def test_varios_canais_e_recusado(tmp_path):
    t = IM.ler_treino(_treino(tmp_path, canais={"0": "T2", "1": "ADC"}))
    with pytest.raises(IM.ErroImportar, match="canais"):
        IM.preparar_nnunet(t, tmp_path / "modelos")


def test_pasta_com_manifesto_do_ipe(tmp_path):
    origem = X.criar_exemplo(tmp_path / "exemplo")
    an = IM.analisar(origem)
    assert an.tipo == "ipe"
    m = IM.copiar_modelo_ipe(an.raiz, tmp_path / "modelos")
    assert (tmp_path / "modelos" / m.id / X.ARQ_MANIFESTO).is_file()


def test_nada_reconhecido_explica_o_que_aceita(tmp_path):
    (tmp_path / "x.txt").write_text("oi")
    with pytest.raises(IM.ErroImportar, match="dataset.json"):
        IM.analisar(tmp_path)


def test_comando_usa_o_python_da_segmentacao(tmp_path, monkeypatch):
    t = IM.ler_treino(_treino(tmp_path / "r"))
    m = IM.preparar_nnunet(t, tmp_path / "modelos")
    import ipe.ai.totalseg as TS
    monkeypatch.setattr(TS, "python_do_ambiente", lambda settings=None: None)
    with pytest.raises(X.Erro, match="Instalar a segmentação"):
        X._comando(m, tmp_path / "trab")
    monkeypatch.setattr(TS, "python_do_ambiente", lambda settings=None: Path("/py/bin/python"))
    cmd = X._comando(m, tmp_path / "trab")
    assert cmd[0] == str(Path("/py/bin/python")) and cmd[2] == str(tmp_path / "trab" / "entrada")


def test_script_gerado_roda_o_nnunet(tmp_path):
    """Roda o rodar_nnunet.py com um nnU-Net de mentira: confere a chamada e a saída no contrato."""
    t = IM.ler_treino(_treino(tmp_path / "r", folds=("all",)))
    m = IM.preparar_nnunet(t, tmp_path / "modelos")
    falso = tmp_path / "falso"
    (falso / "nnunetv2" / "inference").mkdir(parents=True)
    (falso / "torch").mkdir()
    (falso / "torch" / "__init__.py").write_text(
        "class _D:\n    def __init__(self, t): self.type = t\n"
        "def device(t): return _D(t)\n"
        "class cuda:\n    @staticmethod\n    def is_available(): return False\n"
        "class backends:\n    mps = None\n"
        "def set_num_threads(n): pass\n")
    (falso / "nnunetv2" / "__init__.py").write_text("")
    (falso / "nnunetv2" / "inference" / "__init__.py").write_text("")
    (falso / "nnunetv2" / "inference" / "predict_from_raw_data.py").write_text(
        "import json, pathlib\n"
        "class nnUNetPredictor:\n"
        "    def __init__(self, **kw): self.kw = kw\n"
        "    def initialize_from_trained_model_folder(self, pasta, use_folds, checkpoint_name):\n"
        "        assert pathlib.Path(pasta, 'plans.json').is_file()\n"
        "        self.args = dict(pasta=pasta, folds=list(use_folds), ck=checkpoint_name)\n"
        "    def predict_from_files(self, entradas, saidas, **kw):\n"
        "        pathlib.Path(saidas[0] + '.nii.gz').write_bytes(b'seg')\n"
        "        pathlib.Path(saidas[0] + '.json').write_text(json.dumps(self.args))\n")
    ent, sai = tmp_path / "trab" / "entrada", tmp_path / "trab" / "saida"
    ent.mkdir(parents=True)
    (ent / "imagem_0000.nii.gz").write_bytes(b"img")
    r = subprocess.run([sys.executable, str(m.pasta / "rodar_nnunet.py"), str(ent), str(sai), str(m.pasta)],
                       capture_output=True, text=True, env={"PYTHONPATH": str(falso), "IPE_NUCLEOS": "2"})
    assert r.returncode == 0, r.stderr
    assert (sai / "mascara.nii.gz").is_file() and "IPE_PROGRESSO 100" in r.stdout
    args = json.loads((sai / "mascara.json").read_text())
    assert args["folds"] == ["all"] and args["ck"] == "checkpoint_final.pth"


def test_menu_de_configuracoes_tem_os_modelos_externos():
    from ipe.ui import configuracoes as C
    itens = [x for nome, grupo in C.CATALOGO if nome == "CAD/IA" for x in grupo]
    alvos = [a for _t, a, _p in itens]
    assert "f:abrir_modelos_externos" in alvos and "f:importar_ia" in alvos
    from ipe.ui.main_window import MainWindow
    assert callable(getattr(MainWindow, "abrir_modelos_externos")) and callable(getattr(MainWindow, "importar_ia"))


def test_modelo_do_silicone_como_esta_no_drive(tmp_path):
    """A pasta do Filipe: silicone/nnUNetTrainer_250epochs__nnUNetPlans__3d_fullres (sem DatasetXXX acima), canal
    STIR, fold_0 com final e best, e um .tar.gz do Colab."""
    import tarfile
    raiz = tmp_path / "silicone"
    p = raiz / "nnUNetTrainer_250epochs__nnUNetPlans__3d_fullres"
    (p / "fold_0" / "validation").mkdir(parents=True)
    (p / "dataset.json").write_text(json.dumps({"channel_names": {"0": "STIR"}, "labels": {
        "background": 0, "implante": 1, "liquido_pericapsular": 2}, "numTraining": 29, "file_ending": ".nii.gz"}))
    (p / "plans.json").write_text("{}")
    (p / ".DS_Store").write_bytes(b"x")
    (p / "fold_0" / "checkpoint_final.pth").write_bytes(b"f")
    (p / "fold_0" / "checkpoint_best.pth").write_bytes(b"b")
    t = IM.analisar(p).treinos[0]
    assert t.trainer == "nnUNetTrainer_250epochs" and t.configuracao == "3d_fullres"
    assert t.folds == ["0"] and t.checkpoint == "checkpoint_final.pth"
    m = IM.preparar_nnunet(t, tmp_path / "modelos", nome="Implante de silicone (RM)")
    assert m.modalidades == ["MR"] and m.rotulos == {1: "implante", 2: "liquido_pericapsular"}
    assert not (m.pasta / "modelo" / p.name / "fold_0" / "checkpoint_best.pth").exists()
    tgz = tmp_path / "modelo_silicone_retreinado.tar.gz"
    with tarfile.open(tgz, "w:gz") as tf:
        tf.add(raiz, arcname="silicone")
    an = IM.analisar(tgz)
    try:
        assert an.tipo == "nnunet" and an.treinos[0].rotulos[2] == "liquido_pericapsular"
    finally:
        an.limpar()
