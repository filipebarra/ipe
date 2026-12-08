"""Listas de casos e modo reunião no Ipê Web (0.100.179).

Pedido dele (08/12/2026): *"quero ter acesso às listas no Ipê Web e um modo reunião. Com isso eu quero poder
compartilhar a lista anonimizada. Se for o modo me seguindo eu posso voltar à lista e prosseguir e todos irão
acompanhar; se for no modo livre, cada usuário pode abrir o exame que quiser da lista."*

- `arvore`: pastas e listas que o usuário vê (as do serviço, as dele e as compartilhadas com ele);
- `itens`: os casos de uma lista, na ordem, com o resumo do exame — sem nome, ID e data quando `anon`;
- `adicionar`, `remover`, `criar`: o básico para montar a lista no navegador.

Exige a permissão "Listas de casos e modo reunião" (`case_lists`).

A anonimização dos metadados DICOM (`anonimizar_json`) vale para quem entra numa reunião anonimizada por link de
convidado: o servidor troca o nome e o ID pelo nome do caso e tira nascimento, accession, instituição, médicos e
datas antes de responder. Sem Qt.
"""
from __future__ import annotations

#: etiquetas DICOM (JSON) que saem de uma reunião anonimizada
APAGAR = ("00100030", "00100032", "00101040", "00101060", "00102154", "00101000", "00101001", "00100021",
          "00080050", "00080080", "00080081", "00080090", "00081040", "00081048", "00081050", "00081060",
          "00081070", "00080092", "00080094", "00321032", "00321033", "00400006", "00080020", "00080021",
          "00080022", "00080023", "00080012", "00181000", "00081010", "00200010", "00102160", "00104000")
PERMISSAO = "case_lists"


def _exigir(s) -> None:
    if PERMISSAO not in (getattr(s, "perms", None) or set()):
        raise PermissionError("seu perfil não permite listas de casos")


def _visivel(c, s, lid: int) -> dict:
    from ipe.auth import visibilidade as V
    info = c.repo.case_list_info(lid)
    if info is None:
        raise LookupError("lista não encontrada")
    v = c._visao(s)
    if v is not None and not v.admin and not V.visivel(info, v):
        raise PermissionError("a lista é pessoal de outro usuário")
    return info


def _um(q: dict, k: str) -> str:
    v = q.get(k)
    return str(v[0] if isinstance(v, list) else v or "")


def arvore(c, s, q: dict) -> dict:
    _exigir(s)
    from ipe.auth.visibilidade import com_visao
    with com_visao(s):
        nos = c.repo.case_list_tree()
    return {"listas": [{"id": d["id"], "nome": d["name"], "tipo": d["kind"], "n": d["count"], "pai": d["parent"],
                        "descricao": d.get("description", "")} for d in nos]}


def casos(c, s, lid: int, anon: bool) -> list[dict]:
    """Os casos da lista para a tela e para a reunião. Anonimizada: só o número, o nome do caso, a modalidade e a
    descrição do exame (sem nome, ID e data)."""
    out = []
    for it in c.repo.list_items(lid):
        nome = it.get("friendly_name") or f"Caso {it['n']}"
        d = {"n": it["n"], "study": it["study_uid"], "nome": nome, "presente": bool(it.get("present")),
             "historia": it.get("clinical_summary", ""), "modalidades": it.get("modalities", ""),
             "descricao": it.get("description", ""), "series": it.get("show_series") or [],
             "tem_resposta": bool(it.get("hidden_diagnosis") or it.get("note") or it.get("tags"))}
        if not anon:
            d.update(paciente=it.get("patient_name", ""), id=it.get("patient_id", ""), data=it.get("study_date", ""))
        if d["presente"] and not c.pode_ver(s, d["study"]):
            d["presente"] = False
        out.append(d)
    return out


