"""Anotação para treinar IA: árvore de classes e resultados em JSON (0.100.183).

Pedido dele (10/12/2026), depois de ver o Inobitec ("Image Annotation": árvore de grupos e classes, contornos,
exportar e importar a árvore e os resultados em JSON, retomar o projeto).

- **Árvore**: grupos com classes dentro (nome, cor e um número de rótulo estável). Fica nas configurações do Ipê
  (`anotacao.arvore`) e pode ir e vir em arquivo `.ipeclasses.json` — a equipe toda anota com as mesmas classes.
- **Anotar**: com uma classe escolhida no painel, cada ROI desenhada (elipse, retângulo, polígono) recebe a
  classe: o texto da ROI é o nome da classe (é o que a exportação para IA usa como rótulo), a cor é a da classe e o
  `meta` guarda `{"classe": id, "grupo": nome, "rotulo": nome, "cor": "#rrggbb"}`.
- **Resultados**: `exportar_resultados` gera o JSON do projeto (classes + uma entrada por contorno: exame, série,
  imagem, pontos em pixel e em mm). `importar_resultados` recria as ROIs nas mesmas imagens (pelo SOPInstanceUID).
  As ROIs ficam no banco como qualquer medida — o "projeto" se retoma só de abrir o exame.

O NIfTI/COCO para treinar continua na exportação "para treinar IA" (exporter/dataset_ia.py), que já lê o texto da
ROI como rótulo; aqui o rótulo numérico de cada classe é o `rotulo` da árvore.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

FORMATO_ARVORE = "ipe-classes"
FORMATO_RESULTADOS = "ipe-anotacoes"
EXT_ARVORE = ".ipeclasses.json"
EXT_RESULTADOS = ".ipeanotacoes.json"
CHAVE = "anotacao.arvore"
KINDS = ("ellipse", "rect", "polygon")

PALETA = ("#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#42d4f4", "#f032e6", "#bfef45", "#fabed4",
          "#469990", "#dcbeff", "#9a6324", "#fffac8", "#800000", "#aaffc3", "#808000")


class FormatoInvalido(ValueError):
    pass


def arvore_vazia() -> dict:
    return {"grupos": []}


def normalizar(arv: dict) -> dict:
    """Garante ids e rótulos únicos e cores; aceita a árvore escrita à mão."""
    grupos = []
    usados_id, usados_rot = set(), set()
    prox_rot = 1
    for g in (arv or {}).get("grupos", []) or []:
        classes = []
        for c in g.get("classes", []) or []:
            nome = str(c.get("nome", "")).strip()
            if not nome:
                continue
            cid = str(c.get("id") or nome).strip()
            base, k = cid, 2
            while cid in usados_id:
                cid = f"{base}_{k}"
                k += 1
            usados_id.add(cid)
            rot = c.get("rotulo")
            try:
                rot = int(rot)
            except (TypeError, ValueError):
                rot = None
            if rot is None or rot <= 0 or rot in usados_rot:
                while prox_rot in usados_rot:
                    prox_rot += 1
                rot = prox_rot
            usados_rot.add(rot)
            cor = str(c.get("cor") or PALETA[(rot - 1) % len(PALETA)])
            classes.append({"id": cid, "nome": nome, "rotulo": rot, "cor": cor})
        grupos.append({"nome": str(g.get("nome", "Grupo")).strip() or "Grupo", "classes": classes})
    return {"grupos": grupos}


def carregar(settings) -> dict:
    return normalizar((settings.get(CHAVE, None) if settings is not None else None) or arvore_vazia())


def guardar(settings, arv: dict) -> None:
    settings.set(CHAVE, normalizar(arv))


def classes(arv: dict) -> list[dict]:
    """Todas as classes, com o nome do grupo."""
    return [dict(c, grupo=g["nome"]) for g in arv.get("grupos", []) for c in g.get("classes", [])]


def classe(arv: dict, cid: str) -> dict | None:
    return next((c for c in classes(arv) if c["id"] == cid), None)


def nova_classe(arv: dict, grupo: str, nome: str) -> dict:
    arv = normalizar(arv)
    g = next((x for x in arv["grupos"] if x["nome"] == grupo), None)
    if g is None:
        g = {"nome": grupo, "classes": []}
        arv["grupos"].append(g)
    g["classes"].append({"nome": nome})
    return normalizar(arv)


# ----------------------------------------------------------------------------- árvore em arquivo
def salvar_arvore(caminho, arv: dict) -> Path:
    p = Path(caminho)
    if not p.name.endswith(".json"):
        p = p.with_name(p.name + EXT_ARVORE)
    dados = {"formato": FORMATO_ARVORE, "versao": 1, **normalizar(arv)}
    p.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def ler_arvore(caminho) -> dict:
    try:
        d = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise FormatoInvalido(f"não consegui ler o arquivo ({e})") from e
    if not isinstance(d, dict) or d.get("formato") != FORMATO_ARVORE:
        raise FormatoInvalido("não é uma árvore de classes do Ipê")
    return normalizar(d)


# ----------------------------------------------------------------------------- aplicar a classe
def aplicar(ann, c: dict) -> None:
    """A ROI passa a ser da classe `c`."""
    ann.text = c["nome"]
    meta = dict(ann.meta or {})
    meta.update({"classe": c["id"], "grupo": c.get("grupo", ""), "rotulo": c["nome"], "rotulo_n": c["rotulo"],
                 "cor": c["cor"]})
    ann.meta = meta


def da_classe(ann) -> bool:
    return bool((ann.meta or {}).get("classe"))


# ----------------------------------------------------------------------------- resultados
def exportar_resultados(repo, study_uids: list[str], arv: dict, caminho, anonimo: bool = True) -> tuple[Path, int]:
    """JSON com as classes e os contornos das classes da árvore nos exames dados. Devolve (arquivo, contornos)."""
    from ipe.imaging import measure as M
    ids = {c["id"] for c in classes(arv)}
    casos, contornos = [], 0
    for n, st in enumerate(study_uids, 1):
        info = repo.study_info(st) or {}
        series = {s.series_uid: s for s in repo.series_for_study(st)}
        regs = repo.annotations_for_studies([st])
        itens = []
        for s in series.values():
            insts = {i["sop_uid"]: i for i in repo.instances_for_series(s.series_uid)}
            for r in (x for x in regs if x["series_uid"] == s.series_uid):
                try:
                    a = M.Annotation.from_record(r)
                except Exception:  # noqa: BLE001
                    continue
                if a.kind not in KINDS or (a.meta or {}).get("classe") not in ids:
                    continue
                inst = insts.get(a.frame_key[0], {})
                itens.append({"serie": s.series_uid if not anonimo else f"serie_{s.series_number}",
                              "serie_numero": s.series_number, "serie_descricao": s.description,
                              "imagem": a.frame_key[0], "quadro": a.frame_key[1],
                              "instancia": inst.get("instance_number"),
                              "classe": a.meta["classe"], "tipo": a.kind,
                              "pontos_px": [list(map(float, p)) for p in a.points]})
                contornos += 1
        caso = {"caso": f"caso_{n:04d}", "estudo": st, "data": info.get("study_date", ""),
                "descricao": info.get("description", ""), "contornos": itens}
        if not anonimo:
            caso.update({"paciente": info.get("patient_name", ""), "id": info.get("patient_id", "")})
        casos.append(caso)
    p = Path(caminho)
    if not p.name.endswith(".json"):
        p = p.with_name(p.name + EXT_RESULTADOS)
    dados = {"formato": FORMATO_RESULTADOS, "versao": 1, "criado": datetime.now().strftime("%Y-%m-%dT%H:%M"),
             "classes": classes(normalizar(arv)), "casos": casos}
    p.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    return p, contornos


def ler_resultados(caminho) -> dict:
    try:
        d = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise FormatoInvalido(f"não consegui ler o arquivo ({e})") from e
    if not isinstance(d, dict) or d.get("formato") != FORMATO_RESULTADOS:
        raise FormatoInvalido("não é um arquivo de anotações do Ipê")
    return d


def importar_resultados(repo, dados: dict, store_add) -> tuple[int, int]:
    """Recria os contornos nas imagens que estão no banco (pelo SOPInstanceUID). `store_add(ann)` grava.
    Devolve (criados, sem imagem no banco)."""
    from ipe.imaging import measure as M
    cls = {c["id"]: c for c in dados.get("classes", [])}
    criados = faltou = 0
    for caso in dados.get("casos", []):
        for it in caso.get("contornos", []):
            sop = it.get("imagem", "")
            inst = repo.instance_by_sop(sop) if hasattr(repo, "instance_by_sop") else None
            if not inst:
                faltou += 1
                continue
            a = M.Annotation(it.get("tipo", "polygon"), (sop, int(it.get("quadro", 0) or 0)),
                             [tuple(p) for p in it.get("pontos_px", [])], study_uid=inst.get("study_uid", ""),
                             series_uid=inst.get("series_uid", ""))
            c = cls.get(it.get("classe"))
            if c is not None:
                aplicar(a, c)
            store_add(a)
            criados += 1
    return criados, faltou
