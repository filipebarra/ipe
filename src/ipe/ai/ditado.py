"""Ditado do laudo (0.100.171): a fala vira texto no laudo, com o Whisper rodando neste computador.

Pedido dele (04/12/2026), depois de ver os projetos do hackathon da RSNA 2026: *"faça então faster-whisper"* — para
quem não tem placa de vídeo. Decisões:

- **faster-whisper** (CTranslate2, int8 na CPU): o mesmo modelo do Whisper da OpenAI, mais leve e mais rápido em
  CPU; o áudio não sai do computador (sem internet depois de instalado).
- Ambiente **só dele** (`venv_ditado`, ~300 MB sem o modelo: não precisa do PyTorch), criado pelo instalador dos
  extras, como o do elastix.
- Dois modelos: **small** (padrão, ~460 MB, para máquina modesta) e **large-v3-turbo** (~1,6 GB, acerta mais os
  termos técnicos). A escolha fica em `ditado.modelo`.
- O trabalhador (`ditado_trabalhador.py`) grava do microfone (sounddevice/PortAudio) e carrega o modelo **ao mesmo
  tempo**; ao parar, transcreve. O Qt do pacote não leva o QtMultimedia, por isso a gravação é no trabalhador.
- Um **prompt inicial** com o vocabulário do exame (BI-RADS, PI-RADS, espiculado…) ajuda o modelo a acertar os
  termos e as siglas.

Sem Qt.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

CHAVE_MODELO = "ditado.modelo"
CHAVE_IDIOMA = "ditado.idioma"             # "" = o idioma do programa
#: nome → (repositório no Hugging Face, tamanho aproximado, rótulo)
MODELOS = {
    "small": ("Systran/faster-whisper-small", "~460 MB", "small — rápido, para qualquer computador"),
    "turbo": ("mobiuslabsgmbh/faster-whisper-large-v3-turbo", "~1,6 GB",
              "large-v3-turbo — acerta mais os termos, mais lento na CPU"),
}
PADRAO = "small"
#: o passo do instalador dos extras que baixa cada modelo
PASSO = {"small": "ditado", "turbo": "ditado_turbo"}

#: vocabulário que vai no prompt inicial (o Whisper usa até ~220 tokens; o fim é o que mais pesa)
VOCAB_GERAL = ("Laudo de radiologia. Sem alterações. Ponto. Vírgula. Parágrafo. Contraste, realce, hipodenso, "
               "hiperdenso, hipersinal, hipossinal, hipoecoico, hiperecoico, linfonodo, milímetros, centímetros.")
VOCAB = {
    "MG": "Mamografia. BI-RADS, categoria, mamas, quadrante superolateral, QSL, QSM, QIL, QIM, retroareolar, "
          "nódulo, assimetria focal, distorção arquitetural, microcalcificações pleomórficas, espiculado, "
          "circunscrito, mamas heterogeneamente densas, composição, prolongamento axilar.",
    "MR_MAMA": "Ressonância de mama. BI-RADS, realce não nodular, realce de fundo do parênquima, curva tipo II, "
               "washout, platô, nódulo espiculado, implante de silicone, ruptura intracapsular, sinal do linguine.",
    "MR_PROSTATA": "Ressonância de próstata. PI-RADS, zona periférica, zona de transição, difusão, ADC, "
                   "realce precoce, extensão extraprostática, vesículas seminais, PSA, densidade do PSA.",
    "US": "Ultrassonografia. BI-RADS, TI-RADS, hipoecoico, sombra acústica posterior, reforço acústico, "
          "Doppler, vascularização, paralelo à pele, margens não circunscritas, linfonodo com hilo preservado.",
    "CT": "Tomografia computadorizada. Unidades Hounsfield, atenuação, fase portal, fase arterial, nódulo "
          "pulmonar, vidro fosco, consolidação, derrame pleural, linfonodomegalia, RECIST.",
    "MR": "Ressonância magnética. T1, T2, FLAIR, difusão, ADC, realce pelo gadolínio, hipersinal em T2, "
          "efeito de massa, substância branca.",
    "PT": "PET-CT. FDG, SUV máximo, hipermetabolismo, captação fisiológica, Deauville, carga metabólica.",
}


# ------------------------------------------------------------------ onde mora
def pasta_ambiente() -> Path:
    from ipe.ai import totalseg as TS
    return TS.pasta_base() / "venv_ditado"


def python_do_ambiente() -> Path | None:
    env = os.environ.get("IPE_DITADO_PYTHON")
    if env and Path(env).is_file():
        return Path(env)
    base = pasta_ambiente()
    return next((c for c in (base / "Scripts" / "python.exe", base / "bin" / "python") if c.is_file()), None)


def pasta_modelo(nome: str) -> Path:
    from ipe.ai import extras as EX
    return EX.pasta_pesos() / "whisper" / nome


def modelo_baixado(nome: str) -> bool:
    p = pasta_modelo(nome)
    return (p / "model.bin").is_file() and (p / "config.json").is_file()


def modelo_escolhido(settings=None) -> str:
    try:
        v = str(settings.get(CHAVE_MODELO, PADRAO) or PADRAO) if settings is not None else PADRAO
    except Exception:  # noqa: BLE001
        v = PADRAO
    return v if v in MODELOS else PADRAO


def falta(settings=None, nome: str | None = None) -> str:
    """O que falta para ditar com o modelo (vazio = pronto)."""
    nome = nome or modelo_escolhido(settings)
    if python_do_ambiente() is None:
        return "falta o ambiente do ditado (faster-whisper)"
    if not modelo_baixado(nome):
        return f"falta o modelo do Whisper {nome} ({MODELOS[nome][1]})"
    return ""


def idioma(settings=None) -> str:
    """O código do idioma para o Whisper ("pt", "en", "es"): o escolhido ou o do programa."""
    v = ""
    try:
        v = str(settings.get(CHAVE_IDIOMA, "") or "") if settings is not None else ""
    except Exception:  # noqa: BLE001
        v = ""
    if not v:
        try:
            from ipe.core import i18n
            v = i18n.current()
        except Exception:  # noqa: BLE001
            v = "pt"
    return (v or "pt").split("-")[0].lower()[:2] or "pt"


# ------------------------------------------------------------------ o prompt
def chave_vocab(info: dict | None) -> str:
    """Qual vocabulário usar pelo exame (modalidades e descrição)."""
    info = info or {}
    mods = str(info.get("modalities") or "").upper()
    desc = str(info.get("description") or "").upper()
    if "MG" in mods:
        return "MG"
    if "PT" in mods:
        return "PT"
    if "MR" in mods:
        if "MAMA" in desc or "BREAST" in desc:
            return "MR_MAMA"
        if "PROST" in desc:
            return "MR_PROSTATA"
        return "MR"
    if "US" in mods:
        return "US"
    if "CT" in mods:
        return "CT"
    return ""


def prompt_inicial(info: dict | None = None, extra: str = "") -> str:
    """Geral + o do exame + termos extras (do fim do texto do laudo, por exemplo): o fim pesa mais."""
    partes = [VOCAB_GERAL]
    k = chave_vocab(info)
    if k:
        partes.append(VOCAB[k])
    if extra:
        partes.append(extra.strip()[-300:])
    return " ".join(partes)


# ------------------------------------------------------------------ o trabalhador
def caminho_do_trabalhador() -> Path:
    perto = Path(__file__).with_name("ditado_trabalhador.py")
    if perto.is_file():
        return perto
    from ipe.core.runtime import resource_dir
    return resource_dir() / "ai" / "ditado_trabalhador.py"


def comando(settings=None, info: dict | None = None, extra: str = "", arquivo: str = "") -> list[str]:
    """[python, trabalhador, args…]. `arquivo`: transcreve um WAV em vez de gravar do microfone."""
    py = python_do_ambiente()
    if py is None:
        raise RuntimeError(falta(settings))
    nome = modelo_escolhido(settings)
    cmd = [str(py), str(caminho_do_trabalhador()), "--modelo", str(pasta_modelo(nome)),
           "--idioma", idioma(settings), "--prompt", prompt_inicial(info, extra)]
    if arquivo:
        cmd += ["--arquivo", arquivo]
    return cmd


def ler_saida(linhas: str) -> dict:
    """A última linha JSON do trabalhador ({"texto": …} ou {"erro": …})."""
    for linha in reversed((linhas or "").splitlines()):
        linha = linha.strip()
        if linha.startswith("{"):
            try:
                return json.loads(linha)
            except ValueError:
                continue
    return {"erro": (linhas or "").strip()[-400:] or "o ditado terminou sem resposta"}


def juntar(antes: str, novo: str, depois: str = "") -> str:
    """O texto a inserir no cursor: espaço antes quando a palavra anterior está colada, e inicial maiúscula
    depois de ponto ou no começo de linha."""
    novo = (novo or "").strip()
    if not novo:
        return ""
    fim = antes[-1:] if antes else "\n"
    if fim in "\n" or antes.rstrip()[-1:] in ".!?:":
        novo = novo[0].upper() + novo[1:]
    if fim not in " \n\t(":
        novo = " " + novo
    if depois[:1] and depois[:1] not in " \n\t.,;:)":
        novo += " "
    return novo
