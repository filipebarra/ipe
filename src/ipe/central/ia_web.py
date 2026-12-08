"""0.100.10: pedir CAD/IA pelo visualizador web e acompanhar.

A IA roda **no servidor**, pela mesma fila do automático da chegada (`AutomationEngine`): uma por vez, com a janela
"Tarefas de IA" do Ipê mostrando as mesmas tarefas. O navegador lista as ferramentas que servem para o exame (com a
série que cada uma usaria, ou por que não serve), pede uma (com a série sugerida ou outra) e acompanha as tarefas
do exame — as pedidas por ele e as automáticas — com a etapa, e cancela as dele.

Só para quem tem a permissão de pedir CAD/IA (`ai`).
"""
from __future__ import annotations

import time

PERMISSAO = "ai"


def _exigir(s) -> None:
    if PERMISSAO not in (getattr(s, "perms", None) or set()):
        raise PermissionError("seu perfil não permite pedir CAD/IA (ai)")


def _motor(c):
    eng = getattr(c, "auto", None)
    if eng is None:
        raise RuntimeError("este servidor não tem a fila de IA ligada")
    return eng


def _estudo(c, s, study: str) -> str:
    if not study or not c.pode_ver(s, study):
        raise PermissionError("exame fora do seu acesso")
    return study


def ferramentas(c, s, q: dict) -> dict:
    from ipe.ai import totalseg as TS
    _exigir(s)
    eng = _motor(c)
    study = _estudo(c, s, (q.get("study") or [""])[0])
    lista = eng.ferramentas_do_exame(study)
    descr = {x.series_uid: f"{x.series_number or '–'} · {x.modality} · {x.description or ''}"
             for x in c.repo.series_for_study(study)}
    from ipe.automation.engine import MAMA_TIPOS
    for f in lista:
        f["serie_rotulo"] = descr.get(f["serie"] or "", "")
        f["sem_pacote"] = f["tipo"] in MAMA_TIPOS          # 0.100.106: mamografia não usa o pacote de segmentação
    instalado = bool(getattr(eng, "_seg_simular", False) or TS.instalado(eng.settings))
    lista += externos_do_exame(c, study, eng.settings, descr)
    return {"ferramentas": lista, "instalado": instalado}


# ------------------------------------------------------------------ 0.100.179: modelos externos
PREFIXO_EXTERNO = "externo:"


def externos_do_exame(c, study: str, settings, descr: dict) -> list[dict]:
    """Os modelos externos ligados e aceitos no servidor, com a série que cada um usaria (a maior que serve)."""
    from ipe.ai import externos as X
    from ipe.ai import tarefas as TA
    if not X.ligado(settings):
        return []
    series = [x for x in c.repo.series_for_study(study) if (x.modality or "").upper() not in
              ("SEG", "SR", "PR", "KO", "RTSTRUCT")]
    ativas = {t.ferramenta for t in TA.REGISTRO.tarefas() if t.study_uid == study and t.ativa}
    out = []
    for m in X.modelos(settings):
        ok, motivo = X.pode_rodar(settings, m)
        if not ok:
            continue
        melhor, n_melhor, por_que = None, -1, ""
        for x in series:
            n = int(getattr(x, "num_images", 0) or 0) or len(c.repo.instances_for_series(x.series_uid))
            serve, por_que_ = X.serve(m, x.modality or "", n)
            if serve and n > n_melhor:
                melhor, n_melhor = x.series_uid, n
            elif not serve:
                por_que = por_que_
        out.append({"tipo": PREFIXO_EXTERNO + m.id, "titulo": m.nome + (" (remoto)" if m.tipo == "remoto" else ""),
                    "serie": melhor, "serie_rotulo": descr.get(melhor or "", ""), "motivo": "" if melhor else por_que,
                    "ja_feita": False, "andando": m.nome in ativas, "sem_pacote": False, "externo": True,
                    "remoto": m.tipo == "remoto", "destino": m.destino(), "descricao": m.descricao,
                    "pesquisa": m.pesquisa})
    return out


