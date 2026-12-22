"""Importar uma IA para o Ipê (0.100.190) — Configurações ▸ CAD/IA ▸ Modelos externos ▸ Importar IA.

Aceita três coisas, numa pasta ou num ZIP:

1. **Modelo já no formato do Ipê**: tem `ipe-modelo.json` (o contrato de `ai/externos.py`). É copiado como está.
2. **Modelo nnU-Net v2 treinado**: a pasta do treino (`nnUNet_results/DatasetXXX_Nome/Trainer__Plans__config`,
   com `dataset.json`, `plans.json` e `fold_N/checkpoint_final.pth`), a pasta `DatasetXXX_Nome` (se tiver mais de
   uma configuração, escolhe-se uma) ou o ZIP do `nnUNetv2_export_model_to_zip`. O Ipê escreve o manifesto e um
   `rodar_nnunet.py` que roda no ambiente da segmentação (o mesmo do TotalSegmentator, que já tem o nnU-Net).
   Os rótulos vêm do `dataset.json`.
3. Qualquer outra coisa: erro dizendo o que falta.

O modelo importado vai para a pasta dos modelos externos (`modelos_externos/<id>`) e entra na lista; continua sendo
preciso **aceitar** (o administrador vê o comando) e ter os modelos externos ligados.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from ipe.ai import externos as X

log = logging.getLogger(__name__)

#: o nnU-Net novo grava .safetensors; o antigo, .pth (o final antes do best)
CHECKPOINTS = ("checkpoint_final.safetensors", "checkpoint_final.pth", "checkpoint_best.safetensors",
               "checkpoint_best.pth")
MAX_ZIP_IMPORTAR = 8 * 1024 ** 3


class ErroImportar(X.Erro):
    pass


@dataclass
class TreinoNnunet:
    """Uma configuração treinada do nnU-Net v2 (a pasta Trainer__Plans__config)."""
    pasta: Path
    dataset: str                 # "Dataset123_Implante"
    configuracao: str            # "3d_fullres"
    trainer: str
    folds: list = field(default_factory=list)       # ["0", "1", ...] ou ["all"]
    checkpoint: str = "checkpoint_final.pth"
    rotulos: dict = field(default_factory=dict)     # {1: "implante"}
    canais: dict = field(default_factory=dict)      # {"0": "CT"}

    @property
    def nome(self) -> str:
        return f"{self.dataset} · {self.configuracao}"


# ------------------------------------------------------------------ encontrar o que foi escolhido
def _folds(pasta: Path) -> tuple[list[str], str]:
    folds, ck = [], ""
    for d in sorted(pasta.glob("fold_*")):
        if not d.is_dir():
            continue
        for c in CHECKPOINTS:
            if (d / c).is_file():
                folds.append(d.name[5:])
                ck = ck or c
                break
    return folds, ck or CHECKPOINTS[0]


def ler_treino(pasta: Path) -> TreinoNnunet:
    pasta = Path(pasta)
    try:
        ds = json.loads((pasta / "dataset.json").read_text(encoding="utf-8"))
        json.loads((pasta / "plans.json").read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ErroImportar(f"falta {Path(e.filename).name} em {pasta}") from e
    except (OSError, ValueError) as e:
        raise ErroImportar(f"não consegui ler o dataset.json/plans.json de {pasta}: {e}") from e
    folds, ck = _folds(pasta)
    if not folds:
        raise ErroImportar(f"nenhum fold treinado em {pasta} (procurei fold_*/checkpoint_final.pth ou .safetensors)")
    # Trainer__Plans__config
    partes = pasta.name.split("__")
    trainer, config = (partes[0], partes[-1]) if len(partes) >= 3 else ("nnUNetTrainer", pasta.name)
    rot = {}
    for nome, v in (ds.get("labels") or {}).items():
        if isinstance(v, (list, tuple)):         # região (rótulos hierárquicos): usa o maior valor
            v = max(v) if v else 0
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        if n > 0:
            rot[n] = str(nome)[:64]
    canais = ds.get("channel_names") or ds.get("modality") or {}
    return TreinoNnunet(pasta, pasta.parent.name, config, trainer, folds, ck, rot,
                        {str(k): str(v) for k, v in canais.items()})


def procurar_treinos(raiz: Path, profundidade: int = 4) -> list[TreinoNnunet]:
    """Todas as configurações treinadas debaixo de `raiz` (ela mesma, o DatasetXXX ou o nnUNet_results)."""
    raiz = Path(raiz)
    achados: list[TreinoNnunet] = []

    def andar(p: Path, n: int):
        if (p / "dataset.json").is_file() and (p / "plans.json").is_file() and any(p.glob("fold_*")):
            try:
                achados.append(ler_treino(p))
            except ErroImportar:
                pass
            return
        if n <= 0:
            return
        try:
            filhos = sorted(x for x in p.iterdir() if x.is_dir() and not x.name.startswith("."))
        except OSError:
            return
        for f in filhos:
            andar(f, n - 1)

    andar(raiz, profundidade)
    return achados


def _extrair_zip(zip_path: Path, destino: Path) -> Path:
    tam = zip_path.stat().st_size
    if tam > MAX_ZIP_IMPORTAR:
        raise ErroImportar("o ZIP passa de 8 GB")
    with zipfile.ZipFile(zip_path) as z:
        total = sum(i.file_size for i in z.infolist())
        if total > MAX_ZIP_IMPORTAR:
            raise ErroImportar("o ZIP aberto passaria de 8 GB")
        base = destino.resolve()
        for i in z.infolist():
            alvo = (destino / i.filename).resolve()
            if not str(alvo).startswith(str(base)) or i.filename.startswith(("/", "\\")):
                raise ErroImportar(f"o ZIP tem um caminho fora da pasta: {i.filename}")
        z.extractall(destino)
    return destino


def _extrair_tar(tar_path: Path, destino: Path) -> Path:
    """0.100.190: .tar.gz/.tgz (o que o Colab costuma gerar). Só arquivos e pastas, nada fora do destino."""
    import tarfile
    with tarfile.open(tar_path) as t:
        membros = t.getmembers()
        if sum(m.size for m in membros if m.isfile()) > MAX_ZIP_IMPORTAR:
            raise ErroImportar("o arquivo aberto passaria de 8 GB")
        base = destino.resolve()
        bons = []
        for m in membros:
            alvo = (destino / m.name).resolve()
            if not str(alvo).startswith(str(base)) or m.name.startswith(("/", "\\")):
                raise ErroImportar(f"o arquivo tem um caminho fora da pasta: {m.name}")
            if m.isfile() or m.isdir():
                bons.append(m)
        try:
            t.extractall(destino, members=bons, filter="data")
        except TypeError:                     # Python sem o filtro
            t.extractall(destino, members=bons)
    return destino


def _manifesto_em(raiz: Path) -> Path | None:
    if (raiz / X.ARQ_MANIFESTO).is_file():
        return raiz
    for p in sorted(raiz.glob(f"*/{X.ARQ_MANIFESTO}")):
        return p.parent
    return None


# ------------------------------------------------------------------ escrever o modelo do nnU-Net
RODAR_NNUNET = r'''"""Gerado pelo Ipê (Importar IA): roda um modelo nnU-Net v2 no contrato dos modelos externos.

