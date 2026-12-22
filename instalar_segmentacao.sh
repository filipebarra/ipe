#!/usr/bin/env bash
# Linux: o mesmo do instalar_segmentacao.bat — ambiente próprio com PyTorch (CPU) e TotalSegmentator.
set -e
unset PYTHONHOME PYTHONPATH PYTHONSTARTUP VIRTUAL_ENV   # 0.99.69: variáveis de outro Python quebram o novo
if [ "$(uname)" = "Darwin" ]; then                  # 0.100.24: no macOS os dados ficam em Application Support
  BASE="$HOME/Library/Application Support/DicomViewer/segmentacao"
else
  BASE="${XDG_DATA_HOME:-$HOME/.local/share}/DicomViewer/segmentacao"
fi
VENV="$BASE/venv"
export TOTALSEG_HOME_DIR="$BASE/pesos"
# 0.100.22: o TotalSegmentator e o PyTorch atuais pedem Python 3.10 ou mais novo. Em sistemas
# antigos (Ubuntu 20.04 traz o 3.8) o python3 não serve: procura outro e, se não houver, baixa
# um Python próprio com o uv (não mexe no Python do sistema).
case "${1:-${IPE_LANG:-${LANG:-pt}}}" in
  en*) M_PROCURA="Looking for Python 3.10 or newer..."; M_USA="Using"; M_BAIXA="No suitable Python found: downloading Python 3.12 (uv)..."
       M_VELHO="The existing environment uses an old Python: rebuilding it."
       M_FALTA="Could not get Python 3.10+. Install it (for example: conda create -n ipe python=3.12) and run again with: PYTHON=/path/to/python $0" ;;
  es*) M_PROCURA="Buscando Python 3.10 o más nuevo..."; M_USA="Usando"; M_BAIXA="No hay un Python adecuado: descargando Python 3.12 (uv)..."
       M_VELHO="El entorno existente usa un Python antiguo: se rehace."
       M_FALTA="No se pudo obtener Python 3.10+. Instálelo (por ejemplo: conda create -n ipe python=3.12) y ejecute de nuevo con: PYTHON=/ruta/al/python $0" ;;
  *)   M_PROCURA="Procurando Python 3.10 ou mais novo..."; M_USA="Usando"; M_BAIXA="Não há Python adequado: baixando o Python 3.12 (uv)..."
       M_VELHO="O ambiente existente usa um Python antigo: refazendo."
       M_FALTA="Não consegui um Python 3.10+. Instale um (por exemplo: conda create -n ipe python=3.12) e rode de novo com: PYTHON=/caminho/do/python $0" ;;
esac
serve() { "$1" -c 'import sys, venv, ensurepip; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 13) else 1)' >/dev/null 2>&1; }
if [ -x "$VENV/bin/python" ] && ! serve "$VENV/bin/python"; then
  echo "$M_VELHO"; rm -rf "$VENV"
fi
if [ ! -x "$VENV/bin/python" ]; then
  echo "$M_PROCURA"
  PY=""
  for c in "$PYTHON" python3.12 python3.11 python3.13 python3.10 python3 python; do
    [ -n "$c" ] || continue
    if command -v "$c" >/dev/null 2>&1 && serve "$c"; then PY="$c"; break; fi
  done
  if [ -n "$PY" ]; then
    echo "$M_USA $("$PY" --version 2>&1) ($(command -v "$PY"))"
    "$PY" -m venv "$VENV"
  else
    echo "$M_BAIXA"
    UV="$(command -v uv || true)"
    if [ -z "$UV" ]; then
      export UV_INSTALL_DIR="$BASE/uv" UV_NO_MODIFY_PATH=1
      if command -v curl >/dev/null 2>&1; then curl -LsSf https://astral.sh/uv/install.sh | sh
      elif command -v wget >/dev/null 2>&1; then wget -qO- https://astral.sh/uv/install.sh | sh
      fi || true
      UV="$BASE/uv/uv"
    fi
    if [ ! -x "$UV" ] || ! UV_PYTHON_INSTALL_DIR="$BASE/python" "$UV" venv --seed --python 3.12 "$VENV"; then
      echo "$M_FALTA" >&2; exit 1
    fi
  fi
fi
# 0.100.188 (relato de um Mac M4, "module 'torch.jit' has no attribute 'interface'"): o PyTorch 2.15+ tirou o
# TorchScript do torch.jit e o timm/nnU-Net do TotalSegmentator ainda usa. Fica no 2.14 (torchvision 0.29) até isso
# mudar. O pip tenta mais vezes cada download, e o PyTorch é conferido de verdade.
export PIP_RETRIES=10 PIP_DEFAULT_TIMEOUT=120
"$VENV/bin/python" -m pip install --upgrade pip
# 0.100.82: torch e torchvision juntos, do mesmo índice. O torchvision entra por tabela (nnU-Net -> timm); vindo
# do PyPI, é feito para outro PyTorch e tudo cai em "operator torchvision::nms does not exist".
if [ "$(uname)" = "Darwin" ]; then                  # no macOS o PyTorch do PyPI já é o certo (CPU e GPU da Apple)
  INDICE=""