def _pedir_externo(c, s, eng, study: str, mid: str, serie: str | None) -> int:
    import threading

    from ipe.ai import externos as X
    from ipe.ai import tarefas as TA
    m = X.modelo(eng.settings, mid)
    if m is None:
        raise KeyError("modelo externo desconhecido")
    ok, motivo = X.pode_rodar(eng.settings, m)
    if not ok:
        raise PermissionError(motivo)
    if not serie:
        raise ValueError("escolha a série")
    info = c.repo.study_info(study) or {}
    cancelado = []
    t = TA.REGISTRO.nova(m.nome, study, f"{info.get('patient_name', '')} {info.get('description', '')}".strip(),
                         f"manual · {s.username}", TA.PREPARANDO, cancelar=lambda: cancelado.append(1))

    def andar(f, total, txt=""):
        TA.REGISTRO.mudar(t.id, TA.RODANDO, etapa=f"{txt} {int(100 * f / max(total, 1))}%".strip())

    def trabalho():
        try:
            out = X.rodar(c.repo, c.repo.db, c.storage, eng.settings, study, serie, m, andar,
                          lambda: bool(cancelado), s.username)
            TA.REGISTRO.mudar(t.id, TA.PRONTO, etapa="", mensagem=X.texto_do_resultado(out).replace("\n", " · ")[:300])
        except X.Cancelado:
            TA.REGISTRO.mudar(t.id, TA.CANCELADO, etapa="", mensagem="cancelado; nada gravado")
        except Exception as e:  # noqa: BLE001
            TA.REGISTRO.mudar(t.id, TA.ERRO, etapa="", mensagem=str(e).splitlines()[0][:300])
    threading.Thread(target=trabalho, name="modelo-externo-web", daemon=True).start()
    return t.id


def _tarefa(t, s) -> dict:
    from ipe.ai import tarefas as TA
    agora = time.time()
    dur = ((t.fim or agora) - t.inicio) if t.inicio else 0.0
    minha = t.origem == f"manual · {s.username}"
    return {"id": t.id, "ferramenta": t.ferramenta, "estado": t.estado, "rotulo": TA.ROTULO.get(t.estado, t.estado),
            "etapa": t.etapa, "mensagem": t.mensagem, "origem": t.origem, "segundos": round(dur),
            "ativa": t.ativa, "pode_cancelar": t.ativa and (minha or "configure" in (s.perms or set()))}


def tarefas(c, s, q: dict) -> dict:
    from ipe.ai import tarefas as TA
    _exigir(s)
    study = _estudo(c, s, (q.get("study") or [""])[0])
    TA.REGISTRO.conferir()
    return {"tarefas": [_tarefa(t, s) for t in TA.REGISTRO.tarefas() if t.study_uid == study][:30]}


def pedir(c, s, corpo: dict) -> dict:
    _exigir(s)
    eng = _motor(c)
    study = _estudo(c, s, str(corpo.get("study") or ""))
    tipo = str(corpo.get("tipo") or "")
    serie = str(corpo.get("serie") or "") or None
    if serie and serie not in {x.series_uid for x in c.repo.series_for_study(study)}:
        raise ValueError("série de outro exame")
    if tipo.startswith(PREFIXO_EXTERNO):
        tid = _pedir_externo(c, s, eng, study, tipo[len(PREFIXO_EXTERNO):], serie)
    else:
        tid = c.ponte.chamar(lambda: eng.pedir(study, tipo, serie, s.username))
    c.repo.audit("ia", f"{tipo} pedida pelo navegador", user=s.username, study_uid=study)
    return {"ok": True, "tarefa": tid}


def cancelar(c, s, corpo: dict) -> dict:
    from ipe.ai import tarefas as TA
    _exigir(s)
    tid = int(corpo.get("id") or 0)
    t = next((x for x in TA.REGISTRO.tarefas() if x.id == tid), None)
    if t is None or not c.pode_ver(s, t.study_uid):
        raise KeyError("tarefa não encontrada")
    if not _tarefa(t, s)["pode_cancelar"]:
        raise PermissionError("só quem pediu (ou quem configura) cancela esta tarefa")
    return {"ok": bool(c.ponte.chamar(lambda: TA.REGISTRO.cancelar(tid)))}