uso: python rodar_nnunet.py <entrada> <saida> <pasta do modelo>
"""
import json
import os
import sys
from pathlib import Path


def progresso(p, texto):
    print(f"IPE_PROGRESSO {int(p)} {texto}", flush=True)


def main():
    entrada, saida, modelo = (Path(x) for x in sys.argv[1:4])
    cfg = json.loads((modelo / "ipe-nnunet.json").read_text(encoding="utf-8"))
    progresso(5, "Abrindo o nnU-Net")
    import torch
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor

    # 0.100.193: Configurações ▸ Desempenho ▸ GPU (IPE_DISPOSITIVO): auto/gpu = NVIDIA se houver; mps = Apple; cpu
    pedido = (os.environ.get("IPE_DISPOSITIVO") or "auto").lower()
    mps = getattr(torch.backends, "mps", None)
    if pedido in ("auto", "gpu") and torch.cuda.is_available():
        dev = torch.device("cuda")
    elif (pedido == "mps" or cfg.get("mps")) and pedido != "cpu" and mps is not None and mps.is_available():
        dev = torch.device("mps")
    else:
        dev = torch.device("cpu")
    n = int(os.environ.get("IPE_NUCLEOS") or 0)
    if n:
        torch.set_num_threads(n)
    img = entrada / "imagem_0000.nii.gz"
    if not img.is_file():
        print("entrada/imagem_0000.nii.gz não existe (o modelo espera um volume 3D)", file=sys.stderr)
        sys.exit(2)
    saida.mkdir(parents=True, exist_ok=True)
    folds = tuple(int(f) if str(f).isdigit() else str(f) for f in cfg["folds"])

    def rodar(dev):
        pred = nnUNetPredictor(tile_step_size=0.5, use_gaussian=True, use_mirroring=bool(cfg.get("espelhar", True)),
                               device=dev, verbose=False, verbose_preprocessing=False, allow_tqdm=False)
        progresso(15, f"Carregando o modelo ({len(cfg['folds'])} fold(s), {dev.type})")
        pred.initialize_from_trained_model_folder(str(modelo / cfg["pasta"]), use_folds=folds,
                                                  checkpoint_name=cfg["checkpoint"])
        progresso(30, "Segmentando" + (" na GPU" if dev.type != "cpu" else ""))
        pred.predict_from_files([[str(img)]], [str(saida / "mascara")], save_probabilities=False, overwrite=True,
                                num_processes_preprocessing=1, num_processes_segmentation_export=1)

    try:
        rodar(dev)
    except Exception as e:  # noqa: BLE001
        if dev.type == "cpu":
            raise
        print(f"a GPU falhou ({type(e).__name__}: {e}); de novo na CPU", file=sys.stderr)
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        rodar(torch.device("cpu"))
    if not (saida / "mascara.nii.gz").is_file():
        print("o nnU-Net terminou sem gravar saida/mascara.nii.gz", file=sys.stderr)
        sys.exit(3)
    progresso(100, "Pronto")


if __name__ == "__main__":
    main()
'''

def atualizar_script(pasta: Path) -> bool:
    """0.100.193: um modelo importado antes (com o rodar_nnunet.py de uma versão anterior) ganha o atual — o que
    respeita a GPU das Configurações. Só mexe no script que o próprio Ipê escreveu (há o ipe-nnunet.json)."""
    arq = Path(pasta) / "rodar_nnunet.py"
    try:
        if (Path(pasta) / "ipe-nnunet.json").is_file() and arq.is_file() and \
                arq.read_text(encoding="utf-8") != RODAR_NNUNET:
            arq.write_text(RODAR_NNUNET, encoding="utf-8")
            return True
    except OSError:
        log.debug("atualizar o rodar_nnunet.py", exc_info=True)
    return False


_MODALIDADES = {"CT": "CT", "CBCT": "CT", "MRI": "MR", "MR": "MR", "T1": "MR", "T2": "MR", "FLAIR": "MR",
                "ADC": "MR", "DWI": "MR", "STIR": "MR", "DIXON": "MR", "SWI": "MR", "PD": "MR", "DCE": "MR",
                "SUB": "MR", "TIRM": "MR", "PET": "PT", "PT": "PT", "US": "US", "MG": "MG", "CR": "CR", "DX": "DX"}


def _modalidades(canais: dict) -> list[str]:
    out = []
    for v in canais.values():
        chave = re.sub(r"[^A-Z0-9]", "", str(v).upper())
        for k, mod in _MODALIDADES.items():
            if chave.startswith(k) and mod not in out:
                out.append(mod)
                break
    return out


def _id_livre(base: str, destino_raiz: Path) -> str:
    base = re.sub(r"[^A-Za-z0-9_.-]+", "-", base).strip("-").lower()[:50] or "modelo"
    mid, n = base, 2
    while (destino_raiz / mid).exists():
        mid, n = f"{base}-{n}", n + 1
    return mid


def preparar_nnunet(t: TreinoNnunet, destino_raiz: Path, nome: str = "", mid: str = "",
                    folds: list | None = None, progresso=None) -> X.Manifesto:
    """Copia o treino para `destino_raiz/<id>/modelo` (só o que a inferência usa) e escreve o manifesto."""
    if len(t.canais) > 1:
        raise ErroImportar(f"o modelo pede {len(t.canais)} canais ({', '.join(t.canais.values())}); o Ipê entrega "
                           "uma série só — por enquanto só modelos de um canal")
    if "2d" in t.configuracao.lower():
        aviso_2d = " (configuração 2d: roda corte a corte no volume)"
    else:
        aviso_2d = ""
    folds = [str(f) for f in (folds or t.folds) if str(f) in t.folds] or t.folds
    destino_raiz.mkdir(parents=True, exist_ok=True)
    mid = mid or _id_livre(f"nnunet-{t.dataset}-{t.configuracao}", destino_raiz)
    pasta = destino_raiz / mid
    if pasta.exists():
        raise ErroImportar(f"já existe um modelo com o id {mid}")
    modelo = pasta / "modelo" / t.pasta.name
    modelo.mkdir(parents=True)
    for arq in ("dataset.json", "plans.json", "dataset_fingerprint.json"):
        if (t.pasta / arq).is_file():
            shutil.copy2(t.pasta / arq, modelo / arq)
    for i, f in enumerate(folds):
        if progresso:
            progresso(int(100 * i / max(1, len(folds))), f"Copiando o fold {f}")
        (modelo / f"fold_{f}").mkdir()
        shutil.copy2(t.pasta / f"fold_{f}" / t.checkpoint, modelo / f"fold_{f}" / t.checkpoint)
    (pasta / "rodar_nnunet.py").write_text(RODAR_NNUNET, encoding="utf-8")
    (pasta / "ipe-nnunet.json").write_text(json.dumps(
        {"pasta": f"modelo/{t.pasta.name}", "folds": folds, "checkpoint": t.checkpoint, "espelhar": True,
         "mps": False}, indent=2), encoding="utf-8")
    d = {
        "contrato": X.CONTRATO, "id": mid, "nome": (nome or t.dataset)[:80], "tipo": "local", "versao": "",
        "autor": "", "formato": "nifti", "pesquisa": True, "tempo_max_min": 60,
        "descricao": (f"Modelo nnU-Net v2 importado: {t.dataset}, {t.configuracao}, {t.trainer}, "
                      f"fold(s) {', '.join(folds)}{aviso_2d}.")[:500],
        "modalidades": _modalidades(t.canais),
        "rotulos": {str(k): v for k, v in sorted(t.rotulos.items())},
        "comando": ["{python_ia}", "{modelo}/rodar_nnunet.py", "{entrada}", "{saida}", "{modelo}"],
    }
    (pasta / X.ARQ_MANIFESTO).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    if progresso:
        progresso(100, "Pronto")
    return X.ler_manifesto(pasta)


def copiar_modelo_ipe(origem: Path, destino_raiz: Path) -> X.Manifesto:
    m = X.ler_manifesto(origem)
    destino_raiz.mkdir(parents=True, exist_ok=True)
    try:
        origem.resolve().relative_to(destino_raiz.resolve())
        return m                                  # já está na pasta dos modelos
    except ValueError:
        pass
    mid = _id_livre(m.id, destino_raiz)
    shutil.copytree(origem, destino_raiz / mid)
    if mid != m.id:
        arq = destino_raiz / mid / X.ARQ_MANIFESTO
        d = json.loads(arq.read_text(encoding="utf-8"))
        d["id"] = mid
        arq.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    return X.ler_manifesto(destino_raiz / mid)


@dataclass
class Analise:
    """O que foi achado no que a pessoa escolheu."""
    tipo: str                                    # "ipe" | "nnunet"
    raiz: Path
    treinos: list = field(default_factory=list)
    manifesto: X.Manifesto | None = None
    temporario: Path | None = None

    def limpar(self) -> None:
        if self.temporario is not None:
            shutil.rmtree(self.temporario, ignore_errors=True)
            self.temporario = None


def analisar(caminho) -> Analise:
    """Olha a pasta ou o ZIP escolhido e diz o que é."""
    p = Path(caminho)
    temp = None
    if p.is_file():
        import tarfile
        eh_zip = zipfile.is_zipfile(p)
        if not eh_zip and not tarfile.is_tarfile(p):
            raise ErroImportar("escolha uma pasta, um .zip ou um .tar.gz")
        temp = Path(tempfile.mkdtemp(prefix="ipe_importar_"))
        try:
            (_extrair_zip if eh_zip else _extrair_tar)(p, temp)
        except Exception:
            shutil.rmtree(temp, ignore_errors=True)
            raise
        p = temp
    if not p.is_dir():
        raise ErroImportar(f"{caminho} não existe")
    pm = _manifesto_em(p)
    if pm is not None:
        try:
            return Analise("ipe", pm, manifesto=X.ler_manifesto(pm), temporario=temp)
        except X.Erro as e:
            if temp:
                shutil.rmtree(temp, ignore_errors=True)
            raise ErroImportar(f"o {X.ARQ_MANIFESTO} tem um problema: {e}") from e
    treinos = procurar_treinos(p)
    if treinos:
        return Analise("nnunet", p, treinos=treinos, temporario=temp)
    if temp:
        shutil.rmtree(temp, ignore_errors=True)
    raise ErroImportar(
        f"não reconheci um modelo aqui. O Ipê importa: (1) uma pasta ou ZIP com {X.ARQ_MANIFESTO}; (2) um modelo "
        "nnU-Net v2 treinado — a pasta com dataset.json, plans.json e fold_N/checkpoint_final.pth, a pasta "
        "DatasetXXX acima dela, ou o ZIP do nnUNetv2_export_model_to_zip.")
