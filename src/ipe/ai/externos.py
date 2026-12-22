"""Modelos de IA de terceiros dentro do Ipê (0.100.179).

Pergunta de um tester: *"Is there a way for developers to add their own models and visualize their outputs inside
Ipê?"*. Pedido dele (08/12/2026): fazer as três etapas, com avisos de segurança na terceira.

1. **Ver o resultado** de um modelo rodado por fora: o Ipê abre a máscara (NIfTI ou PNG) e os achados (JSON) sobre a
   série e grava no exame como SEG e SR — aparecem no CAD/IA, no 3D, no Ipê Web e vão ao PACS como as nossas IAs.
2. **Modelo local**: uma pasta com um manifesto (`ipe-modelo.json`). O Ipê grava a série em `entrada/`, roda o
   comando do manifesto (ou um contêiner Docker, sem rede) e lê `saida/` — o mesmo contrato da etapa 1.
3. **Modelo remoto**: um servidor HTTPS recebe a entrada (um ZIP, **sem nada que identifique o paciente**) e devolve a
   saída (outro ZIP). Desligado por padrão, só HTTPS (HTTP só para o próprio computador), um aviso que diz para onde
   vão as imagens antes do primeiro envio de cada modelo, e o registro de cada envio.

Segurança (valem para as etapas 2 e 3):
- **desligado por padrão**: só quem pode configurar (administrador) liga e cadastra modelos;
- **confiança por modelo**: o comando/endereço é mostrado e aceito uma vez; se o manifesto mudar, pergunta de novo;
- a entrada nunca leva nome, ID, datas ou UIDs (NIfTI/PNG + `info.json`); o DICOM original só vai a modelo local;
- a saída é lida como dados (NIfTI, PNG, JSON) — nada do que o modelo devolve é executado; o ZIP do servidor é
  conferido (sem caminhos para fora da pasta, tamanho máximo).

Contrato (versão 1) — o que o modelo recebe e devolve:

    entrada/
      info.json            modalidade, tipo (3d|2d), forma, espaçamento, afim RAS, a lista das imagens (2D)
      imagem_0000.nii.gz   (3D, formato nifti) o volume em valores reais (HU na TC) — nome do nnU-Net
      imagens/img_0001_0000.nii.gz  ou  imagens/img_0001.png   (2D, uma por imagem)
      dicom/               (formato dicom, só modelo local) os arquivos originais da série
    saida/
      mascara.nii.gz       (3D) mapa de rótulos (0 = fundo) — na mesma grade ou em qualquer grade com afim válida
      mascaras/img_0001.png  ou  .nii.gz   (2D) um mapa de rótulos por imagem
      achados.json         opcional: {"rotulos": {"1": "fígado"}, "achados": [...], "medidas": [...], "resumo": "…"}

Um achado: {"rotulo": "nódulo", "probabilidade": 0.83, "tipo": "ponto|caixa|contorno|texto", e a posição:
"voxel": [i, j, k] | "mm": [x, y, z] (LPS) | "pixel": [x, y] + "imagem": "img_0001" | "caixa": [i0, j0, k0, i1, j1, k1]
ou [x0, y0, x1, y1] (+ "imagem") | "contorno": [[x, y], …] + "k" ou "imagem"}.

Sem Qt (o servidor central usa o mesmo código pelo Ipê Web).
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

CONTRATO = 1
ARQ_MANIFESTO = "ipe-modelo.json"
CHAVE_LIGADO = "ia.externos.ligado"            # bool (padrão: desligado)
CHAVE_REMOTOS = "ia.externos.remotos"          # bool: deixa os remotos (etapa 3) rodarem (padrão: desligado)
CHAVE_MODELOS = "ia.externos.modelos"          # [{"pasta": "..."} | {manifesto remoto completo}]
CHAVE_CONFIADOS = "ia.externos.confiados"      # {id: impressão do manifesto aceita}
CHAVE_TOKENS = "ia.externos.tokens"            # {id: token do servidor remoto}
TIPOS = ("local", "docker", "remoto")
FORMATOS = ("nifti", "png", "dicom")
MODALIDADES_2D = {"MG", "CR", "DX", "US", "XA", "RF", "IO", "PX", "OT", "SC", "ES", "XC", "GM", "OP"}
MIN_CORTES_3D = 5
SERIE_SEG, SERIE_SR = 9301, 9302
MAX_ZIP = 2 * 1024 ** 3
TEMPO_PADRAO_MIN = 30
PALETA = [(255, 80, 80), (80, 200, 255), (120, 230, 90), (255, 200, 60), (220, 120, 255), (255, 140, 40),
          (60, 220, 200), (255, 110, 190)]


class Erro(RuntimeError):
    """O modelo não rodou ou devolveu algo que o Ipê não aceita (a mensagem vai para a tela)."""


class Cancelado(Erro):
    pass


# ================================================================== manifesto
@dataclass
class Manifesto:
    id: str
    nome: str
    tipo: str = "local"
    versao: str = ""
    autor: str = ""
    descricao: str = ""
    modalidades: list = field(default_factory=list)       # vazio = todas
    min_imagens: int = 1
    formato: str = "nifti"
    comando: list = field(default_factory=list)            # local
    docker: dict = field(default_factory=dict)             # {"imagem": "...", "gpu": false, "rede": false}
    url: str = ""                                          # remoto
    tempo_max_min: float = TEMPO_PADRAO_MIN
    rotulos: dict = field(default_factory=dict)            # {1: "fígado"}
    cores: dict = field(default_factory=dict)              # {1: (r, g, b)}
    pesquisa: bool = True                                  # "uso em pesquisa" (aviso na tela)
    pasta: Path | None = None

    def impressao(self) -> str:
        """O que a confiança cobre: mudou o comando, a imagem Docker, o endereço ou a pasta, pergunta de novo."""
        d = {"tipo": self.tipo, "comando": self.comando, "docker": self.docker, "url": self.url,
             "pasta": str(self.pasta or ""), "formato": self.formato}
        return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:24]

    def para_dict(self) -> dict:
        d = {"contrato": CONTRATO, "id": self.id, "nome": self.nome, "tipo": self.tipo, "versao": self.versao,
             "autor": self.autor, "descricao": self.descricao, "modalidades": self.modalidades,
             "min_imagens": self.min_imagens, "formato": self.formato, "tempo_max_min": self.tempo_max_min,
             "rotulos": {str(k): v for k, v in self.rotulos.items()},
             "cores": {str(k): list(v) for k, v in self.cores.items()}, "pesquisa": self.pesquisa}
        if self.tipo == "local":
            d["comando"] = self.comando
        elif self.tipo == "docker":
            d["docker"] = self.docker
        else:
            d["url"] = self.url
        return d

    def destino(self) -> str:
        """Para a tela: para onde a série vai."""
        if self.tipo == "remoto":
            return urllib.parse.urlsplit(self.url).netloc or self.url
        if self.tipo == "docker":
            return f"Docker: {self.docker.get('imagem', '')}"
        return "este computador"


def _texto(v, n=200) -> str:
    return str(v or "").strip()[:n]


def de_dict(d: dict, pasta: Path | None = None) -> Manifesto:
    """Valida e monta o manifesto. Erro com uma mensagem clara quando falta algo."""
    if not isinstance(d, dict):
        raise Erro("o manifesto não é um objeto JSON")
    c = int(d.get("contrato", CONTRATO) or CONTRATO)
    if c > CONTRATO:
        raise Erro(f"o manifesto pede o contrato {c}; esta versão do Ipê conhece até o {CONTRATO}")
    mid = "".join(ch for ch in _texto(d.get("id"), 64) if ch.isalnum() or ch in "-_.")
    nome = _texto(d.get("nome") or d.get("name"), 80)
    if not mid or not nome:
        raise Erro("o manifesto precisa de \"id\" e \"nome\"")
    tipo = _texto(d.get("tipo") or d.get("type") or "local", 20).lower()
    if tipo not in TIPOS:
        raise Erro(f"tipo \"{tipo}\" desconhecido (use local, docker ou remoto)")
    formato = _texto(d.get("formato") or d.get("input_format") or "nifti", 10).lower()
    if formato not in FORMATOS:
        raise Erro(f"formato \"{formato}\" desconhecido (use nifti, png ou dicom)")
    if tipo == "remoto" and formato == "dicom":
        raise Erro("modelo remoto não recebe DICOM (o cabeçalho identifica o paciente): use nifti ou png")
    m = Manifesto(mid, nome, tipo, _texto(d.get("versao") or d.get("version"), 40), _texto(d.get("autor") or d.get("author"), 80),
                  _texto(d.get("descricao") or d.get("description"), 500),
                  [str(x).upper() for x in (d.get("modalidades") or d.get("modalities") or []) if str(x).strip()],
                  max(1, int(d.get("min_imagens", 1) or 1)), formato, pasta=pasta)
    m.tempo_max_min = max(1.0, min(24 * 60.0, float(d.get("tempo_max_min", TEMPO_PADRAO_MIN) or TEMPO_PADRAO_MIN)))
    m.pesquisa = bool(d.get("pesquisa", True))
    for k, v in (d.get("rotulos") or d.get("labels") or {}).items():
        try:
            m.rotulos[int(k)] = _texto(v, 64)
        except (TypeError, ValueError):
            continue
    for k, v in (d.get("cores") or {}).items():
        try:
            m.cores[int(k)] = tuple(int(x) for x in v[:3])
        except (TypeError, ValueError):
            continue
    if tipo == "local":
        cmd = d.get("comando") or d.get("command")
        if isinstance(cmd, str):
            import shlex
            cmd = shlex.split(cmd, posix=os.name != "nt")
        if not cmd or not isinstance(cmd, list):
            raise Erro("modelo local precisa de \"comando\" (lista: programa e argumentos)")
        m.comando = [str(x) for x in cmd]
    elif tipo == "docker":
        dk = d.get("docker") or {}
        if not isinstance(dk, dict) or not _texto(dk.get("imagem") or dk.get("image")):
            raise Erro("modelo Docker precisa de \"docker\": {\"imagem\": \"...\"}")
        m.docker = {"imagem": _texto(dk.get("imagem") or dk.get("image"), 200), "gpu": bool(dk.get("gpu")),
                    "rede": bool(dk.get("rede", False)), "args": [str(x) for x in (dk.get("args") or [])]}
    else:
        url = _texto(d.get("url"), 500)
        validar_url(url)
        m.url = url
    return m


def validar_url(url: str) -> None:
    """Só HTTPS; HTTP apenas para este computador (um servidor de teste do próprio desenvolvedor)."""
    p = urllib.parse.urlsplit(url or "")
    if p.scheme not in ("https", "http") or not p.netloc:
        raise Erro("o endereço do modelo remoto precisa começar com https://")
    if p.scheme == "http" and (p.hostname or "") not in ("localhost", "127.0.0.1", "::1"):
        raise Erro("modelo remoto só por HTTPS (HTTP só é aceito para localhost)")


def ler_manifesto(caminho) -> Manifesto:
    p = Path(caminho)
    arq = p / ARQ_MANIFESTO if p.is_dir() else p
    try:
        d = json.loads(arq.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise Erro(f"não achei {ARQ_MANIFESTO} em {arq.parent}") from e
    except ValueError as e:
        raise Erro(f"{arq.name}: JSON inválido ({e})") from e
    return de_dict(d, arq.parent)


def pasta_padrao() -> Path:
    from ipe.core.config import get_paths
    return get_paths().config / "modelos_externos"


def _settings_get(settings, chave, padrao):
    try:
        v = settings.get(chave, padrao) if settings is not None else padrao
    except Exception:  # noqa: BLE001
        v = padrao
    return padrao if v is None else v


def _settings_set(settings, chave, valor) -> None:
    settings.set(chave, valor)
    try:
        settings.save()
    except Exception:  # noqa: BLE001
        log.debug("não gravei %s", chave, exc_info=True)


def ligado(settings) -> bool:
    return bool(_settings_get(settings, CHAVE_LIGADO, False))


def remotos_ligados(settings) -> bool:
    return bool(_settings_get(settings, CHAVE_REMOTOS, False))


def modelos(settings, com_erros: bool = False):
    """Os modelos cadastrados (e os da pasta padrão). Com `com_erros`, devolve também [(origem, mensagem)]."""
    out: list[Manifesto] = []
    erros: list[tuple[str, str]] = []
    vistos: set[str] = set()
    entradas = list(_settings_get(settings, CHAVE_MODELOS, []) or [])
    pastas = [Path(e["pasta"]) for e in entradas if isinstance(e, dict) and e.get("pasta")]
    try:
        base = pasta_padrao()
        if base.is_dir():
            pastas += [p for p in sorted(base.iterdir()) if (p / ARQ_MANIFESTO).is_file()]
    except Exception:  # noqa: BLE001
        pass
    for p in pastas:
        try:
            m = ler_manifesto(p)
        except Exception as e:  # noqa: BLE001
            erros.append((str(p), str(e)))
            continue
        if m.id not in vistos:
            vistos.add(m.id)
            out.append(m)
    for e in entradas:
        if isinstance(e, dict) and not e.get("pasta"):
            try:
                m = de_dict(e)
            except Exception as err:  # noqa: BLE001
                erros.append((str(e.get("id") or e.get("nome") or "?"), str(err)))
                continue
            if m.id not in vistos:
                vistos.add(m.id)
                out.append(m)
    return (out, erros) if com_erros else out


def modelo(settings, mid: str) -> Manifesto | None:
    return next((m for m in modelos(settings) if m.id == mid), None)


def adicionar(settings, m: Manifesto) -> None:
    """Cadastra (ou troca) um modelo: o local pela pasta; o remoto, o manifesto inteiro nas configurações."""
    entradas = [e for e in (_settings_get(settings, CHAVE_MODELOS, []) or []) if isinstance(e, dict)]
    fora = []
    for e in entradas:
        if e.get("pasta"):
            try:
                if ler_manifesto(e["pasta"]).id == m.id or Path(e["pasta"]) == m.pasta:
                    continue
            except Exception:  # noqa: BLE001
                if m.pasta is not None and Path(e["pasta"]) == m.pasta:
                    continue
        elif e.get("id") == m.id:
            continue
        fora.append(e)
    fora.append({"pasta": str(m.pasta)} if m.pasta is not None else m.para_dict())
    _settings_set(settings, CHAVE_MODELOS, fora)


def remover(settings, mid: str) -> None:
    entradas = []
    for e in _settings_get(settings, CHAVE_MODELOS, []) or []:
        if not isinstance(e, dict):
            continue
        if e.get("pasta"):
            try:
                if ler_manifesto(e["pasta"]).id == mid:
                    continue
            except Exception:  # noqa: BLE001
                pass
        elif e.get("id") == mid:
            continue
        entradas.append(e)
    _settings_set(settings, CHAVE_MODELOS, entradas)
    conf = dict(_settings_get(settings, CHAVE_CONFIADOS, {}) or {})
    conf.pop(mid, None)
    _settings_set(settings, CHAVE_CONFIADOS, conf)
    tok = dict(_settings_get(settings, CHAVE_TOKENS, {}) or {})
    if tok.pop(mid, None) is not None:
        _settings_set(settings, CHAVE_TOKENS, tok)


def confiavel(settings, m: Manifesto) -> bool:
    return (_settings_get(settings, CHAVE_CONFIADOS, {}) or {}).get(m.id) == m.impressao()


def confiar(settings, m: Manifesto, sim: bool = True) -> None:
    conf = dict(_settings_get(settings, CHAVE_CONFIADOS, {}) or {})
    if sim:
        conf[m.id] = m.impressao()
    else:
        conf.pop(m.id, None)
    _settings_set(settings, CHAVE_CONFIADOS, conf)


def token(settings, mid: str) -> str:
    return str((_settings_get(settings, CHAVE_TOKENS, {}) or {}).get(mid) or "")


def guardar_token(settings, mid: str, valor: str) -> None:
    tok = dict(_settings_get(settings, CHAVE_TOKENS, {}) or {})
    if valor:
        tok[mid] = valor
    else:
        tok.pop(mid, None)
    _settings_set(settings, CHAVE_TOKENS, tok)


def pode_rodar(settings, m: Manifesto) -> tuple[bool, str]:
    """(pode, motivo) — as travas de segurança, na ordem em que a pessoa precisa resolvê-las."""
    if not ligado(settings):
        return False, "Os modelos externos estão desligados (Configurações ▸ CAD/IA ▸ Modelos externos)."
    if m.tipo == "remoto" and not remotos_ligados(settings):
        return False, "Os modelos remotos estão desligados (Configurações ▸ CAD/IA ▸ Modelos externos)."
    if not confiavel(settings, m):
        return False, "Este modelo ainda não foi aceito (ou o manifesto mudou): confira e aceite em Modelos externos."
    return True, ""


# ================================================================== automático e fila (0.100.192)
CHAVE_AUTO = "ia.externos.auto"                # {id: {"ligado": bool, "serie": "termos, separados, por vírgula"}}
PREFIXO_TIPO = "ext:"                          # o tipo na fila de IA do Ipê: "ext:<id do modelo>"
NAO_SAO_IMAGEM = ("SR", "SEG", "OT", "PR", "KO", "RTSTRUCT", "DOC")


def tipo_da_fila(m: Manifesto | str) -> str:
    return PREFIXO_TIPO + (m if isinstance(m, str) else m.id)


def do_tipo(settings, tipo: str) -> Manifesto | None:
    """O modelo de um tipo da fila ("ext:<id>"), ou None."""
    if not str(tipo or "").startswith(PREFIXO_TIPO):
        return None
    return modelo(settings, tipo[len(PREFIXO_TIPO):])


def auto_config(settings, mid: str) -> dict:
    d = (_settings_get(settings, CHAVE_AUTO, {}) or {}).get(mid) or {}
    return {"ligado": bool(d.get("ligado")), "serie": str(d.get("serie") or "")}


def definir_auto(settings, mid: str, ligado: bool, serie: str = "") -> None:
    todos = dict(_settings_get(settings, CHAVE_AUTO, {}) or {})
    todos[mid] = {"ligado": bool(ligado), "serie": str(serie or "").strip()}
    _settings_set(settings, CHAVE_AUTO, todos)


def pode_automatizar(m: Manifesto) -> tuple[bool, str]:
    """O remoto não roda sozinho: cada envio para fora pede a confirmação de quem está na tela."""
    if m.tipo == "remoto":
        return False, "um modelo remoto não roda sozinho (cada envio para fora é confirmado à mão)"
    return True, ""


def automaticos(settings) -> list[Manifesto]:
    """Os modelos marcados para rodar sozinhos quando o exame chega (e que podem rodar agora)."""
    if not ligado(settings):
        return []
    out = []
    for m in modelos(settings):
        if auto_config(settings, m.id)["ligado"] and pode_automatizar(m)[0] and pode_rodar(settings, m)[0]:
            out.append(m)
    return out


def na_fila(settings) -> list[Manifesto]:
    """Os modelos que a fila de IA oferece (menu do botão direito, lote): ligados, aceitos e, se remotos, com os
    remotos ligados."""
    if not ligado(settings):
        return []
    return [m for m in modelos(settings) if pode_rodar(settings, m)[0]]


def _sem_acento(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(s or "").lower()) if unicodedata.category(c) != "Mn")


def termos(filtro: str) -> list[str]:
    return [_sem_acento(t).strip() for t in str(filtro or "").split(",") if t.strip()]


def escolher_serie(repo, study_uid: str, m: Manifesto, filtro: str = "") -> tuple[str | None, str]:
    """A série do exame em que o modelo roda: a modalidade do manifesto, o mínimo de imagens e, se houver, um dos
    termos do filtro na descrição; entre as que servem, a de mais imagens. (série, "") ou (None, motivo)."""
    series = [s for s in repo.series_for_study(study_uid)
              if str(s.modality or "").upper() not in NAO_SAO_IMAGEM]
    if not series:
        return None, "o exame não tem séries de imagem"
    mods = [s for s in series if not m.modalidades or str(s.modality or "").upper() in m.modalidades]
    if not mods:
        return None, f"o modelo é para {', '.join(m.modalidades)}"
    chega = [s for s in mods if int(s.num_images or 0) >= m.min_imagens]
    if not chega:
        return None, f"o modelo pede pelo menos {m.min_imagens} imagens"
    ts = termos(filtro)
    if ts:
        chega = [s for s in chega if any(t in _sem_acento(s.description or "") for t in ts)]
        if not chega:
            return None, "nenhuma série com “{}” na descrição".format(filtro.strip())
    melhor = max(chega, key=lambda s: (int(s.num_images or 0), -(s.series_number or 0)))
    return melhor.series_uid, ""


def ja_feita(repo, study_uid: str, m: Manifesto) -> bool:
    """O exame já tem a SEG ou o SR deste modelo (pela descrição da série que `gravar` escreve)."""
    seg, sr = f"{m.nome[:44]} · externo", f"{m.nome[:40]} · externo SR"
    try:
        return any((s.description or "") in (seg, sr) for s in repo.series_for_study(study_uid, ocultas=True))
    except Exception:  # noqa: BLE001
        return False


def serve(m: Manifesto, modalidade: str, n_imagens: int) -> tuple[bool, str]:
    mod = (modalidade or "").upper()
    if m.modalidades and mod not in m.modalidades:
        return False, f"o modelo é para {', '.join(m.modalidades)}"
    if n_imagens < m.min_imagens:
        return False, f"o modelo pede pelo menos {m.min_imagens} imagens"
    return True, ""


# ================================================================== entrada
@dataclass
class Entrada:
    pasta: Path
    study_uid: str
    series_uid: str
    modalidade: str
    tipo: str                               # 3d | 2d
    frames: list
    vol: object = None
    imagens: list = field(default_factory=list)   # 2D: [{"nome", "sop", "frame", "caminho", "forma", ...}]
    info: dict = field(default_factory=dict)


def _png16(pixels: np.ndarray) -> tuple[np.ndarray, float]:
    p = np.asarray(pixels, np.float64)
    lo = float(np.nanmin(p)) if p.size else 0.0
    desloc = float(-math.floor(lo)) if lo < 0 else 0.0
    return np.clip(np.rint(p + desloc), 0, 65535).astype(np.uint16), desloc


def _gravar_png(caminho: Path, arr: np.ndarray) -> None:
    from PIL import Image
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if arr.dtype == np.uint16:
        a = np.ascontiguousarray(arr.astype("<u2"))
        Image.frombytes("I;16", (a.shape[1], a.shape[0]), a.tobytes()).save(caminho)
    else:
        Image.fromarray(arr).save(caminho)


def montar_contexto(repo, study_uid: str, series_uid: str, pasta: Path | None = None, progresso=None) -> Entrada:
    """A série como o modelo a vê (3D se formar volume; 2D se não), sem gravar nada."""
    from ipe.imaging.series import FrameCache, build_frames
    from ipe.imaging.volume import VolumeError, build_volume
    info = repo.series_info(series_uid) or {}
    mod = str(info.get("modality") or "").upper()
    frames = build_frames(repo.instances_for_series(series_uid), series_uid)
    if not frames:
        raise Erro("a série não tem imagens neste computador")
    vol = None
    if mod not in MODALIDADES_2D and len(frames) >= MIN_CORTES_3D:
        try:
            vol = build_volume(frames, FrameCache(max_mb=1024),
                               progress=(lambda f, t: progresso(f, t, "Montando o volume") or True) if progresso else None)
        except VolumeError as e:
            if "Cancelado" in str(e):
                raise Cancelado("Cancelado.") from e
            vol = None
    e = Entrada(Path(pasta) if pasta else Path(tempfile.mkdtemp(prefix="ipe_ext_")), study_uid, series_uid, mod,
                "3d" if vol is not None else "2d", frames, vol)
    if vol is None:
        for n, f in enumerate(frames, 1):
            e.imagens.append({"nome": f"img_{n:04d}", "sop": f.sop_uid, "frame": int(f.frame_index or 0),
                              "caminho": f.path, "frame_obj": f})
    return e


def preparar_entrada(repo, study_uid: str, series_uid: str, m: Manifesto, pasta: Path, progresso=None,
                     cancelar=None) -> Entrada:
    """Grava `pasta/entrada/` para o modelo. Nada que identifique o paciente (salvo `dicom`, só para modelo local)."""
    from ipe.imaging import nifti as NI
    from ipe.imaging.series import read_frame
    pasta = Path(pasta)
    ent_dir = pasta / "entrada"
    (pasta / "saida").mkdir(parents=True, exist_ok=True)
    ent_dir.mkdir(parents=True, exist_ok=True)
    e = montar_contexto(repo, study_uid, series_uid, pasta, progresso)
    info = {"contrato": CONTRATO, "modalidade": e.modalidade, "tipo": e.tipo, "formato": m.formato,
            "modelo": m.id, "rotulos_esperados": {str(k): v for k, v in m.rotulos.items()}}
    if m.formato == "dicom":
        if m.tipo == "remoto":
            raise Erro("modelo remoto não recebe DICOM")
        dd = ent_dir / "dicom"
        dd.mkdir(exist_ok=True)
        vistos = set()
        for n, f in enumerate(e.frames, 1):
            if f.path in vistos:
                continue
            vistos.add(f.path)
            shutil.copy2(f.path, dd / f"{len(vistos):05d}.dcm")
    if e.tipo == "3d":
        vol = e.vol
        info.update({"forma": list(vol.data.shape), "espacamento_mm": [vol.dx, vol.dy, vol.dz],
                     "afim_ras": NI.afim_do_volume(vol).round(6).tolist(),
                     "ordem": "os arrays são (k, j, i); no NIfTI, i é o mais rápido"})
        if m.formato == "nifti":
            NI.gravar_volume(ent_dir / "imagem_0000.nii.gz", vol, descricao=f"Ipe {e.modalidade}")
            info["arquivo"] = "imagem_0000.nii.gz"
        elif m.formato == "png":
            info["cortes"] = []
            for k in range(vol.data.shape[0]):
                if cancelar is not None and cancelar():
                    raise Cancelado("Cancelado.")
                arr, desloc = _png16(vol.data[k])
                nome = f"corte_{k + 1:04d}.png"
                _gravar_png(ent_dir / "imagens" / nome, arr)
                info["cortes"].append({"arquivo": f"imagens/{nome}", "k": k, "deslocamento": desloc})
    else:
        info["imagens"] = []
        for n, im in enumerate(e.imagens, 1):
            if cancelar is not None and cancelar():
                raise Cancelado("Cancelado.")
            f = im.pop("frame_obj")
            fi = read_frame(f)
            item = {"nome": im["nome"], "forma": list(fi.pixels.shape[:2]),
                    "espacamento_mm": list(fi.pixel_spacing) if fi.pixel_spacing else None,
                    "cor": bool(fi.is_color)}
            im["forma"] = tuple(fi.pixels.shape[:2])
            im["espacamento"] = fi.pixel_spacing
            im["posicao"], im["orientacao"] = f.position, f.orientation
            if m.formato == "nifti":
                px = fi.pixels if not fi.is_color else fi.pixels.mean(axis=2)
                NI.gravar(ent_dir / "imagens" / f"{im['nome']}_0000.nii.gz", np.asarray(px, np.float32)[None],
                          NI.afim_2d(f.position, f.orientation, fi.pixel_spacing))
                item["arquivo"] = f"imagens/{im['nome']}_0000.nii.gz"
            elif m.formato == "png":
                if fi.is_color:
                    arr, desloc = np.asarray(fi.pixels, np.uint8), 0.0
                else:
                    arr, desloc = _png16(fi.pixels)
                _gravar_png(ent_dir / "imagens" / f"{im['nome']}.png", arr)
                item.update({"arquivo": f"imagens/{im['nome']}.png", "deslocamento": desloc})
            info["imagens"].append(item)
            if progresso is not None:
                progresso(n, len(e.imagens), "Preparando as imagens")
    e.info = info
    (ent_dir / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return e


# ================================================================== saída
@dataclass
class Saida:
    rotulos3d: np.ndarray | None = None                  # (k, j, i) na grade da série
    rotulos2d: dict = field(default_factory=dict)        # nome da imagem -> mapa 2D
    nomes: dict = field(default_factory=dict)            # {n: nome}
    cores: dict = field(default_factory=dict)
    achados: list = field(default_factory=list)          # normalizados (ver _achado)
    medidas: list = field(default_factory=list)          # [{"nome", "valor", "unidade"}]
    resumo: str = ""
    avisos: list = field(default_factory=list)
    versao: str = ""

    @property
    def vazia(self) -> bool:
        return (self.rotulos3d is None or not np.any(self.rotulos3d)) and not any(
            np.any(v) for v in self.rotulos2d.values()) and not self.achados and not self.medidas and not self.resumo


def _ler_png_rotulos(caminho: Path) -> np.ndarray:
    from PIL import Image
    with Image.open(caminho) as im:
        a = np.asarray(im)
    if a.ndim == 3:
        a = a[..., 0]
    return a.astype(np.int32)


def _mascara_2d(arq: Path, forma: tuple) -> np.ndarray:
    from ipe.imaging import nifti as NI
    if arq.name.lower().endswith((".nii", ".nii.gz")):
        d = NI.ler(arq).dados
        d = d[0] if d.ndim == 3 else d
    else:
        d = _ler_png_rotulos(arq)
    d = np.rint(np.asarray(d)).astype(np.int32)
    if d.shape != tuple(forma):
        if d.T.shape == tuple(forma):
            d = d.T
        else:
            raise Erro(f"{arq.name}: tamanho {d.shape[1]}×{d.shape[0]} diferente da imagem ({forma[1]}×{forma[0]})")
    return d


def _num(v, padrao=None):
    try:
        x = float(v)
        return x if math.isfinite(x) else padrao
    except (TypeError, ValueError):
        return padrao


def _achado(a: dict, e: Entrada) -> dict | None:
    """Um achado do JSON levado a (imagem/corte, pontos em pixel). None se não dá para pôr na imagem (só texto)."""
    rot = _texto(a.get("rotulo") or a.get("label") or a.get("nome") or "achado", 64)
    prob = _num(a.get("probabilidade", a.get("probability", a.get("score"))))
    tipo = _texto(a.get("tipo") or a.get("type") or "", 20).lower()
    out = {"rotulo": rot, "prob": prob, "texto": _texto(a.get("texto") or a.get("text"), 300), "tipo": tipo or "ponto"}
    alvo = None             # ("k", k) | ("img", nome)
    pts: list = []
    if e.tipo == "3d":
        vol = e.vol
        nz = vol.data.shape[0]
        if "mm" in a:
            p = [_num(x, 0.0) for x in a["mm"]][:3]
            i, j, k = vol.patient_to_voxel(np.array(p, float))
            alvo, pts = ("k", int(round(k))), [(float(i), float(j))]
        elif "voxel" in a:
            v = [_num(x, 0.0) for x in a["voxel"]][:3]
            alvo, pts = ("k", int(round(v[2]))), [(v[0], v[1])]
        elif "caixa" in a and len(a["caixa"]) >= 6:
            i0, j0, k0, i1, j1, k1 = [_num(x, 0.0) for x in a["caixa"][:6]]
            alvo = ("k", int(round((k0 + k1) / 2)))
            pts = [(i0, j0), (i1, j0), (i1, j1), (i0, j1), (i0, j0)]
            out["tipo"] = "caixa"
            out["cortes"] = (int(round(min(k0, k1))), int(round(max(k0, k1))))
        elif "contorno" in a and "k" in a:
            alvo = ("k", int(round(_num(a["k"], 0.0))))
            pts = [(_num(p[0], 0.0), _num(p[1], 0.0)) for p in a["contorno"] if len(p) >= 2]
            out["tipo"] = "contorno"
        if alvo is not None and not 0 <= alvo[1] < nz:
            return None
    else:
        nome = _texto(a.get("imagem") or a.get("image"), 64)
        if not nome and len(e.imagens) == 1:
            nome = e.imagens[0]["nome"]
        nome = nome.rsplit(".", 1)[0].removesuffix(".nii").removesuffix("_0000")
        if nome not in {im["nome"] for im in e.imagens}:
            return None
        alvo = ("img", nome)
        if "pixel" in a:
            v = [_num(x, 0.0) for x in a["pixel"]][:2]
            pts = [(v[0], v[1])]
        elif "caixa" in a and len(a["caixa"]) >= 4:
            x0, y0, x1, y1 = [_num(x, 0.0) for x in a["caixa"][:4]]
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
            out["tipo"] = "caixa"
        elif "contorno" in a:
            pts = [(_num(p[0], 0.0), _num(p[1], 0.0)) for p in a["contorno"] if len(p) >= 2]
            out["tipo"] = "contorno"
    if alvo is None or not pts:
        return None
    out["alvo"], out["pontos"] = alvo, pts
    return out


def ler_saida(pasta_saida, e: Entrada, m: Manifesto | None = None, progresso=None) -> Saida:
    """Lê o que o modelo deixou. Só dados (NIfTI, PNG, JSON); nada é executado."""
    from ipe.imaging import nifti as NI
    pasta = Path(pasta_saida)
    s = Saida()
    if m is not None:
        s.nomes.update(m.rotulos)
        s.cores.update(m.cores)
    arq_json = next((pasta / n for n in ("achados.json", "findings.json", "resultado.json") if (pasta / n).is_file()),
                    None)
    dados: dict = {}
    if arq_json is not None:
        try:
            dados = json.loads(arq_json.read_text(encoding="utf-8"))
        except ValueError as err:
            raise Erro(f"{arq_json.name}: JSON inválido ({err})") from err
        if not isinstance(dados, dict):
            raise Erro(f"{arq_json.name}: esperava um objeto JSON")
        for k, v in (dados.get("rotulos") or dados.get("labels") or {}).items():
            try:
                s.nomes[int(k)] = _texto(v, 64)
            except (TypeError, ValueError):
                continue
        for k, v in (dados.get("cores") or {}).items():
            try:
                s.cores[int(k)] = tuple(int(x) for x in v[:3])
            except (TypeError, ValueError):
                continue
        s.resumo = _texto(dados.get("resumo") or dados.get("summary"), 4000)
        s.versao = _texto(dados.get("versao") or dados.get("version"), 40)
        for md in dados.get("medidas") or dados.get("measurements") or []:
            if isinstance(md, dict) and (md.get("nome") or md.get("name")):
                s.medidas.append({"nome": _texto(md.get("nome") or md.get("name"), 80),
                                  "valor": md.get("valor", md.get("value")), "unidade": _texto(md.get("unidade") or md.get("unit"), 20)})
        sem_lugar = 0
        for a in dados.get("achados") or dados.get("findings") or []:
            if not isinstance(a, dict):
                continue
            x = _achado(a, e)
            if x is None:
                sem_lugar += 1
                txt = _texto(a.get("rotulo") or a.get("label"), 64)
                p = _num(a.get("probabilidade", a.get("probability")))
                if txt:
                    s.medidas.append({"nome": txt, "valor": round(p, 3) if p is not None else "", "unidade": ""})
                continue
            s.achados.append(x)
        if sem_lugar:
            s.avisos.append(f"{sem_lugar} achado(s) sem posição nesta série: entram só na lista")
    if e.tipo == "3d":
        arq = next((pasta / n for n in ("mascara.nii.gz", "mascara.nii", "mask.nii.gz", "mask.nii", "imagem.nii.gz",
                                        "imagem_0000.nii.gz") if (pasta / n).is_file()), None)
        if arq is None:
            nii = sorted(list(pasta.glob("*.nii.gz")) + list(pasta.glob("*.nii")))
            arq = nii[0] if len(nii) == 1 else None
        if arq is not None:
            img = NI.ler(arq)
            if not NI.mesma_grade(img, e.vol):
                s.avisos.append("a máscara veio em outra grade e foi reamostrada para a série")
            s.rotulos3d = np.rint(NI.na_grade(img, e.vol, progresso)).astype(np.int32)
    else:
        md = pasta / "mascaras" if (pasta / "mascaras").is_dir() else pasta / "masks" if (pasta / "masks").is_dir() else pasta
        for im in e.imagens:
            cand = [md / f"{im['nome']}{ext}" for ext in (".png", ".nii.gz", ".nii", "_0000.png", "_0000.nii.gz")]
            arq = next((c for c in cand if c.is_file()), None)
            if arq is None and len(e.imagens) == 1:
                soltos = [p for p in (list(md.glob("*.png")) + list(md.glob("*.nii.gz")) + list(md.glob("*.nii")))
                          if p.is_file()]
                arq = soltos[0] if len(soltos) == 1 else None
            if arq is not None:
                s.rotulos2d[im["nome"]] = _mascara_2d(arq, im["forma"])
    presentes = set()
    if s.rotulos3d is not None:
        presentes |= {int(v) for v in np.unique(s.rotulos3d) if v > 0}
    for v in s.rotulos2d.values():
        presentes |= {int(x) for x in np.unique(v) if x > 0}
    for n in sorted(presentes):
        s.nomes.setdefault(n, f"rótulo {n}")
        s.cores.setdefault(n, PALETA[(n - 1) % len(PALETA)])
    return s


# ================================================================== gravar no exame
def _codigo(valor, esquema, sentido):
    from pydicom.dataset import Dataset
    c = Dataset()
    c.CodeValue, c.CodingSchemeDesignator, c.CodeMeaning = valor, esquema, sentido[:64]
    return c


def _item(tipo, nome, rel="CONTAINS"):
    from pydicom.dataset import Dataset
    d = Dataset()
    d.RelationshipType, d.ValueType = rel, tipo
    d.ConceptNameCodeSequence = [nome]
    return d


def montar_sr(e: Entrada, s: Saida, nome_modelo: str, versao: str, fabricante: str):
    """Comprehensive SR com os achados (SCOORD na imagem), as medidas e o resumo — o CAD/IA do Ipê desenha os
    achados sobre a imagem (no Ipê e no Ipê Web)."""
    import pydicom
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid
    src_path = e.frames[0].path
    src = pydicom.dcmread(src_path, stop_before_pixels=True, force=True)
    classe_src = str(src.get("SOPClassUID", ""))
    ds = Dataset()
    for kw in ("PatientName", "PatientID", "PatientBirthDate", "PatientSex", "PatientAge", "StudyInstanceUID",
               "StudyDate", "StudyTime", "StudyID", "AccessionNumber", "StudyDescription", "ReferringPhysicianName"):
        if kw in src:
            setattr(ds, kw, src.data_element(kw).value)
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.88.33"
    sop = generate_uid()
    meta.MediaStorageSOPInstanceUID = sop
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.file_meta = meta
    agora = datetime.now()
    ds.SOPClassUID, ds.SOPInstanceUID = meta.MediaStorageSOPClassUID, sop
    ds.Modality = "SR"
    ds.SeriesInstanceUID = generate_uid()
    ds.SeriesNumber, ds.InstanceNumber = SERIE_SR, 1
    ds.SeriesDescription = f"{nome_modelo[:40]} · externo SR"
    ds.Manufacturer = fabricante[:64]
    ds.ManufacturerModelName = f"{nome_modelo} {versao}".strip()[:64]
    ds.ContentDate, ds.ContentTime = agora.strftime("%Y%m%d"), agora.strftime("%H%M%S")
    ds.SeriesDate, ds.SeriesTime = ds.ContentDate, ds.ContentTime
    ds.CompletionFlag, ds.VerificationFlag = "COMPLETE", "UNVERIFIED"
    ds.ValueType = "CONTAINER"
    ds.ContinuityOfContent = "SEPARATE"
    ds.ConceptNameCodeSequence = [_codigo("EXT001", "99IPE", f"Modelo externo: {nome_modelo}")]

    def ref_imagem(sop_uid, quadro, n_quadros):
        img = _item("IMAGE", _codigo("EXT020", "99IPE", "Imagem"), "SELECTED FROM")
        del img.ConceptNameCodeSequence
        r = Dataset()
        r.ReferencedSOPClassUID, r.ReferencedSOPInstanceUID = classe_src, sop_uid
        if n_quadros > 1:
            r.ReferencedFrameNumber = int(quadro) + 1
        img.ReferencedSOPSequence = [r]
        return img

    itens = []
    if s.resumo:
        t = _item("TEXT", _codigo("EXT002", "99IPE", "Resumo"))
        t.TextValue = s.resumo[:1024]
        itens.append(t)
    for md in s.medidas:
        v = _num(md.get("valor"))
        if v is None:
            t = _item("TEXT", _codigo("EXT003", "99IPE", md["nome"]))
            t.TextValue = str(md.get("valor") or "")[:1024] or "-"
        else:
            t = _item("NUM", _codigo("EXT004", "99IPE", md["nome"]))
            mv = Dataset()
            mv.NumericValue = f"{v:.6g}"[:16]
            mv.MeasurementUnitsCodeSequence = [_codigo(md.get("unidade") or "1", "UCUM", md.get("unidade") or "no units")]
            t.MeasuredValueSequence = [mv]
        itens.append(t)
    sop_do_corte = {}
    if e.tipo == "3d":
        for k, (sop_k, q) in enumerate(e.vol.origem_sops):
            sop_do_corte[k] = (sop_k, q)
    else:
        for im in e.imagens:
            sop_do_corte[im["nome"]] = (im["sop"], im["frame"])
    n_quadros = {f.sop_uid: int(getattr(f, "n_frames", 0) or 1) for f in e.frames}
    for a in s.achados:
        chave = a["alvo"][1]
        cortes = range(a["cortes"][0], a["cortes"][1] + 1) if a.get("cortes") else [chave]
        refs = [sop_do_corte[c] for c in cortes if c in sop_do_corte][:200]
        if not refs:
            continue
        c = _item("CONTAINER", _codigo("EXT010", "99IPE", "Achado"))
        c.ContinuityOfContent = "SEPARATE"
        filhos = []
        cod = _item("CODE", _codigo("EXT011", "99IPE", "Tipo de achado"))
        cod.ConceptCodeSequence = [_codigo("EXT012", "99IPE", a["rotulo"])]
        filhos.append(cod)
        if a.get("prob") is not None:
            from ipe.core.i18n import tr
            p = _item("NUM", _codigo("EXT013", "99IPE", tr("Probabilidade")))
            mv = Dataset()
            pv = a["prob"] * 100 if a["prob"] <= 1 else a["prob"]
            mv.NumericValue = f"{pv:.3g}"
            mv.MeasurementUnitsCodeSequence = [_codigo("%", "UCUM", "%")]
            p.MeasuredValueSequence = [mv]
            filhos.append(p)
        if a.get("texto"):
            t = _item("TEXT", _codigo("EXT014", "99IPE", "Comentário"))
            t.TextValue = a["texto"]
            filhos.append(t)
        pts = a["pontos"]
        for sop_r, q in refs:
            sc = _item("SCOORD", _codigo("EXT015", "99IPE", "Local"), "INFERRED FROM")
            del sc.ConceptNameCodeSequence
            if len(pts) == 1:
                sc.GraphicType = "POINT"
            elif a["tipo"] == "contorno":
                sc.GraphicType = "POLYGON"
            else:
                sc.GraphicType = "POLYLINE"
            sc.GraphicData = [round(float(v), 3) for xy in pts for v in xy]
            sc.ContentSequence = [ref_imagem(sop_r, q, n_quadros.get(sop_r, 1))]
            filhos.append(sc)
        c.ContentSequence = filhos
        itens.append(c)
    ds.ContentSequence = itens
    return ds


def _segmentos(rotulos: np.ndarray, s: Saida) -> list[tuple]:
    from types import SimpleNamespace
    out = []
    for n in sorted(int(v) for v in np.unique(rotulos) if v > 0):
        m = rotulos == n
        ks, js, is_ = (np.flatnonzero(m.any(axis=ax)) for ax in ((1, 2), (0, 2), (0, 1)))
        sub = m[ks[0]:ks[-1] + 1, js[0]:js[-1] + 1, is_[0]:is_[-1] + 1]
        out.append((SimpleNamespace(mask=sub, offset=(int(ks[0]), int(js[0]), int(is_[0]))),
                    s.nomes.get(n, f"rótulo {n}"), s.cores.get(n, PALETA[(n - 1) % len(PALETA)])))
    return out


def gravar(repo, db, storage, e: Entrada, s: Saida, nome_modelo: str, versao: str = "") -> dict:
    """Grava a SEG (máscaras) e o SR (achados, medidas, resumo) no exame. Devolve {"series": [...], ...}."""
    from ipe.importer.scanner import Importer
    from ipe.imaging.seg_writer import build_seg, build_seg_2d
    fabricante = f"{nome_modelo} (externo)"[:64]
    alg = ("AUTOMATIC", f"{nome_modelo} {versao}".strip()[:64])
    datasets = []
    n_rot = 0
    if e.tipo == "3d" and s.rotulos3d is not None and np.any(s.rotulos3d):
        segs = _segmentos(s.rotulos3d, s)
        n_rot = len(segs)
        ds = build_seg(e.vol, segs, e.vol.source_path, frames=e.frames, series_number=SERIE_SEG,
                       description=f"{nome_modelo[:44]} · externo", algoritmo=alg)
        ds.Manufacturer = fabricante
        datasets.append(ds)
    elif e.tipo == "2d" and s.rotulos2d:
        por_nome = {im["nome"]: im for im in e.imagens}
        imagens = [(por_nome[n]["caminho"], por_nome[n]["frame"], r) for n, r in s.rotulos2d.items()
                   if n in por_nome and np.any(r)]
        n_rot = len({int(v) for _c, _q, r in imagens for v in np.unique(r) if v > 0})
        datasets += build_seg_2d(imagens, s.nomes, s.cores, f"{nome_modelo[:44]} · externo", alg, SERIE_SEG,
                                 fabricante)
    if s.achados or s.medidas or s.resumo:
        datasets.append(montar_sr(e, s, nome_modelo, versao, fabricante))
    if not datasets:
        return {"series": [], "rotulos": 0, "achados": 0}
    tmp = Path(tempfile.mkdtemp(prefix="ipe_ext_grava_"))
    try:
        for i, ds in enumerate(datasets):
            ds.save_as(tmp / f"{i:04d}.dcm", enforce_file_format=True)
        r = Importer(db, Path(storage)).import_paths([tmp])
        novas = sorted(getattr(r, "new_series", None) or [])
        try:
            from ipe.db.repository import Repository
            from ipe.importer.thumbnails import generate_thumbnails
            generate_thumbnails(Repository(db), novas)
        except Exception:  # noqa: BLE001
            log.debug("miniaturas do modelo externo", exc_info=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if hasattr(repo, "upload_study") and getattr(repo, "client", None) is not None:   # Ipê cliente: sobe ao servidor
        try:
            repo.upload_study(e.study_uid)
        except Exception:  # noqa: BLE001
            log.warning("não subi o resultado do modelo externo ao servidor", exc_info=True)
    return {"series": novas, "rotulos": n_rot, "achados": len(s.achados), "medidas": len(s.medidas)}


# ================================================================== etapa 1: abrir um resultado de fora
def importar(repo, db, storage, study_uid: str, series_uid: str, caminhos, nome_modelo: str = "Modelo externo",
             progresso=None) -> dict:
    """Abre o resultado de um modelo rodado por fora (uma pasta `saida/`, ou arquivos: máscara NIfTI/PNG e
    achados JSON) sobre a série e grava no exame. Devolve o mesmo que `gravar`, com "avisos"."""
    caminhos = [Path(c) for c in (caminhos if isinstance(caminhos, (list, tuple)) else [caminhos])]
    if not caminhos:
        raise Erro("nenhum arquivo escolhido")
    e = montar_contexto(repo, study_uid, series_uid, progresso=progresso)
    tmp = Path(tempfile.mkdtemp(prefix="ipe_ext_imp_"))
    try:
        if len(caminhos) == 1 and caminhos[0].is_dir():
            pasta = caminhos[0]
        else:
            pasta = tmp
            mascaras = [c for c in caminhos if c.name.lower().endswith((".nii", ".nii.gz", ".png"))]
            for c in caminhos:
                n = c.name.lower()
                if n.endswith(".json"):
                    shutil.copy2(c, tmp / "achados.json")
            if e.tipo == "3d":
                nii = [c for c in mascaras if not c.name.lower().endswith(".png")]
                if len(nii) > 1:
                    raise Erro("escolha uma máscara NIfTI só (um mapa de rótulos)")
                if nii:
                    shutil.copy2(nii[0], tmp / ("mascara.nii.gz" if nii[0].name.lower().endswith(".gz") else "mascara.nii"))
            else:
                (tmp / "mascaras").mkdir()
                nomes = {im["nome"] for im in e.imagens}
                for c in mascaras:
                    base = c.name.split(".")[0].removesuffix("_0000")
                    if base not in nomes and len(e.imagens) == 1:
                        base = e.imagens[0]["nome"]
                    ext = ".png" if c.name.lower().endswith(".png") else ".nii.gz" if c.name.lower().endswith(".gz") else ".nii"
                    shutil.copy2(c, tmp / "mascaras" / f"{base}{ext}")
        if e.tipo == "2d":
            for im in e.imagens:
                if "forma" not in im:
                    from ipe.imaging.series import read_frame
                    fi = read_frame(im.pop("frame_obj"))
                    im["forma"] = tuple(fi.pixels.shape[:2])
        s = ler_saida(pasta, e)
        if s.vazia:
            raise Erro("não achei máscara nem achados (mascara.nii.gz, mascaras/*.png ou achados.json)")
        out = gravar(repo, db, storage, e, s, nome_modelo, s.versao)
        out["avisos"] = s.avisos
        out["resumo"] = s.resumo
        out["medidas_lista"] = s.medidas
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ================================================================== etapa 2: rodar aqui (comando ou Docker)
def _comando(m: Manifesto, pasta: Path) -> list[str]:
    ent, sai = str(pasta / "entrada"), str(pasta / "saida")
    if m.tipo == "docker":
        docker = shutil.which("docker") or shutil.which("podman")
        if not docker:
            raise Erro("o Docker não está instalado neste computador")
        cmd = [docker, "run", "--rm", "-v", f"{ent}:/entrada:ro", "-v", f"{sai}:/saida"]
        if not m.docker.get("rede"):
            cmd += ["--network", "none"]
        if m.docker.get("gpu"):
            cmd += ["--gpus", "all"]
        return cmd + [m.docker["imagem"], *m.docker.get("args", [])]
    subst = {"{entrada}": ent, "{saida}": sai, "{modelo}": str(m.pasta or pasta), "{python}": sys.executable}
    if any("{python_ia}" in parte for parte in m.comando):
        # 0.100.190: IA importada (nnU-Net) roda no ambiente da segmentação, que já tem PyTorch e nnU-Net
        from ipe.ai.totalseg import python_do_ambiente
        py = python_do_ambiente()
        if py is None:
            raise Erro("esta IA roda no ambiente da segmentação, que não está instalado: Configurações ▸ CAD/IA ▸ "
                       "Instalar a segmentação de órgãos (TotalSegmentator)…")
        subst["{python_ia}"] = str(py)
        if m.pasta:                       # 0.100.193: o rodar_nnunet.py do Ipê fica na versão atual (GPU)
            from ipe.ai.importar_ia import atualizar_script
            atualizar_script(Path(m.pasta))
    out = []
    for parte in m.comando:
        for k, v in subst.items():
            parte = parte.replace(k, v)
        out.append(parte)
    return out


def rodar_local(m: Manifesto, pasta: Path, progresso=None, cancelar=None) -> str:
    """Roda o comando/contêiner e espera. Devolve o registro (stdout+stderr). Linhas `IPE_PROGRESSO 42 texto`
    viram progresso."""
    from ipe.ai.totalseg import _filhos_de, encerrar_processos
    from ipe.core.runtime import ambiente_do_sistema
    cmd = _comando(m, pasta)
    env = ambiente_do_sistema()
    env.update({"IPE_ENTRADA": str(pasta / "entrada"), "IPE_SAIDA": str(pasta / "saida"),
                "IPE_CONTRATO": str(CONTRATO), "PYTHONIOENCODING": "utf-8"})
    for k in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(k, None)
    from ipe.core import recursos as RC
    RC.ambiente(env)                          # 0.100.187: limite de núcleos (Configurações ▸ Desempenho)
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.Popen(cmd, cwd=str(m.pasta or pasta), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env=env, text=True, encoding="utf-8", errors="replace", **kw)
    except OSError as e:
        raise Erro(f"não consegui iniciar o modelo ({cmd[0]}): {e}") from e
    RC.limitar_processo(p.pid)
    vigia = RC.Vigia(p.pid).comecar()
    linhas: list[str] = []
    filhos: set[int] = set()
    fim = time.monotonic() + m.tempo_max_min * 60
    parar = threading.Event()

    def vigiar():
        while not parar.wait(0.5):
            if (cancelar is not None and cancelar()) or time.monotonic() > fim:
                filhos.update(_filhos_de(p.pid))
                try:
                    p.kill()
                except Exception:  # noqa: BLE001
                    pass
                return
    t = threading.Thread(target=vigiar, daemon=True)
    t.start()
    try:
        for linha in p.stdout:
            linha = linha.rstrip()
            linhas.append(linha)
            if len(linhas) > 4000:
                del linhas[:1000]
            filhos |= _filhos_de(p.pid)
            if linha.startswith("IPE_PROGRESSO") and progresso is not None:
                partes = linha.split(maxsplit=2)
                pct = _num(partes[1] if len(partes) > 1 else None, 0.0)
                progresso(int(max(0, min(100, pct))), 100, partes[2] if len(partes) > 2 else "Rodando o modelo")
        p.wait()
    finally:
        parar.set()
        vigia.parar()
        encerrar_processos(filhos)
    if vigia.estourou:
        raise Erro(RC.mensagem_estouro())
    registro = "\n".join(linhas)
    (pasta / "registro.txt").write_text(registro, encoding="utf-8")
    if cancelar is not None and cancelar():
        raise Cancelado("Cancelado.")
    if time.monotonic() > fim:
        raise Erro(f"o modelo passou do tempo máximo ({m.tempo_max_min:g} min) e foi interrompido")
    if p.returncode != 0:
        cauda = "\n".join(linhas[-12:])
        raise Erro(f"o modelo terminou com erro (código {p.returncode}).\n{cauda}")
    return registro


# ================================================================== etapa 3: servidor remoto
def _zip_da_pasta(pasta: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(pasta.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(pasta).as_posix())
    return buf.getvalue()


def extrair_zip_seguro(dados: bytes, destino: Path) -> int:
    """Extrai sem deixar sair da pasta (zip slip), sem links e com limite de tamanho. Devolve quantos arquivos."""
    destino = Path(destino).resolve()
    try:
        z = zipfile.ZipFile(io.BytesIO(dados))
    except zipfile.BadZipFile as e:
        raise Erro("o servidor não devolveu um ZIP válido") from e
    total, n = 0, 0
    with z:
        for info in z.infolist():
            nome = info.filename.replace("\\", "/")
            if info.is_dir():
                continue
            if nome.startswith("/") or ".." in nome.split("/") or ":" in nome:
                raise Erro(f"o ZIP do servidor tem um caminho proibido: {nome}")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise Erro("o ZIP do servidor tem um link simbólico")
            total += info.file_size
            if total > MAX_ZIP:
                raise Erro("a resposta do servidor é grande demais")
            alvo = (destino / nome).resolve()
            if destino not in alvo.parents:
                raise Erro(f"o ZIP do servidor tem um caminho proibido: {nome}")
            alvo.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(alvo, "wb") as dst:
                shutil.copyfileobj(src, dst)
            n += 1
    # o ZIP pode trazer a pasta "saida/" dentro: tanto faz
    interna = destino / "saida"
    if interna.is_dir():
        for f in list(interna.iterdir()):
            shutil.move(str(f), str(destino / f.name))
        interna.rmdir()
    return n


def _pedido(url: str, dados: bytes | None, tok: str, metodo: str, tempo: float):
    validar_url(url)
    h = {"User-Agent": "Ipe", "Accept": "application/zip, application/json"}
    if dados is not None:
        h["Content-Type"] = "application/zip"
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, data=dados, method=metodo, headers=h)
    return urllib.request.urlopen(req, timeout=tempo)


def _ler_resposta(r, limite: int = MAX_ZIP) -> bytes:
    partes, total = [], 0
    while True:
        b = r.read(1024 * 1024)
        if not b:
            break
        total += len(b)
        if total > limite:
            raise Erro("a resposta do servidor é grande demais")
        partes.append(b)
    return b"".join(partes)


def rodar_remoto(m: Manifesto, pasta: Path, tok: str = "", progresso=None, cancelar=None) -> str:
    """POST do ZIP da entrada em `m.url`. Resposta: o ZIP da saída (200), ou 202 com {"status_url": ...} para
    perguntar depois (GET até vir o ZIP; 202 = ainda rodando; JSON {"erro": ...} = falhou)."""
    corpo = _zip_da_pasta(pasta / "entrada")
    if progresso is not None:
        progresso(0, 100, f"Enviando ({len(corpo) / 1e6:.1f} MB) para {m.destino()}")
    fim = time.monotonic() + m.tempo_max_min * 60
    try:
        r = _pedido(m.url, corpo, tok, "POST", 120)
        tipo = r.headers.get("Content-Type", "")
        dados = _ler_resposta(r)
        status = r.status
    except urllib.error.HTTPError as e:
        raise Erro(f"o servidor recusou ({e.code}): {_texto(e.read().decode('utf-8', 'replace'), 300)}") from e
    except (urllib.error.URLError, OSError) as e:
        raise Erro(f"não consegui falar com {m.destino()}: {getattr(e, 'reason', e)}") from e
    while status == 202 or "json" in tipo:
        try:
            j = json.loads(dados.decode("utf-8") or "{}")
        except ValueError as e:
            raise Erro("o servidor respondeu algo que não é ZIP nem JSON") from e
        if j.get("erro") or j.get("error"):
            raise Erro(f"o modelo remoto falhou: {_texto(j.get('erro') or j.get('error'), 300)}")
        url = urllib.parse.urljoin(m.url, str(j.get("status_url") or j.get("resultado") or ""))
        if not j.get("status_url") and not j.get("resultado"):
            raise Erro("o servidor respondeu JSON sem \"status_url\"")
        pct = _num(j.get("progresso", j.get("progress")))
        if progresso is not None:
            progresso(int(pct) if pct is not None else 0, 100, _texto(j.get("etapa") or "Rodando no servidor", 80))
        for _ in range(int(_num(j.get("esperar_s"), 3.0) * 10) or 30):
            if cancelar is not None and cancelar():
                raise Cancelado("Cancelado.")
            time.sleep(0.1)
        if time.monotonic() > fim:
            raise Erro(f"o modelo remoto passou do tempo máximo ({m.tempo_max_min:g} min)")
        try:
            r = _pedido(url, None, tok, "GET", 120)
            tipo = r.headers.get("Content-Type", "")
            dados = _ler_resposta(r)
            status = r.status
        except urllib.error.HTTPError as e:
            raise Erro(f"o servidor recusou ({e.code})") from e
        except (urllib.error.URLError, OSError) as e:
            raise Erro(f"não consegui falar com {m.destino()}: {getattr(e, 'reason', e)}") from e
    n = extrair_zip_seguro(dados, pasta / "saida")
    return f"{n} arquivo(s) recebidos de {m.destino()}"


# ================================================================== tudo junto
def rodar(repo, db, storage, settings, study_uid: str, series_uid: str, m: Manifesto, progresso=None,
          cancelar=None, usuario: str = "") -> dict:
    """Prepara a entrada, roda (local, Docker ou remoto), lê a saída e grava no exame."""
    ok, motivo = pode_rodar(settings, m)
    if not ok:
        raise Erro(motivo)
    info = repo.series_info(series_uid) or {}
    ok, motivo = serve(m, str(info.get("modality") or ""), len(repo.instances_for_series(series_uid)))
    if not ok:
        raise Erro(motivo)
    pasta = Path(tempfile.mkdtemp(prefix="ipe_ext_"))
    try:
        e = preparar_entrada(repo, study_uid, series_uid, m, pasta, progresso, cancelar)
        if cancelar is not None and cancelar():
            raise Cancelado("Cancelado.")
        if m.tipo == "remoto":
            try:
                repo.audit("modelo externo", f"envio para {m.destino()} ({m.nome}; série sem identificação, "
                                             f"formato {m.formato})", user=usuario or "", study_uid=study_uid)
            except Exception:  # noqa: BLE001
                pass
            rodar_remoto(m, pasta, token(settings, m.id), progresso, cancelar)
        else:
            rodar_local(m, pasta, progresso, cancelar)
        if progresso is not None:
            progresso(100, 100, "Lendo o resultado")
        s = ler_saida(pasta / "saida", e, m)
        if s.vazia:
            raise Erro("o modelo terminou sem deixar máscara nem achados em saida/")
        out = gravar(repo, db, storage, e, s, m.nome, s.versao or m.versao)
        out.update(avisos=s.avisos, resumo=s.resumo, medidas_lista=s.medidas)
        try:
            repo.audit("modelo externo", f"{m.nome}: {out['rotulos']} rótulo(s), {out['achados']} achado(s)",
                       user=usuario or "", study_uid=study_uid)
        except Exception:  # noqa: BLE001
            pass
        return out
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


def texto_do_resultado(out: dict) -> str:
    """Resumo para a tela (no idioma do programa)."""
    from ipe.core.i18n import tr
    partes = []
    if out.get("rotulos"):
        partes.append(tr("{} estrutura(s) segmentada(s)").format(out["rotulos"]))
    if out.get("achados"):
        partes.append(tr("{} achado(s) marcado(s)").format(out["achados"]))
    linhas = [", ".join(partes) + "." if partes else tr("Nada para marcar na imagem.")]
    for md in out.get("medidas_lista") or []:
        linhas.append(f"• {md['nome']}: {md.get('valor', '')} {md.get('unidade', '')}".rstrip())
    if out.get("resumo"):
        linhas.append(out["resumo"])
    for a in out.get("avisos") or []:
        linhas.append(tr("Aviso: {}").format(tr(a)))
    return "\n".join(linhas)


# ================================================================== modelo de exemplo
EXEMPLO_MANIFESTO = {
    "contrato": CONTRATO, "id": "exemplo-limiar", "nome": "Exemplo: limiar", "versao": "1.0", "autor": "Ipê",
    "descricao": "Modelo de exemplo do contrato: marca os voxels acima do percentil 99 e o ponto mais intenso.",
    "tipo": "local", "formato": "nifti", "comando": ["{python}", "modelo.py", "{entrada}", "{saida}"],
    "rotulos": {"1": "acima do p99"}, "tempo_max_min": 5,
}

EXEMPLO_CODIGO = '''"""Modelo de exemplo para o Ipê (contrato 1). Roda com qualquer Python 3 com NumPy e nibabel."""
import json
import sys
from pathlib import Path

import nibabel as nib
import numpy as np

entrada, saida = Path(sys.argv[1]), Path(sys.argv[2])
info = json.loads((entrada / "info.json").read_text())
print("IPE_PROGRESSO 10 lendo", flush=True)
if info["tipo"] == "3d":
    img = nib.load(str(entrada / "imagem_0000.nii.gz"))
    dados = np.asarray(img.dataobj)                       # (i, j, k)
    mascara = (dados > np.percentile(dados, 99)).astype(np.uint8)
    nib.save(nib.Nifti1Image(mascara, img.affine), str(saida / "mascara.nii.gz"))
    i, j, k = np.unravel_index(int(np.argmax(dados)), dados.shape)
    achados = [{"rotulo": "máximo", "probabilidade": 1.0, "voxel": [int(i), int(j), int(k)]}]
else:
    achados = []
print("IPE_PROGRESSO 90 gravando", flush=True)
(saida / "achados.json").write_text(json.dumps({"achados": achados, "resumo": "Exemplo do contrato do Ipê."}))
'''


def criar_exemplo(pasta) -> Path:
    """Uma pasta com o manifesto e o código do modelo de exemplo (para o desenvolvedor copiar)."""
    p = Path(pasta)
    p.mkdir(parents=True, exist_ok=True)
    (p / ARQ_MANIFESTO).write_text(json.dumps(EXEMPLO_MANIFESTO, ensure_ascii=False, indent=2), encoding="utf-8")
    (p / "modelo.py").write_text(EXEMPLO_CODIGO, encoding="utf-8")
    return p