def itens(c, s, q: dict) -> dict:
    _exigir(s)
    lid = int(_um(q, "id") or 0)
    info = _visivel(c, s, lid)
    anon = _um(q, "anon") in ("1", "true", "sim")
    return {"lista": {"id": lid, "nome": info["name"], "tipo": info["kind"], "descricao": info.get("description", "")},
            "casos": casos(c, s, lid, anon), "anon": anon}


def resposta(c, s, q: dict) -> dict:
    """A resposta, as notas e as tags de um caso (o "Revelar resposta" de quem conduz a reunião)."""
    _exigir(s)
    lid = int(_um(q, "id") or 0)
    _visivel(c, s, lid)
    study = _um(q, "study")
    it = next((x for x in c.repo.list_items(lid) if x["study_uid"] == study), None)
    if it is None:
        raise LookupError("caso não está na lista")
    return {"resposta": it.get("hidden_diagnosis", ""), "notas": it.get("note", ""), "tags": it.get("tags") or [],
            "laudo": it.get("result_text", ""), "patologia": it.get("pathology", "")}


def adicionar(c, s, d: dict) -> dict:
    _exigir(s)
    lid = int(d.get("id") or 0)
    info = _visivel(c, s, lid)
    if info["kind"] in ("folder", "smart"):
        raise ValueError("escolha uma lista (não uma pasta nem uma lista automática)")
    study = str(d.get("study") or "")
    if not study or not c.pode_ver(s, study):
        raise PermissionError("exame não visível")
    novo = c.repo.add_to_case_list(lid, study, str(d.get("nome") or "")[:120])
    c.repo.audit("lista de casos", f"acrescentou um exame à lista {info['name']} (web)", user=s.username,
                 study_uid=study)
    return {"ok": True, "novo": bool(novo)}


def remover(c, s, d: dict) -> dict:
    _exigir(s)
    lid = int(d.get("id") or 0)
    info = _visivel(c, s, lid)
    study = str(d.get("study") or "")
    c.repo.remove_from_case_list(lid, [study])
    c.repo.audit("lista de casos", f"tirou um exame da lista {info['name']} (web)", user=s.username, study_uid=study)
    return {"ok": True}


def criar(c, s, d: dict) -> dict:
    _exigir(s)
    nome = str(d.get("nome") or "").strip()[:120]
    if not nome:
        raise ValueError("dê um nome à lista")
    tipo = "meeting" if d.get("reuniao") else "normal"
    from ipe.auth.visibilidade import com_visao
    with com_visao(s):
        lid = c.repo.create_case_list(nome, tipo)
    c.repo.audit("lista de casos", f"criou a lista {nome} (web)", user=s.username)
    return {"id": lid}


def rota(c, s, method: str, acao: str, query: dict, corpo: dict) -> dict:
    if method == "GET":
        f = {"arvore": arvore, "itens": itens, "resposta": resposta}.get(acao)
        if f is not None:
            return f(c, s, query)
    if method == "POST":
        f = {"adicionar": adicionar, "remover": remover, "criar": criar}.get(acao)
        if f is not None:
            return f(c, s, corpo)
    raise LookupError("rota")


# ------------------------------------------------------------------ anonimizar os metadados
def anonimizar_json(objetos: list, nomes: dict) -> list:
    """DICOM JSON (QIDO ou metadados) sem identificação: `nomes` = {StudyInstanceUID: nome do caso}. O nome do
    paciente vira o nome do caso; o ID, "CASO n"; o resto que identifica sai."""
    out = []
    for o in objetos or []:
        if not isinstance(o, dict):
            out.append(o)
            continue
        o = dict(o)
        st = ""
        v = o.get("0020000D", {}).get("Value") if isinstance(o.get("0020000D"), dict) else None
        if v:
            st = str(v[0])
        nome = nomes.get(st) or "Caso"
        for t in APAGAR:
            o.pop(t, None)
        if "00100010" in o:
            o["00100010"] = {"vr": "PN", "Value": [{"Alphabetic": nome}]}
        if "00100020" in o:
            o["00100020"] = {"vr": "LO", "Value": [nome.upper()[:64]]}
        out.append(o)
    return out