else
  # 0.100.193: com placa NVIDIA (nvidia-smi), o PyTorch com CUDA da versão que o driver aceita — as IAs rodam na GPU
  # (Configurações ▸ Desempenho). Sem placa, ou com IPE_TORCH_CPU=1, o de CPU, como antes.
  CUDA="$("$VENV/bin/python" -c "import os, re, shutil, subprocess as s; o = s.run(['nvidia-smi'], capture_output=True, text=True).stdout if shutil.which('nvidia-smi') and not os.environ.get('IPE_TORCH_CPU') else ''; m = re.search(r'CUDA Version: (\d+)\.(\d+)', o); v = (int(m[1]), int(m[2])) if m else None; L = [((13, 0), 'cu130'), ((12, 8), 'cu128'), ((12, 6), 'cu126'), ((12, 4), 'cu124'), ((12, 1), 'cu121'), ((11, 8), 'cu118')]; print(next((c for t, c in L if v and v >= t), 'cpu'))" 2>/dev/null || echo cpu)"
  INDICE="--index-url https://download.pytorch.org/whl/$CUDA"
  if [ "$CUDA" != "cpu" ]; then
    echo "Placa NVIDIA encontrada: PyTorch com GPU ($CUDA). O download é maior (alguns GB)."
    # um PyTorch de CPU já instalado não é trocado pelo pip sozinho
    if "$VENV/bin/python" -c "import torch, sys; sys.exit(0 if torch.version.cuda is None else 1)" >/dev/null 2>&1; then
      "$VENV/bin/python" -m pip uninstall -y torch torchvision >/dev/null 2>&1 || true
    fi
  fi
fi
# conferência do PyTorch inteiro: abre, tem o torch.jit completo, faz uma conta e o par com o torchvision fecha
TESTE="import torch, torchvision; torch.jit.interface; torch.jit.script; (torch.ones(3) @ torch.ones(3)).item(); torchvision.ops.nms(torch.zeros((1, 4)), torch.zeros(1), 0.5); mps = getattr(torch.backends, 'mps', None); print('PyTorch', torch.__version__, '+ torchvision', torchvision.__version__, 'ok', '(Apple MPS: ' + ('sim' if mps is not None and mps.is_available() else 'não') + ')' if mps is not None else '')"
# PyTorch quebrado (download cortado): apaga o que sobrou, sem o cache do pip, e baixa de novo
refazer_torch() {
  echo "PyTorch que não serve (versão nova demais ou download incompleto): apagando e instalando o certo..."
  "$VENV/bin/python" -m pip cache purge >/dev/null 2>&1 || true
  "$VENV/bin/python" -m pip uninstall -y torch torchvision >/dev/null 2>&1 || true
  SITE="$("$VENV/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
  rm -rf "$SITE"/torch "$SITE"/torch-*.dist-info "$SITE"/torchvision "$SITE"/torchvision-*.dist-info "$SITE"/functorch "$SITE"/torchgen
  "$VENV/bin/python" -m pip install --no-cache-dir "torch>=2.4,<2.15" "torchvision<0.30" $INDICE
}
if ! "$VENV/bin/python" -m pip install "torch>=2.4,<2.15" "torchvision<0.30" $INDICE; then
  refazer_torch
fi
if ! "$VENV/bin/python" -c "$TESTE"; then
  refazer_torch
  "$VENV/bin/python" -c "$TESTE" || { echo "O PyTorch continua sem abrir. Confira a internet (download.pytorch.org, pypi.org, files.pythonhosted.org) e rode de novo." >&2; exit 1; }
fi
if [ "${CUDA:-cpu}" != "cpu" ]; then
  "$VENV/bin/python" -c "import torch; print('GPU NVIDIA:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'não abriu (driver?) — as IAs rodam na CPU')" || true
fi
TRAVA="$BASE/travar-torch.txt"
"$VENV/bin/python" -c "import importlib.metadata as m; print('torch=='+m.version('torch')); print('torchvision=='+m.version('torchvision'))" > "$TRAVA"
"$VENV/bin/python" -m pip install "TotalSegmentator>=2.18" -c "$TRAVA"
if ! "$VENV/bin/python" -c "$TESTE"; then         # o TotalSegmentator pode ter trocado um dos dois
  refazer_torch
  "$VENV/bin/python" -c "$TESTE"
fi
for t in total_fast total_fast_mr liver_segments liver_segments_mr vertebrae_mr vertebrae_body total_mr head_glands_cavities headneck_bones_vessels craniofacial_structures head_muscles headneck_muscles total lung_nodules trunk_cavities; do
  "$VENV/bin/totalseg_download_weights" -t "$t"
done
# SynthSeg pela DIPY (encéfalo: Evans, 3º ventrículo, ângulo calosal, hipocampos)
"$VENV/bin/python" -m pip install "dipy>=1.12" -c "$TRAVA"
DIPY_HOME="$BASE/pesos/dipy" "$VENV/bin/python" -c "from dipy.data import get_fnames; print(get_fnames(name='synthseg_torch_weights'))"
# SynthSR (0.100.23): T1 sintético de 1 mm; pesos originais (53 MB). Se falhar, o programa baixa no primeiro uso.
"$VENV/bin/python" -c "import os,sys,urllib.request as u; d=os.path.join(sys.argv[1],'pesos','synthsr'); os.makedirs(d,exist_ok=True); a=os.path.join(d,'SynthSR_v10_210712.h5'); os.path.getsize(a) if os.path.isfile(a) and os.path.getsize(a)>50000000 else u.urlretrieve('https://github.com/BBillot/SynthSR/raw/main/models/SynthSR_v10_210712.h5',a); print('SynthSR ok')" "$BASE" || echo "SynthSR: o modelo nao baixou agora; o programa tenta de novo no primeiro uso."
"$VENV/bin/python" -c "import torch, totalsegmentator, dipy; print('ok', torch.__version__, dipy.__version__)"
echo "Pronto: $BASE"
