"""Aplicações do visualizador e quando cada uma aparece na barra (0.99.12).

Pedido dele: *"criar uma forma de gerenciar a barra de ferramentas, tanto de forma inteligente
quanto de forma manual: no exame de mama aparece o botão de dinâmico; numa angiotomografia do
pescoço aparece a opção de calcular a estenose; em um exame de pescoço, a possibilidade de calcular
os níveis de linfonodos, e daí em diante"*.

Cada aplicação tem uma **regra**: modalidades do exame e, opcionalmente, alternativas de
(regiões do corpo, tipos de série). A regra é avaliada pelo **exame inteiro** (escolha dele).

- **Região** sai do BodyPartExamined das séries e das descrições do exame e das séries, por um
  dicionário de termos que ele edita (Configurações ▸ Protocolos de exame ▸ Regiões do corpo).
  Termo de até 3 letras só vale como palavra inteira ("PE", "RIM", "ATM"); de 4 ou mais, vale como
  começo de palavra ("ABDOM" pega "ABDOMEN" e "ABDOMINAL"); com espaço, vale como trecho.
- **Tipo de série**: angio, T1 3D, T2 3D, dinâmica, volume — pelas descrições e pelo número de
  imagens.

Por cima da regra, a escolha dele por aplicação: **automático** (a regra), **sempre** ou
**nunca** — por usuário, com exceção opcional por região (`viewer.barra`).

Nada aqui esconde função: o que a regra tira da barra continua em "Todas as aplicações", com o
motivo, e roda mesmo assim. Descrição mal escrita no aparelho não pode trancar a ferramenta.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from ipe.core.i18n import tr

# ------------------------------------------------------------------ regiões do corpo
#: id -> (nome na tela, termos separados por "|")
REGIOES_FABRICA: dict[str, tuple[str, str]] = {
    "cranio": ("Crânio e encéfalo",
               "HEAD|BRAIN|CRANIO|CRANIUM|SKULL|ENCEFALO|CEREBR|SELA|HIPOFISE|PITUIT|ORBITA|ORBIT"),
    "pescoco": ("Pescoço",
                "NECK|PESCOCO|CAROTID|CAROTIDA|CAROTIDAS|TIREOIDE|THYROID|LARING|LARYNX|FARING|"
                "PHARYN|TSA|SUPRA AORT|SUPRAAORT|TRONCOS SUPRA|PAROTID|SUBMANDIB|CERVICAL"),
    "face": ("Face e seios da face",
             "FACE|FACIAL|SEIOS|SINUS|PARANASAL|MANDIB|MAXIL|ATM|TMJ|DENTAL|ODONTO|CBCT|"
             "MASTOID|OUVIDO|TEMPORAL BONE|ROCHED|CAVUM|RINOFARING|NASOFARING|ADENOIDE|APNEIA|CEFALOMETR"),
    "mama": ("Mama", "BREAST|MAMA|MAMAS|MAMARIA|MAMOGRAF|MAMMO"),
    "torax": ("Tórax", "CHEST|THORAX|TORAX|TORACIC|LUNG|PULMAO|PULMON|AORTA|AORTIC"),
    "coracao": ("Coração", "HEART|CARDIAC|CARDIACA|CORONAR|CORACAO|CARDIO|CALCIUM|ESCORE DE CALCIO|"
                           "SCORE DE CALCIO|ESCORE CALCIO"),
    "abdome": ("Abdome", "ABD|ABDOM|LIVER|FIGADO|HEPAT|PANCREA|RENAL|RINS|RIM|KIDNEY|ENTERO|"
                         "COLANGIO|MRCP|ADRENAL|SUPRARREN"),
    "pelve": ("Pelve", "PELV|PELVE|PROSTAT|UTER|UTERO|OVARI|RETO|RECTUM|BEXIGA|BLADDER|ENDOMETR"),
    "coluna": ("Coluna", "SPINE|COLUNA|CSPINE|TSPINE|LSPINE|LOMBAR|LUMBAR|LOMBOSSACR|DORSAL|SACR|"
                         "VERTEB|CERVICAL"),
    "membros": ("Membros e articulações",
                "KNEE|JOELHO|SHOULDER|OMBRO|QUADRIL|ANKLE|TORNOZELO|WRIST|PUNHO|MAO|HAND|FOOT|PE|"
                "ELBOW|COTOVELO|EXTREMIT|MEMBRO|COXA|PERNA|BRACO|ANTEBRACO"),
}

#: tipos de série que as regras usam
TIPOS: dict[str, tuple[str, str]] = {
    "angio": ("Série angiográfica (angio-TC, angio-RM, TOF)",
              "ANGIO|ANGIOTC|ANGIORM|CTA|MRA|ATC|ARM|TOF|CEMRA|CE MRA|TRICKS|TWIST"),
    "t1_3d": ("T1 3D (MPRAGE, BRAVO, FSPGR…)",
              "MPRAGE|MP RAGE|BRAVO|FSPGR|SPGR|3D T1|T1 3D|T13D|3DT1|T1W 3D|3D T1W|CUBE T1|T1 CUBE|"
              "TFL3D|VISTA T1|T1 VISTA"),
    "t2_3d": ("T2 3D fino (CUBE, SPACE, VISTA, FIESTA, CISS)",
              "CUBE|SPACE|VISTA|FIESTA|CISS|DRIVE|3D T2|T2 3D|T23D|3DT2"),
    "dinamica": ("Série dinâmica (contraste em fases)",
                 "DYN|DYNAMIC|DINAM|DINAMICO|DINAMICA|DCE|VIBRANT|THRIVE|DISCO|PERFUS|PERFUSION"),
    "difusao": ("Difusão (DWI, ADC)", "DWI|DIFUS|DIFUSAO|DIFFUSION|DIFF|TRACE|TRACEW|ADC|EADC|DTI|EPI DIFF|"
                                      "RESOLVE|ZOOMIT|IVIM|SSEPI|EP2D|EPI2D"),
    # 0.100.183: contraste de fase (fluxo), DTI e ECG — ideias do Inobitec
    "fluxo": ("Contraste de fase (fluxo)", "PC|FLOW|FLUXO|VENC|QFLOW|Q FLOW|PHASE CONTRAST|CONTRASTE DE FASE|"
                                           "VELOCITY|PCMRA|PC MRA|FLOW QUANT|CINE PC"),
    "dti": ("Tensor de difusão (DTI)", "DTI|TENSOR|DIFFUSION TENSOR|TRACTO|TRACT|FIBER|FIBRAS|HARDI|DSI"),
    "volume": ("Volume (TC/RM/PET com muitos cortes)", ""),
}

VOLUME_MIN_IMAGENS = 30


def _sem_acento(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).upper()


def _palavras(texto: str) -> tuple[str, list[str]]:
    limpo = re.sub(r"[^A-Z0-9]+", " ", _sem_acento(texto)).strip()
    return f" {limpo} ", limpo.split()


def termos(texto_regra: str) -> list[str]:
    return [_sem_acento(t).strip() for t in (texto_regra or "").split("|") if t.strip()]


def casa(texto: str, lista_de_termos: list[str]) -> bool:
    """Algum termo aparece no texto? (regras do cabeçalho deste arquivo)"""
    cheio, palavras = _palavras(texto)
    for t in lista_de_termos:
        t = re.sub(r"[^A-Z0-9]+", " ", t).strip()
        if not t:
            continue
        if " " in t:
            if f" {t} " in cheio:
                return True
        elif len(t) <= 3:
            if t in palavras:
                return True
        elif any(p.startswith(t) for p in palavras):
            return True
    return False


def regioes(settings) -> dict[str, tuple[str, str]]:
    """As regiões de fábrica com o que ele mudou (`viewer.regioes`: id -> {nome, termos})."""
    out = dict(REGIOES_FABRICA)
    dele = settings.get("viewer.regioes", None) if settings is not None else None
    if isinstance(dele, dict):
        for rid, v in dele.items():
            if isinstance(v, dict):
                nome = str(v.get("nome") or out.get(rid, (rid, ""))[0])
                out[str(rid)] = (nome, str(v.get("termos", "")))
            elif v is None:
                out.pop(str(rid), None)          # região apagada por ele
    return out


def nome_da_regiao(settings, rid: str) -> str:
    return regioes(settings).get(rid, (rid, ""))[0]


# ------------------------------------------------------------------ o exame aberto
@dataclass
class Contexto:
    modalidades: set = field(default_factory=set)
    regioes: set = field(default_factory=set)
    tipos: set = field(default_factory=set)


def contexto(series, infos, settings, tipos_extra: set | None = None) -> Contexto:
    """Modalidades, regiões e tipos de série dos exames abertos numa aba."""
    series = list(series or [])
    mods = {(s.modality or "").upper() for s in series if getattr(s, "modality", "")}
    textos = [str((i or {}).get("description", "") or "") for i in (infos or [])]
    textos += [str(getattr(s, "description", "") or "") for s in series]
    textos += [str(getattr(s, "body_part", "") or "") for s in series]
    achadas = set()
    for rid, (_nome, regra) in regioes(settings).items():
        lista = termos(regra)
        if lista and any(casa(t, lista) for t in textos if t):
            achadas.add(rid)
    if "MG" in mods:
        achadas.add("mama")                      # mamografia é mama, diga a descrição o que disser
    tipos = set(tipos_extra or ())
    descricoes = [str(getattr(s, "description", "") or "") for s in series]
    for tid, (_nome, regra) in TIPOS.items():
        lista = termos(regra)
        if lista and any(casa(d, lista) for d in descricoes if d):
            tipos.add(tid)
    if any((s.modality or "").upper() in ("CT", "MR", "PT") and int(getattr(s, "num_images", 0) or 0)
           >= VOLUME_MIN_IMAGENS for s in series):
        tipos.add("volume")
    return Contexto(mods, achadas, tipos)


# ------------------------------------------------------------------ as aplicações
@dataclass(frozen=True)
class Aplicacao:
    id: str
    nome: str
    modalidades: frozenset = frozenset()          # vazio = qualquer
    #: alternativas (regiões, tipos): basta uma valer; dentro dela, vazio = qualquer
    quando: tuple = ()
    modulo: str = ""
    descricao: str = ""
    #: 0.100.183: o modo quando ele não escolheu nenhum ("nunca" = só em "Todas as aplicações")
    padrao: str = "auto"


APLICACOES: dict[str, Aplicacao] = {a.id: a for a in (
    Aplicacao("mpr", "MPR", frozenset({"CT", "MR", "PT", "NM"}),
              descricao="Reconstrução em outros planos"),
    Aplicacao("3d", "3D", frozenset({"CT", "MR", "PT", "NM"}), ((frozenset(), frozenset({"volume"})),),
              modulo="3d", descricao="Renderização de volume, MIP 3D, superfície"),
    Aplicacao("odonto", "Dente", frozenset({"CT"}), ((frozenset({"face"}), frozenset()),),
              descricao="Odontologia (CBCT): arcada e panorâmica, canal mandibular, implante virtual, dentes FDI"),
    Aplicacao("dinamica", "Dinâmica", frozenset({"MR"}),
              ((frozenset({"mama"}), frozenset()), (frozenset(), frozenset({"dinamica"}))),
              modulo="rm_tc", descricao="Avaliação dinâmica: MSI, PEI, SER e curvas"),
    Aplicacao("fusao", "Fusão", frozenset({"PT", "NM"}), modulo="mn",
              descricao="Sobrepor outra série ao quadro ativo (PET na TC)"),
    Aplicacao("mn", "MN", frozenset({"NM"}), modulo="mn", descricao="Medicina nuclear"),
    Aplicacao("indices", "Índices", frozenset({"MR", "CT"}), ((frozenset({"cranio"}), frozenset()),),
              descricao="Medidas guiadas: MRPI e MRPI 2.0, índice de Evans, ângulo calosal"),
    Aplicacao("linfonodos", "Linfonodos", frozenset({"CT"}), ((frozenset({"pescoco"}), frozenset()),),
              descricao="Mapa dos níveis linfonodais cervicais (I a VII) e o nível da lesão segmentada"),
    Aplicacao("nodulos", "Nódulos", frozenset({"CT"}), ((frozenset({"torax"}), frozenset()),),
              descricao="Nódulos pulmonares (IA): candidatos com volume, eixos e densidade, revisados um a um"),
    Aplicacao("composicao", "Composição", frozenset({"CT"}), ((frozenset({"abdome"}), frozenset()),),
              descricao="Composição corporal em L3 (músculo, gordura visceral e subcutânea) e atenuação hepática"),
    Aplicacao("figado_rm", "Fígado (RM)", frozenset({"MR"}), ((frozenset({"abdome"}), frozenset()),),
              descricao="Gordura (PDFF) e ferro (R2*) do fígado nos mapas do aparelho; dupla eco em fase / fora de fase"),
    Aplicacao("enfisema", "Enfisema", frozenset({"CT"}), ((frozenset({"torax"}), frozenset()),),
              descricao="Enfisema (IA): % abaixo de −950 HU e Perc15 por pulmão e por lobo, com a distribuição"),
    Aplicacao("genant", "Genant", frozenset({"CT", "MR"}),
              ((frozenset({"coluna"}), frozenset()), (frozenset({"torax"}), frozenset()),
               (frozenset({"abdome"}), frozenset())),
              descricao="Fratura vertebral (IA): altura dos corpos vertebrais e grau de Genant de T4 a L5"),
    Aplicacao("figado_lesoes", "Lesões hepáticas", frozenset({"CT", "MR"}), ((frozenset({"abdome"}), frozenset()),),
              descricao="Lesões hepáticas (IA): volume e diâmetro de cada uma e a carga por segmento de Couinaud"),
    Aplicacao("autopet", "autoPET", frozenset({"PT"}),
              descricao="Lesões no PET-FDG (IA, modelo extra): MTV, TLG e o SUV de cada lesão"),
    Aplicacao("aorta", "Aorta", frozenset({"CT"}),
              ((frozenset({"torax"}), frozenset()), (frozenset({"abdome"}), frozenset()),
               (frozenset({"coracao"}), frozenset()), (frozenset(), frozenset({"angio"}))),
              descricao="Aorta (IA): linha central e diâmetro máximo perpendicular ao eixo em cada segmento, da raiz "
                        "à bifurcação"),
    Aplicacao("vasos", "Angio por vaso", frozenset({"CT"}), ((frozenset(), frozenset({"angio"})),),
              descricao="Angio por vaso: lista de vasos (IA ou caminho à mão, como as coronárias), axial rotulado, "
                        "cortes transversais com a luz medida e MPR curvo"),
    Aplicacao("calcio", "Cálcio coronariano", frozenset({"CT"}),
              ((frozenset({"coracao"}), frozenset()), (frozenset({"torax"}), frozenset())),
              descricao="Escore de cálcio coronariano (IA): Agatston e volume por vaso, CAC-DRS e a categoria "
                        "da SCCT/STR, na TC sem contraste"),
    Aplicacao("carga_pet", "Carga tumoral", frozenset({"PT"}),
              descricao="Carga tumoral no PET (FDG, PSMA, DOTA): focos acima do limiar sem a captação fisiológica, "
                        "MTV, TLG, regiões e, no PSMA, miTNM e miPSMA"),
    Aplicacao("brats", "BraTS", frozenset({"MR"}), ((frozenset({"cranio"}), frozenset()),),
              descricao="Glioma na RM (IA, modelo extra): volumes da parte captante, necrose e edema"),
    Aplicacao("medula", "Medula", frozenset({"MR"}), ((frozenset({"coluna"}), frozenset()),),
              descricao="Medula e canal na RM da coluna (IA, modelo extra): área, diâmetros, razão de compressão, "
                        "MSCC e MCC em cada disco, no plano perpendicular à medula"),
    Aplicacao("flames", "Lesões no FLAIR", frozenset({"MR"}), ((frozenset({"cranio"}), frozenset()),),
              descricao="Lesões de substância branca no FLAIR (IA, modelo extra): número, volume e regiões, com a "
                        "comparação com o exame anterior"),
    # 0.100.79: RM de próstata — o formulário PI-RADS, o volume pela IA e as sugestões do modelo de pesquisa
    Aplicacao("pirads", "PI-RADS", frozenset({"MR"}), ((frozenset({"pelve"}), frozenset()),),
              descricao="PI-RADS v2.1 na RM de próstata: volume, densidade do PSA, lesões nos setores, ADC, DCE, "
                        "laudo e SR"),
    Aplicacao("prostata", "Volume da próstata", frozenset({"MR"}), ((frozenset({"pelve"}), frozenset()),),
              descricao="Volume da próstata pela IA (TotalSegmentator), com a densidade do PSA no PI-RADS"),
    Aplicacao("picai", "PI-CAI (pesquisa)", frozenset({"MR"}), ((frozenset({"pelve"}), frozenset()),),
              descricao="Lesões da próstata sugeridas por um modelo de PESQUISA (PI-CAI; instalado à parte, com a "
                        "licença aceita): não usar para diagnóstico"),
    # 0.100.37: em toda RM (antes, só quando a descrição de uma série dizia DWI/DIFF…: aparelhos que chamam a
    # difusão de outro jeito ficavam sem o botão). O painel põe as séries de difusão primeiro na lista.
    Aplicacao("difusao", "Difusão", frozenset({"MR"}),
              descricao="Mapa ADC dos valores de b, DWI sintética e ADC numa ROI (qualquer RM)"),
    Aplicacao("abdome", "Órgãos abdominais", frozenset({"CT", "MR"}),
              ((frozenset({"abdome", "pelve"}), frozenset()),),
              descricao="Segmentação dos órgãos abdominais (IA): máscaras e tabela de volumes no exame"),
    # 0.100.43: densidade mamária — medir nas imagens da tela e a fila de revisão (o médico confirma ou corrige)
    Aplicacao("densidade", "Densidade", frozenset({"MG"}),
              descricao="Densidade mamária do exame: rede da NYU; confirmar, guardar e mandar ao laudo"),
    # 0.100.51: calcificações vasculares da mama (SCU-Net) — o médico gradua: ausente, leve, moderada, acentuada
    Aplicacao("calc_vascular", "Calcificações vasculares", frozenset({"MG"}),
              descricao="Calcificações vasculares da mama (rede SCU-Net): marca nas quatro incidências, sugere o grau "
                        "e o médico confirma; guarda e manda ao laudo"),
    # 0.100.198: qualidade do posicionamento (PNL, peitoral, regra dos 10 mm, PGMI) — controle de qualidade, sem laudo
    Aplicacao("posicionamento", "Posicionamento", frozenset({"MG"}),
              descricao="Qualidade do posicionamento na MLO e na CC (2D e tomossíntese): peitoral, mamilo, PNL, regra "
                        "dos 10 mm, tecido cortado e nota PGMI com a regra; corrigir os pontos e conferir. Não vai "
                        "ao laudo"),
    # 0.100.183: ideias do Inobitec
    Aplicacao("emenda", "Emendar", frozenset({"CR", "DX", "MR", "CT"}),
              ((frozenset({"coluna", "membros"}), frozenset()),),
              descricao="Emenda de estações (RM/TC de coluna ou corpo inteiro) ou de radiografias em partes"),
    Aplicacao("perfusao", "Perfusão", frozenset({"CT", "MR"}), ((frozenset({"cranio"}), frozenset()),),
              descricao="Perfusão de crânio (TC ou RM DSC): CBF, CBV, MTT, Tmax e TTP"),
    Aplicacao("anotacao", "Anotar p/ IA", frozenset(),
              descricao="Anotação para treinar IA: árvore de classes, ROIs com classe e resultados em JSON",
              padrao="nunca"),
    Aplicacao("fluxo", "Fluxo", frozenset({"MR"}), ((frozenset(), frozenset({"fluxo"})),),
              descricao="Fluxo por contraste de fase: velocidade, vazão, volumes e fração regurgitante numa ROI"),
    Aplicacao("ecg", "ECG", frozenset({"ECG", "HD"}),
              descricao="ECG em DICOM (Waveform): papel milimetrado, velocidade, ganho e frequência cardíaca"),
    Aplicacao("dti", "DTI", frozenset({"MR"}), ((frozenset(), frozenset({"dti"})),),
              descricao="Tensor de difusão: FA, MD, FA colorido e tratografia (sementes numa ROI ou no cérebro)"),
    Aplicacao("endoscopia", "Endoscopia", frozenset({"CT", "MR"}), ((frozenset(), frozenset({"volume"})),),
              descricao="Endoscopia virtual: câmera dentro do cólon, dos brônquios ou de um vaso, com piloto automático",
              padrao="nunca"),
    Aplicacao("cefalometria", "Cefalometria", frozenset({"CT"}),
              ((frozenset({"face", "pescoco"}), frozenset()),),
              descricao="Cefalometria do cavum: via aérea, palato mole, língua e hioide (automática ou à mão)"),
)}

#: 0.100.37: as aplicações de IA, que a barra junta num botão só ("IA", uma lista como a das medidas)
IA = frozenset({"linfonodos", "nodulos", "composicao", "figado_rm", "enfisema", "genant", "figado_lesoes",
                "autopet", "aorta", "calcio", "brats", "medula", "flames", "abdome", "prostata", "picai"})
CHAVE_IA_AGRUPADA = "viewer.ia_agrupada"


def ia_agrupada(settings) -> bool:
    """As IAs num botão só (o padrão desde a 0.100.37) ou cada uma com o seu botão, como antes."""
    return bool(settings.get(CHAVE_IA_AGRUPADA, True)) if settings is not None else True


MODOS = ("auto", "sempre", "nunca")
NOME_DO_MODO = {"auto": "Automático (pela regra)", "sempre": "Sempre", "nunca": "Nunca (só em Todas)"}


def avaliar(app: Aplicacao, ctx: Contexto, settings=None) -> tuple[bool, str]:
    """A regra vale para este exame? Devolve (vale, motivo quando não vale)."""
    if app.modalidades and not (set(app.modalidades) & ctx.modalidades):
        mods = "/".join(sorted(app.modalidades))
        return False, tr("o exame não tem {}").format(mods)
    if not app.quando:
        return True, ""
    faltas = []
    for regs, tipos in app.quando:
        ok_r = not regs or bool(set(regs) & ctx.regioes)
        ok_t = not tipos or bool(set(tipos) & ctx.tipos)
        if ok_r and ok_t:
            return True, ""
        if not ok_r:
            faltas.extend(tr(nome_da_regiao(settings, r)) for r in sorted(regs))
        if not ok_t:
            faltas.extend(tr(TIPOS[t][0].split(" (")[0]) for t in sorted(tipos))
    lista = ", ".join(dict.fromkeys(faltas))
    return False, tr("não achei no exame: {}").format(lista)


def _cfg(settings) -> dict:
    v = settings.get("viewer.barra", None) if settings is not None else None
    return dict(v) if isinstance(v, dict) else {}


def modo(settings, app_id: str, regs: set | None = None) -> tuple[str, str]:
    """(modo, de onde veio): a exceção da região manda sobre a escolha geral."""
    modos = (_cfg(settings).get("modos") or {}).get(app_id) or {}
    for r in sorted(regs or ()):
        m = modos.get(r)
        if m in MODOS:
            return m, r
    m = modos.get("*")
    if m in MODOS:
        return m, "*"
    app = APLICACOES.get(app_id)
    return (app.padrao if app is not None and app.padrao in MODOS else "auto"), ""


def definir_modo(settings, app_id: str, novo: str, regiao: str = "*") -> None:
    cfg = _cfg(settings)
    modos = dict(cfg.get("modos") or {})
    deste = dict(modos.get(app_id) or {})
    if novo == "auto" and regiao != "*":
        deste.pop(regiao, None)                  # tirar a exceção volta à escolha geral
    elif novo == "auto":
        deste.pop("*", None)
    else:
        deste[regiao or "*"] = novo
    if deste:
        modos[app_id] = deste
    else:
        modos.pop(app_id, None)
    cfg["modos"] = modos
    settings.set("viewer.barra", cfg)


def ordem(settings) -> list[str]:
    guardada = [a for a in (_cfg(settings).get("ordem") or []) if a in APLICACOES]
    return guardada + [a for a in APLICACOES if a not in guardada]


def definir_ordem(settings, lista: list[str]) -> None:
    cfg = _cfg(settings)
    cfg["ordem"] = [a for a in lista if a in APLICACOES]
    settings.set("viewer.barra", cfg)


def mostrar(settings, app_id: str, ctx: Contexto) -> tuple[bool, str]:
    """Aparece na barra? (aparece, explicação curta para a dica e para "Todas as aplicações")."""
    app = APLICACOES[app_id]
    m, origem = modo(settings, app_id, ctx.regioes)
    regiao = "" if origem in ("", "*") else nome_da_regiao(settings, origem).lower()
    if m == "sempre":
        return True, (f"você escolheu mostrar sempre em exames de {regiao}" if regiao
                      else "você escolheu mostrar sempre")
    if m == "nunca":
        return False, (f"você escolheu esconder em exames de {regiao}" if regiao
                       else "você escolheu esconder")
    return avaliar(app, ctx, settings)


def descrever_regra(app: Aplicacao, settings=None) -> str:
    from ipe.core.i18n import tr
    partes = []
    if app.modalidades:
        partes.append("/".join(sorted(app.modalidades)))
    alts = []
    for regs, tipos in app.quando:
        p = []
        if regs:
            p.append(tr(" ou ").join(tr(nome_da_regiao(settings, r)) for r in sorted(regs)))
        if tipos:
            p.append(" / ".join(tr(TIPOS[t][0].split(" (")[0].lower()) for t in sorted(tipos)))
        alts.append(" + ".join(p))
    if alts:
        partes.append("· " + " / ".join(alts))
    return " ".join(partes) or tr("qualquer exame")
