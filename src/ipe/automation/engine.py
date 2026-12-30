"""Motor de automação: roda enquanto o programa está aberto (também minimizado na bandeja).

- a cada 30 s confere as buscas agendadas vencidas;
- exames que chegam (C-STORE) ou terminam de baixar disparam a pré-busca de
  anteriores e o roteamento (esperando o exame terminar de chegar);
- abrir um exame também dispara a pré-busca;
- a limpeza roda uma vez por dia e sempre que o disco passar do limite (checado a cada hora).
"""

from __future__ import annotations

from pathlib import Path
import logging
import threading
import time
from datetime import date, datetime

from PySide6.QtCore import QObject, QTimer, Signal

from ipe.network import nodes as NODES
from ipe.automation import retention
from ipe.automation.rules import (
    DEFAULT_PRIORS, DEFAULT_RETENTION, date_range, next_run, prior_rule_for, route_matches, select_priors,
)

log = logging.getLogger(__name__)
QUIET_SECONDS = 15          # exame "terminou de chegar" depois deste tempo sem imagens novas
ESPERA_ROTA = 120           # 0.100.198: rota de IAs — segundos de calma (sem envio, IA ou imagem) antes de apagar



#: 0.100.106: as IAs de mamografia que se pedem à mão (Ipê Web, botão direito ▸ IA no banco)
MAMA_TIPOS = {"mama_densidade": "Densidade mamária (BI-RADS)",
              "mama_calc": "Calcificações vasculares da mama",
              "mama_implante": "Implante de silicone: tirar o silicone",
              "mama_dce": "Dinâmica da mama: alinhar as fases"}               # 0.100.119: RM, não mamografia
TITULO_IMPLANTE = "Implante de silicone"
_MAMA_MANUAL = threading.Lock()

class AutomationEngine(QObject):
    notify = Signal(str, str)        # título, texto
    changed = Signal()
    implante_corrigido = Signal(str)   # estudo que ganhou cópias sem implante (0.97)
    segmentacao_pronta = Signal(str, object)   # estudo, saída da segmentação de órgãos automática (0.99)
    gestao_mudou = Signal()                    # 0.99.6: uma regra da gestão automática rodou ou começou
    mama_medida = Signal(str)                  # 0.100.78: mamografia medida que chegou (gravar o SR sem conferência)

    def __init__(self, repo, db, net, settings, paths, open_uids=lambda: set(), parent=None,
                 cache=None, storage=None):
        super().__init__(parent)
        self.repo, self.db, self.net, self.settings, self.paths = repo, db, net, settings, paths
        self.storage = Path(storage if storage is not None else paths.storage)         # 0.100.122: a pasta de arquivos do local em uso (troca em set_source)
        self.open_uids = open_uids
        self.cache = cache               # cache de quadros do visualizador (pré-cálculo da dinâmica)
        self.trash_root = paths.data / "Lixeira"
        # 0.100.116: pacientes que ficaram sem exame (o rodapé contava "168 pacientes, 14 estudos") — uma vez, ao abrir
        from ipe.db.repository import Repository
        if isinstance(repo, Repository):
            import threading

            def _limpar():
                try:
                    repo.limpar_pacientes_sem_exame()
                except Exception:  # noqa: BLE001
                    log.exception("limpar pacientes sem exame")
            threading.Thread(target=_limpar, name="pacientes-sem-exame", daemon=True).start()
        from ipe.ai import saidas_ia as SI
        SI.registrar(self.settings, self.db, self.storage)      # 0.100.124: série colorida e destinos de todas as IAs
        self._arriving: dict[str, float] = {}         # estudo -> última imagem recebida
        self._ultima_imagem: dict[str, float] = {}    # 0.100.198: estudo -> última imagem (novo ou não)
        self._rota: dict[str, dict] = {}              # 0.100.198: estudos a apagar depois que o resultado foi enviado
        self._recent_prefetch: dict[str, float] = {}  # estudo -> quando buscou anteriores
        self._job_tags: dict[int, dict] = {}          # tarefa de download -> o que fazer ao terminar
        self._implante_rodando: set[str] = set()      # exames com a correção do implante em curso
        self._dce_rodando: set[str] = set()           # 0.100.119: exames com o alinhamento da dinâmica em curso
        self._seg_fila: list[tuple] = []               # (exame, "abdome"|"coluna") esperando o TotalSegmentator
        self._seg_tarefas: dict[tuple, int] = {}       # (exame, tipo) -> id em ai/tarefas.REGISTRO (0.99.32)
        self._seg_simular = False                      # testes: o trabalhador devolve rótulos conhecidos
        self._seg_escolhida: dict[tuple, str] = {}     # 0.100.10: (exame, tipo) -> série pedida à mão
        self._ext_fila: list[tuple] = []               # 0.100.192: (exame, "ext:<id>", série|None, tarefa) dos modelos externos
        self._ext_rodando = False
        self._gestao_rodando: set[int] = set()        # regras da gestão automática em curso (0.99.6)
        self._gestao_tentativas: dict[int, int] = {}  # regra -> repetições depois de erro
        self._last_retention = 0.0
        self._last_disk_check = 0.0
        # 0.100.57: densidade e calcificações vasculares de toda mamografia que chega (e do banco, uma vez)
        from ipe.automation import mama_auto as MA
        self.mama = MA.Fila(repo, settings=settings, depois_de_medir=self._mama_medida_na_linha)
        self.mama_medida.connect(self._mama_sem_conferir)
        self.timer = QTimer(self)
        self.timer.setInterval(30_000)
        self.timer.timeout.connect(self.tick)
        net.received.connect(self.on_received)
        net.job_finished.connect(self.on_job_finished)
        self._ensure_defaults()

    # ------------------------------------------------------------ configuração

    def set_source(self, repo, db, trash_root=None, storage=None) -> None:
        """Troca o banco (troca de local); a lixeira e a pasta de arquivos passam a ser as do local.

        0.100.122: antes só o banco trocava; as séries geradas pelas IAs continuavam indo para a pasta do computador
        e ficavam no banco do HD externo com o caminho dela (sem ela naquele computador, não abriam)."""
        self.repo, self.db = repo, db
        if storage is not None:
            self.storage = Path(storage)
        from ipe.ai import saidas_ia as SI
        SI.registrar(self.settings, self.db, self.storage)
        self.mama.parar()
        from ipe.automation import mama_auto as MA
        self.mama = MA.Fila(repo, settings=self.settings, depois_de_medir=self._mama_medida_na_linha)
        if trash_root is not None:
            self.trash_root = trash_root

    def _ensure_defaults(self) -> None:
        if not self.repo.rules("prior"):
            for name, cfg in DEFAULT_PRIORS:
                self.repo.save_rule({"kind": "prior", "name": name, "active": False,
                                     "config": {**cfg, "on_receive": True, "on_open": True}})

    @property
    def policy(self) -> dict:
        return {**DEFAULT_RETENTION, **(self.settings.get("retention") or {})}

    def start(self) -> None:
        now = datetime.now()
        for r in self.repo.rules("query") + self.repo.rules("gestao"):
            if r["active"] and (r["next_run"] is None or r["next_run"] < now):
                self.repo.save_rule({"id": r["id"], "next_run": next_run(r["config"].get("schedule", {}), now)})
        self.timer.start()

    def stop(self) -> None:
        self.timer.stop()
        self.mama.parar()

    # ------------------------------------------------------------ 0.100.57: densidade e calcificações na chegada
    def mama_ia(self, study_uid: str, info: dict | None = None) -> bool:
        """Mamografia que chegou (rede, PACS, importação, envio ao servidor): mede a densidade e as calcificações
        vasculares em segundo plano, para o médico confirmar ao abrir. Pode ser chamada de outra linha."""
        from ipe.automation import mama_auto as MA
        if not MA.ligado(self.settings) or not MA.local(self.repo):
            return False
        info = info if info is not None else self.repo.study_info(study_uid)
        if not MA.e_mamografia(info):
            return False
        return self.mama.pedir(study_uid)

    def conferir_protocolo(self, study_uid: str, info: dict | None = None) -> bool:
        """0.100.93: RM que chegou: confere o protocolo (só cabeçalho) contra a referência do exame e do aparelho, em
        segundo plano; o resultado vai para a coluna "Protocolo (RM)" do banco. Sem referência cadastrada, nada."""
        from ipe.automation import mama_auto as MA
        from ipe.imaging import protocolo_rm as PR
        if not PR.ligado(self.settings) or not MA.local(self.repo):
            return False
        info = info if info is not None else self.repo.study_info(study_uid)
        if not info or "MR" not in str(info.get("modalities") or "").upper():
            return False
        if not PR.referencias(self.settings):
            return False
        repo, settings = self.repo, self.settings

        def rodar():
            try:
                r = PR.conferir_exame(repo, settings, study_uid)
                if r.get("estado") not in ("sem_rm", "sem_referencia"):
                    self.changed.emit()
            except Exception:  # noqa: BLE001
                log.exception("conferência do protocolo de RM")
        import threading
        threading.Thread(target=rodar, name="protocolo-rm", daemon=True).start()
        return True

    def _mama_medida_na_linha(self, study_uid: str, out: dict, da_varredura: bool) -> None:
        """Na linha da fila: só o exame que chegou (não a varredura do banco) e só com a opção ligada."""
        from ipe.automation import mama_auto as MA
        if not da_varredura and MA.sem_conferir(self.settings) and (out.get("densidade") or out.get("calc_vascular")):
            self.mama_medida.emit(study_uid)              # a tela (ou o servidor) faz o resto na linha dela

    def _mama_sem_conferir(self, study_uid: str) -> None:
        """0.100.78: aceitar a medida sem conferência — grava o SR, as imagens marcadas e o resumo e, se houver
        destinos, manda ao PACS. Quem abrir o exame ainda confirma ou corrige (o SR é refeito e reenviado)."""
        from ipe.ai import mama_sr as MS
        from ipe.ai import tarefas as TA
        repo, db, storage, settings = self.repo, self.db, self.storage, self.settings
        info = repo.study_info(study_uid) or {}
        nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip()
        tid = TA.REGISTRO.nova("SR da mamografia (sem conferência)", study_uid, nome, "automática", TA.RODANDO).id

        def trabalho():
            return MS.gravar_sem_conferir(repo, db, storage, study_uid)

        def pronto(out, err) -> None:
            if err is not None:
                TA.REGISTRO.mudar(tid, TA.ERRO, mensagem=str(err))
                return
            if not out:
                TA.REGISTRO.mudar(tid, TA.VAZIO, mensagem="nada para gravar")
                return
            n = MS.enviar(self.net, repo, settings, study_uid, out, ao_enfileirar=self.vigiar_rota(study_uid))
            TA.REGISTRO.mudar(tid, TA.PRONTO, mensagem="SR gravado" + (f" e enviado a {n} destino(s)" if n else ""))
            self.changed.emit()

        self.net.run_async(trabalho, pronto)

    def mama_chegada(self, study_uids) -> None:
        for u in study_uids or []:
            try:
                self.mama_ia(u)
            except Exception:  # noqa: BLE001
                pass

    def varrer_mamografias(self) -> int:
        """Uma vez por versão do método: as mamografias do banco que ainda não têm a medida (ver mama_auto)."""
        from ipe.automation import mama_auto as MA
        if not MA.ligado(self.settings) or not MA.local(self.repo):
            return 0
        fila, settings = self.mama, self.settings

        def varrer():                       # a conta de milhares de exames não trava a tela
            try:
                MA.varrer_banco(fila, settings)
            except Exception:  # noqa: BLE001
                log.exception("varrer as mamografias do banco")
        import threading
        threading.Thread(target=varrer, name="mama-varredura", daemon=True).start()
        return 1

    def _search_nodes(self, node_id=None) -> list[dict]:
        nodes = [n for n in self.repo.nodes(only_active=True, todos=True) if n["kind"] in NODES.CONSULTA]
        if node_id:
            return [n for n in nodes if n["id"] == node_id]
        return [n for n in nodes if n["use_in_search"]]

    # ------------------------------------------------------------ relógio
    def tick(self, now: datetime | None = None) -> None:
        now = now or datetime.now()
        for r in self.repo.rules("query"):
            if r["active"] and r["next_run"] is not None and r["next_run"] <= now:
                self.run_query(r, now)
        for r in self.repo.rules("gestao"):
            if r["active"] and r["next_run"] is not None and r["next_run"] <= now:
                self.rodar_gestao(r, now)
        self.conferir_rota()
        # exames que terminaram de chegar
        t = time.monotonic()
        for uid, last in list(self._arriving.items()):
            if t - last >= QUIET_SECONDS:
                del self._arriving[uid]
                self.study_arrived(uid, "received")
        pol = self.policy
        if pol.get("enabled"):
            if time.time() - self._last_retention > 24 * 3600:
                self.run_retention()
            elif time.time() - self._last_disk_check > 3600:
                self._last_disk_check = time.time()
                pct, _t = retention.disk_usage(self.storage)
                if pct > float(pol.get("disk_high_pct") or 101):
                    self.run_retention()

    # ------------------------------------------------------------ buscas agendadas
    def run_query(self, rule: dict, now: datetime | None = None) -> None:
        now = now or datetime.now()
        cfg = rule["config"]
        self.repo.save_rule({"id": rule["id"], "last_run": now,
                             "next_run": next_run(cfg.get("schedule", {}), now)})
        nodes = self._search_nodes(cfg.get("node_id"))
        if not nodes:
            self.repo.add_job_run("query", rule["name"], "error", 0, "nenhum nó de busca ativo", rule["id"])
            self.changed.emit()
            return
        d_from, d_to = date_range(cfg.get("date", "today"), now)
        filters = {k: v for k, v in (cfg.get("filters") or {}).items() if v}
        filters.update({"date_from": d_from, "date_to": d_to})
        ident = self.repo.identity(cfg.get("identity_id"))
        started = datetime.now()

        def done(res, err) -> None:
            if err is not None:
                self.repo.add_job_run("query", rule["name"], "error", 0, str(err), rule["id"], started)
                self.changed.emit()
                return
            rows, errors = res
            local = self.repo.instance_counts([r["study_uid"] for r in rows])
            new = [r for r in rows if local.get(r["study_uid"], 0) < max(1, r["num_images"] or 1)]
            new = new[: int(cfg.get("max_studies", 50))]
            if cfg.get("action", "download") == "download":
                # 0.99.36: o que a regra baixa vai para o compartilhado; para o banco do dono, se a
                # regra pessoal pedir (antes ia para o banco de quem estivesse logado)
                dono = rule.get("dono", "") if cfg.get("banco_do_dono") else ""
                for r in new:
                    job = self.net.retrieve(self.repo.node(r["node_id"]), ident, r["study_uid"],
                                            f"{rule['name']}: {r['patient_name']} {r['modalities']} {r['description']}",
                                            banco=(dono, ""))
                    self._job_tags[job.id] = {"list": cfg.get("add_to_list"), "unread": True}
            msg = f"{len(rows)} encontrado(s), {len(new)} novo(s)" + (f"; {'; '.join(errors)}" if errors else "")
            self.repo.add_job_run("query", rule["name"], "error" if errors and not rows else "ok",
                                  len(new), msg, rule["id"], started)
            if new:
                verb = "baixando" if cfg.get("action", "download") == "download" else "no PACS"
                self.notify.emit(rule["name"], f"{len(new)} exame(s) novo(s) — {verb}")
            self.changed.emit()
        self.net.search(nodes, ident, filters, done)

    # ------------------------------------------------------------ chegada de exames
    # ------------------------------------------------------------ 0.100.198: rota de IAs
    def vigiar_rota(self, study_uid: str):
        """Antes de uma IA automática mandar o resultado: com "apagar depois do envio" ligado, devolve o aviso que o
        envio chama com os trabalhos que de fato entraram na fila (`destinos.enviar(ao_enfileirar=…)`); desligado,
        None. O exame só sai do banco com **confirmação positiva de cada destino esperado** (`conferir_rota`)."""
        from ipe.ai import saidas_ia as SI
        if not study_uid or SI.apagar_apos_envio(self.settings) == SI.MANTER:
            return None
        r = self._rota.setdefault(study_uid, {"falhou": "", "ultimo": time.monotonic(), "pendentes": 0,
                                              "esperados": set(), "ok": set()})
        r["pendentes"] += 1
        r["ultimo"] = time.monotonic()

        def enfileirados(jobs, n_destinos: int) -> None:
            r["pendentes"] = max(0, r["pendentes"] - 1)
            r["ultimo"] = time.monotonic()
            if not jobs:
                r["falhou"] = r["falhou"] or "nada foi enviado (sem séries depois do filtro, ou sem destino)"
            elif len(jobs) < n_destinos:
                r["falhou"] = r["falhou"] or f"{n_destinos - len(jobs)} destino(s) não entraram na fila"
            for j in jobs:
                r["esperados"].add(j.id)
                if getattr(j, "status", "") in ("done", "error", "cancelled"):
                    self._rota_envio_terminou(j)
        return enfileirados

    def _rota_envio_terminou(self, job) -> None:
        for uid in job.study_uids or []:
            r = self._rota.get(uid)
            if r is None or job.id not in r["esperados"]:
                continue
            r["ultimo"] = time.monotonic()
            a_enviar, enviadas = int(getattr(job, "a_enviar", 0) or 0), int(getattr(job, "enviadas", 0) or 0)
            if job.status == "done" and a_enviar > 0 and enviadas == a_enviar:
                r["ok"].add(job.id)
            elif job.status != "done":
                r["falhou"] = r["falhou"] or (job.message or job.status)
            else:
                r["falhou"] = r["falhou"] or f"entrega não confirmada ({enviadas} de {a_enviar} arquivos)"

    def _pendente_na_rota(self, uid: str) -> str:
        """Por que ainda não dá para apagar ("" = pode)."""
        from ipe.ai import tarefas as TA
        if any(j.active and j.kind == "send" and uid in (j.study_uids or []) for j in list(self.net.jobs)):
            return "envio em andamento"
        if TA.REGISTRO.ativas(uid):
            return "IA rodando ou na fila"
        agora = time.monotonic()
        if uid in self._arriving or agora - self._ultima_imagem.get(uid, 0.0) < ESPERA_ROTA:
            return "imagens chegando"
        if agora - self._rota[uid]["ultimo"] < ESPERA_ROTA:
            return "esperando"
        try:
            if uid in (self.open_uids() or set()):
                return "aberto"
        except Exception:  # noqa: BLE001
            pass
        return ""

    def conferir_rota(self) -> int:
        """Apaga (ou manda para a lixeira) os exames vigiados cujo resultado já chegou a todos os destinos sem erro.
        Devolve quantos saíram."""
        from ipe.ai import saidas_ia as SI
        modo = SI.apagar_apos_envio(self.settings)
        if modo == SI.MANTER:
            self._rota.clear()
            return 0
        n = 0
        for uid in list(self._rota):
            r = self._rota[uid]
            info = {}
            try:
                info = self.repo.study_info(uid) or {}
            except Exception:  # noqa: BLE001
                pass
            nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip() or uid
            if r["falhou"] and not r["pendentes"]:
                del self._rota[uid]
                self.repo.add_job_run("rota_ia", "Rota de IAs", "error", 0,
                                      f"{nome}: não apaguei — envio com erro ({r['falhou']})", None, datetime.now())
                continue
            if r["falhou"] or r["pendentes"] or not r["esperados"] or r["ok"] != r["esperados"]:
                continue                     # falta confirmar a entrega em algum destino
            if self._pendente_na_rota(uid):
                continue
            del self._rota[uid]
            inicio = datetime.now()
            motivo = "rota de IAs: resultado enviado aos destinos"
            try:
                if not info:
                    continue
                trava = getattr(self.repo, "study_locked", None)
                if callable(trava) and trava(uid):
                    raise PermissionError("exame com cadeado")
                if modo == SI.LIXEIRA:
                    from ipe.automation.rules import StudyStat
                    st = StudyStat(uid, info.get("patient_name", ""), info.get("description", ""),
                                   info.get("modalities", ""), "", datetime.now(), None, 0)
                    retention.trash_study(self.repo, st, self.storage, self.trash_root, motivo)
                    feito = "mandado para a lixeira"
                else:
                    self.repo.delete_study(uid, self.storage)
                    self.repo.log_deletion(uid, info.get("patient_name", ""), info.get("description", ""), motivo,
                                           "purge")
                    feito = "apagado definitivamente"
                n += 1
                self.repo.add_job_run("rota_ia", "Rota de IAs", "ok", 1, f"{nome}: {feito}", None, inicio)
            except Exception as e:  # noqa: BLE001 - cadeado, arquivo preso…
                log.warning("rota de IAs: não apaguei %s: %s", uid, e)
                self.repo.add_job_run("rota_ia", "Rota de IAs", "error", 0, f"{nome}: não apaguei — {e}", None, inicio)
        if n:
            self.changed.emit()
        return n

    def on_received(self, result, origin: str) -> None:
        if origin != "received":
            return                              # downloads são tratados quando a tarefa termina
        now = time.monotonic()
        for uid in result.new_studies:
            self._arriving[uid] = now
        for uid in getattr(result, "studies", ()) or ():
            self._ultima_imagem[uid] = now

    def on_job_finished(self, job) -> None:
        if job.kind == "send":
            self._rota_envio_terminou(job)
        if job.kind != "retrieve" or job.status != "done":
            self._job_tags.pop(job.id, None)
            return
        uid = job.study_uids[0]
        tag = self._job_tags.pop(job.id, {})
        if getattr(job, "transito", False):     # 0.100.110: passagem para o cliente: as regras são as do cliente
            return
        if getattr(job, "sem_regras", False):   # 0.100.115: lote "só baixar"
            return
        if tag.get("prefetch"):
            if tag.get("was_new"):
                self.repo.set_study_origin(uid, "prefetch")
            # o anterior também abre lado a lado no protocolo: chega já com o implante corrigido
            from ipe.automation import implante as IMP
            if IMP.config(self.settings, IMP.CHAVE_ANTERIORES):
                self.corrigir_implantes(uid)
            return                              # anterior não dispara nova pré-busca
        if tag.get("list"):
            self.repo.add_to_case_list(int(tag["list"]), uid)
        self.study_arrived(uid, "retrieved")

    def study_arrived(self, study_uid: str, origin: str) -> None:
        info = self.repo.study_info(study_uid)
        if info is None:
            return
        for r in self.repo.rules("route"):
            cfg = r["config"]
            if not r["active"] or not cfg.get("node_id") or not route_matches(cfg, info, origin):
                continue
            node = self.repo.node(cfg["node_id"])
            if node is None:
                continue
            try:
                self.net.send(node, self.repo.identity(cfg.get("identity_id")), [study_uid],
                              f"Roteamento {r['name']}: {info.get('patient_name', '')} {info.get('description', '')}")
                self.repo.add_job_run("route", r["name"], "ok", 1, f"{info.get('description', '')} → {node['name']}",
                                      r["id"])
            except Exception as e:  # noqa: BLE001
                self.repo.add_job_run("route", r["name"], "error", 0, str(e), r["id"])
        self.prefetch(study_uid, "receive")
        self.precalcular_dinamica(study_uid, info)
        self.alinhar_dinamica(study_uid, info)
        self.corrigir_implantes(study_uid, info)
        self.mama_ia(study_uid, info)
        self.conferir_protocolo(study_uid, info)
        self.segmentar_orgaos(study_uid, info)
        self.segmentar_coluna(study_uid, info)
        self.cefalometria(study_uid, info)
        self.indices_cranio(study_uid, info)
        self.niveis_linfonodais(study_uid, info)
        self.ias_genericas(study_uid, info)
        self.modelos_externos(study_uid, info)
        self.changed.emit()

    # ------------------------------------------------------------ exames importados (0.99.1)
    def cad_ia_importados(self, resultado) -> list[str]:
        """Importação pela tela (pasta, arquivos, ZIP, arrastar): o CAD/IA da chegada vale também.

        Até a 0.99.0 o implante e a segmentação automáticos só rodavam no exame que chegava pela rede
        (recebido ou baixado). Aqui roda só o CAD/IA — o roteamento e a pré-busca continuam sendo da
        chegada pela rede. Só os exames que ganharam imagens novas; os repetidos não."""
        novas = set(getattr(resultado, "new_series", None) or [])
        if not novas:
            return []
        feitos = []
        for uid in sorted(getattr(resultado, "studies", None) or []):
            try:
                if not novas & {s.series_uid for s in self.repo.series_for_study(uid)}:
                    continue
            except Exception:  # noqa: BLE001
                continue
            info = self.repo.study_info(uid)
            if info is None:
                continue
            self.corrigir_implantes(uid, info)
            self.mama_ia(uid, info)
            self.conferir_protocolo(uid, info)
            self.segmentar_orgaos(uid, info)
            self.segmentar_coluna(uid, info)
            self.cefalometria(uid, info)
            self.indices_cranio(uid, info)
            self.niveis_linfonodais(uid, info)
            self.ias_genericas(uid, info)
            feitos.append(uid)
        return feitos

    # ------------------------------------------------------------ implante corrigido na chegada
    def corrigir_implantes(self, study_uid: str, info: dict | None = None, forcar: bool = False,
                           quem: str = "") -> int:
        """Mamografia com prótese: grava, no banco local, a cópia com o implante corrigido (0.97).

        Roda em segundo plano. A original fica como chegou; a cópia não vai ao PACS. Desliga em
        Preferências ▸ Mamografia. `forcar` (0.100.106): pedida à mão (Ipê Web, botão direito no banco), roda mesmo
        com a correção na chegada desligada. Devolve o número da tarefa (0 = não começou)."""
        from ipe.automation import implante as IMP
        if (not forcar and not IMP.ligado(self.settings)) or study_uid in self._implante_rodando:
            return 0
        info = info if info is not None else self.repo.study_info(study_uid)
        if info is None or "MG" not in (info.get("modalities") or "").upper():
            return 0
        self._implante_rodando.add(study_uid)
        inicio = datetime.now()
        from ipe.ai import tarefas as TA
        origem = (f"manual · {quem}" if quem else "manual") if forcar else "automática"
        tid = TA.REGISTRO.nova(TITULO_IMPLANTE, study_uid,
                               f"{info.get('patient_name', '')} {info.get('description', '')}".strip(),
                               origem, TA.RODANDO).id
        repo, db, storage = self.repo, self.db, self.storage
        so_marca = bool(IMP.config(self.settings, IMP.CHAVE_SO_COM_MARCA))

        def trabalho():
            return IMP.processar(repo, db, storage, study_uid, so_com_marca=so_marca)

        def pronto(out, err) -> None:
            self._implante_rodando.discard(study_uid)
            nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip()
            if err is not None:
                TA.REGISTRO.mudar(tid, TA.ERRO, mensagem=str(err))
            elif out and out.get("corrigidas"):
                TA.REGISTRO.mudar(tid, TA.PRONTO, mensagem=f"{out['corrigidas']} imagem(ns) corrigida(s)")
            else:
                TA.REGISTRO.mudar(tid, TA.VAZIO, mensagem="nenhuma imagem com implante")
            if err is not None:
                self.repo.add_job_run("implante", "Implante na chegada", "error", 0, f"{nome}: {err}",
                                      None, inicio)
            elif out.get("vistas"):
                self.repo.add_job_run("implante", "Implante na chegada",
                                      "ok" if out["corrigidas"] else "vazio", out["corrigidas"],
                                      f"{nome}: {IMP.resumo(out)}", None, inicio)
            if out and out.get("corrigidas"):
                self.implante_corrigido.emit(study_uid)
                from ipe.automation import destinos as DEST
                DEST.enviar(self.net, self.repo, study_uid, out.get("series"),
                            IMP.config(self.settings, IMP.CHAVE_DESTINOS), f"Sem implante: {nome}", "implante",
                            ao_enfileirar=self.vigiar_rota(study_uid))
            self.changed.emit()

        self.net.run_async(trabalho, pronto)
        return tid

    # ------------------------------------------------------------ 0.100.106: mamografia à mão (Web, banco)
    def _ferramentas_mama(self, study_uid: str, ativas: set) -> list[dict]:
        """Densidade, calcificações vasculares e "tirar o silicone" na lista de IAs do exame com MG."""
        info = self.repo.study_info(study_uid) or {}
        mods = str(info.get("modalities") or "").upper()
        out = self._ferramenta_dce(study_uid, ativas) if "MR" in mods else []
        if "MG" not in mods:
            return out
        from ipe.ai import calc_vascular as C
        from ipe.ai import densidade_nyu as N
        from ipe.automation import implante as IMP
        from ipe.imaging import densidade_revisao as R
        from ipe.imaging import mammo as M
        mg = [s for s in self.repo.series_for_study(study_uid)
              if (s.modality or "").upper() == "MG" and not M.serie_sem_implante(s.description)]
        serie = mg[0].series_uid if mg else None
        for tipo, titulo in MAMA_TIPOS.items():
            if tipo == "mama_dce":
                continue
            motivo, feita = "", False
            try:
                if tipo == "mama_densidade":
                    ok, motivo = N.disponivel()
                    feita = R.guardada(self.repo, study_uid) is not None
                elif tipo == "mama_calc":
                    ok, motivo = C.disponivel()
                    feita = C.guardada(self.repo, study_uid) is not None
                else:
                    ok = True
                    feita = bool(IMP.ja_salvas(self.repo, study_uid))
            except Exception as e:  # noqa: BLE001
                ok, motivo = False, str(e)
            out.append({"tipo": tipo, "titulo": titulo, "serie": serie if ok else None,
                        "motivo": "" if ok and serie else (motivo or "o exame não tem imagem de mamografia"),
                        "ja_feita": feita,
                        "andando": (TITULO_IMPLANTE if tipo == "mama_implante" else titulo) in ativas})
        return out

    def _ferramenta_dce(self, study_uid: str, ativas: set) -> list[dict]:
        """0.100.119: "Dinâmica da mama: alinhar as fases" na lista de IAs dos exames de RM."""
        from ipe.ai import dce_alinhar as DCE
        serie, motivo = DCE.escolher_serie(self.repo, study_uid, self.settings)
        return [{"tipo": "mama_dce", "titulo": DCE.TITULO, "serie": serie, "motivo": "" if serie else motivo,
                 "ja_feita": bool(serie) and DCE.ja_feita(self.repo, study_uid), "andando": DCE.TITULO in ativas}]

    def _pedir_mama(self, study_uid: str, tipo: str, quem: str) -> int:
        from ipe.ai import tarefas as TA
        titulo = MAMA_TIPOS[tipo]
        if titulo in {t.ferramenta for t in TA.REGISTRO.ativas(study_uid)}:
            raise ValueError(f"{titulo} já está na fila ou rodando neste exame")
        if tipo == "mama_dce":
            tid = self.alinhar_dinamica(study_uid, forcar=True, quem=quem)
            if not tid:
                raise ValueError("o exame não tem uma dinâmica de RM ou o alinhamento já está rodando")
            return tid
        if tipo == "mama_implante":
            tid = self.corrigir_implantes(study_uid, forcar=True, quem=quem)
            if not tid:
                raise ValueError("o exame não tem mamografia ou o silicone já está sendo tirado")
            return tid
        from ipe.automation import mama_auto as MA
        info = self.repo.study_info(study_uid) or {}
        tid = TA.REGISTRO.nova(titulo, study_uid, f"{info.get('patient_name', '')} {info.get('description', '')}"
                               .strip(), f"manual · {quem}" if quem else "manual", TA.RODANDO).id
        o_que = ["densidade" if tipo == "mama_densidade" else "calc_vascular"]

        def trabalho():
            with _MAMA_MANUAL:                          # uma de cada vez (as redes usam a CPU inteira)
                return MA.medir(self.repo, study_uid, None, o_que=o_que)

        def pronto(out, err) -> None:
            if err is not None:
                TA.REGISTRO.mudar(tid, TA.ERRO, mensagem=str(err))
            else:
                TA.REGISTRO.mudar(tid, TA.ERRO if out.get("erros") else TA.PRONTO,
                                  mensagem="; ".join(out.get("erros") or []) or MA.resumo(out))
                if out.get("densidade") or out.get("calc_vascular"):
                    self._mama_medida_na_linha(study_uid, out, False)
            self.changed.emit()

        self.net.run_async(trabalho, pronto)
        return tid

    # ------------------------------------------------------------ 0.100.119: dinâmica da mama alinhada
    def alinhar_dinamica(self, study_uid: str, info: dict | None = None, forcar: bool = False,
                         quem: str = "") -> int:
        """RM de mama dinâmica: alinha as fases (elastix, em 3D) e grava as fases alinhadas e as subtrações no exame.

        Na chegada só roda com a opção ligada (Configurações ▸ CAD/IA), o ambiente instalado e movimento que valha
        corrigir; `forcar` (pedida à mão) roda sempre e refaz. Uma por vez. Devolve o número da tarefa (0 = não)."""
        from ipe.ai import dce_alinhar as DCE
        from ipe.ai import tarefas as TA
        if (not forcar and not DCE.ligado(self.settings)) or study_uid in self._dce_rodando:
            return 0
        info = info if info is not None else self.repo.study_info(study_uid)
        if info is None or not DCE.exame_serve(info, self.settings):
            return 0
        ok, motivo = DCE.disponivel(self.settings)
        if not ok:
            if forcar:
                raise ValueError(motivo)
            return 0
        if not forcar and DCE.ja_feita(self.repo, study_uid):
            return 0
        if not forcar and len(DCE.fases_do_exame(self.repo, study_uid)) < DCE.MIN_FASES:
            return 0
        self._dce_rodando.add(study_uid)
        inicio = datetime.now()
        nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip()
        origem = (f"manual · {quem}" if quem else "manual") if forcar else "automática"
        parar = threading.Event()
        tid = TA.REGISTRO.nova(DCE.TITULO, study_uid, nome, origem, TA.FILA, cancelar=parar.set).id
        repo, db, storage, settings = self.repo, self.db, self.storage, self.settings

        def trabalho():
            with DCE.TRAVA:                       # uma de cada vez: o registro usa a CPU e vários GB de memória
                if parar.is_set():
                    raise DCE.Cancelado()
                TA.REGISTRO.mudar(tid, TA.RODANDO, etapa="começando")
                return DCE.processar(repo, db, storage, study_uid, settings, forcar=forcar, cancelar=parar,
                                     progresso=lambda e: TA.REGISTRO.mudar(tid, etapa=e), travar=False)

        def pronto(out, err) -> None:
            self._dce_rodando.discard(study_uid)
            if isinstance(err, DCE.Cancelado):
                TA.REGISTRO.mudar(tid, TA.CANCELADO, mensagem="cancelada")
            elif err is not None:
                TA.REGISTRO.mudar(tid, TA.ERRO, mensagem=str(err))
                self.repo.add_job_run("dce_alinhar", "Dinâmica alinhada na chegada", "error", 0, f"{nome}: {err}",
                                      None, inicio)
            else:
                TA.REGISTRO.mudar(tid, TA.PRONTO if out.get("geradas") else TA.VAZIO, mensagem=DCE.resumo(out))
                if out.get("geradas") or out.get("sem_movimento"):
                    self.repo.add_job_run("dce_alinhar", "Dinâmica alinhada na chegada",
                                          "ok" if out.get("geradas") else "vazio", out.get("geradas", 0),
                                          f"{nome}: {DCE.resumo(out)}", None, inicio)
                if out.get("geradas"):
                    from ipe.automation import destinos as DEST
                    DEST.enviar(self.net, self.repo, study_uid, out.get("series"),
                                DCE.config(settings, DCE.CHAVE_DESTINOS), f"Dinâmica alinhada: {nome}", "dce",
                                ao_enfileirar=self.vigiar_rota(study_uid))
            self.changed.emit()

        self.net.run_async(trabalho, pronto)
        return tid

    # ------------------------------------------------------------ dinâmica pronta na chegada
    def precalcular_dinamica(self, study_uid: str, info: dict | None = None) -> bool:
        """Deixa a dinâmica do exame pronta para abrir: detecta as fases e decodifica os quadros.

        Nada é gravado como série e nada é enviado — a escolha do usuário foi essa. O trabalho
        roda em segundo plano; se não houver cache de quadros (modo cliente, teste), não faz nada.
        """
        from ipe.automation import dinamica as D
        if self.cache is None:
            return False
        info = info if info is not None else self.repo.study_info(study_uid)
        if info is None:
            return False
        regra = next((r for r in self.repo.rules("dinamica")
                      if r["active"] and D.regra_serve(r["config"], info)), None)
        if regra is None:
            return False
        inicio = datetime.now()
        repo, cache = self.repo, self.cache

        def trabalho():
            return D.aquecer(repo, cache, study_uid)

        def pronto(out, err) -> None:
            if err is not None:
                self.repo.add_job_run("dinamica", regra["name"], "error", 0, str(err), regra["id"], inicio)
            else:
                nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip()
                self.repo.add_job_run("dinamica", regra["name"],
                                      "ok" if out["fases"] else "vazio", out["quadros"],
                                      f"{nome}: {D.resumo(out)}", regra["id"], inicio)
            self.changed.emit()

        self.net.run_async(trabalho, pronto)
        return True

    # ------------------------------------------------------------ TotalSegmentator na chegada (0.99, 0.99.2)
    def segmentar_orgaos(self, study_uid: str, info: dict | None = None) -> bool:
        """Preferências ▸ CAD/IA ▸ Segmentação abdominal ▸ automático."""
        return self._enfileirar(study_uid, "abdome", info)

    def segmentar_coluna(self, study_uid: str, info: dict | None = None) -> bool:
        """Preferências ▸ CAD/IA ▸ Níveis da coluna ▸ automático (0.99.2)."""
        return self._enfileirar(study_uid, "coluna", info)

    def cefalometria(self, study_uid: str, info: dict | None = None) -> bool:
        """Preferências ▸ CAD/IA ▸ Cefalometria do cavum ▸ automático (0.99.16)."""
        return self._enfileirar(study_uid, "cefalometria", info)

    def indices_cranio(self, study_uid: str, info: dict | None = None) -> bool:
        """Preferências ▸ CAD/IA ▸ Índices do crânio (SynthSeg) ▸ automático (0.99.17)."""
        return self._enfileirar(study_uid, "neuro", info)

    def niveis_linfonodais(self, study_uid: str, info: dict | None = None) -> bool:
        """Preferências ▸ CAD/IA ▸ Níveis linfonodais ▸ automático (0.99.20)."""
        return self._enfileirar(study_uid, "linfonodos", info)

    def ias_genericas(self, study_uid: str, info: dict | None = None) -> list[str]:
        """As IAs do contrato comum (0.99.46: nódulos pulmonares…), cada uma com o seu automático."""
        from ipe.ai import ferramentas as FE
        return [t for t in FE.tipos() if self._enfileirar(study_uid, t, info)]

    def _enfileirar(self, study_uid: str, tipo: str, info: dict | None) -> bool:
        """Escolhe a série pela lista de prioridade e roda em segundo plano. **Um exame por vez** — os
        outros esperam na fila. Exame que já tem o resultado daquela ferramenta não é refeito."""
        from ipe.ai import cefalometria as CF
        from ipe.ai import coluna as COL
        from ipe.ai import totalseg as TS
        from ipe.ai import linfonodos as LN
        from ipe.ai import neuro as NE
        from ipe.ai import ferramentas as FE
        mod = FE.modulo(tipo) or {"coluna": COL, "cefalometria": CF, "neuro": NE, "linfonodos": LN}.get(tipo, TS)
        if not mod.config(self.settings, mod.CHAVE_AUTO):
            return False
        if not self._seg_simular and not TS.instalado(self.settings):
            return False
        info = info if info is not None else self.repo.study_info(study_uid)
        if info is None or not mod.exame_serve(info, self.settings):
            return False
        ja = (mod.ja_feita if FE.modulo(tipo) is not None else
              {"coluna": COL.ja_identificado, "cefalometria": CF.ja_feita,
               "neuro": NE.ja_feita, "linfonodos": LN.ja_feita}.get(tipo, TS.ja_segmentado))(self.repo, study_uid)
        if ja:
            return False
        if (study_uid, tipo) not in self._seg_fila:
            self._seg_fila.append((study_uid, tipo))
            # 0.99.32: aparece na janela "Tarefas de IA" desde a fila, e dá para cancelar dali
            from ipe.ai import tarefas as TA
            titulo = mod.TITULO if FE.modulo(tipo) is not None else {
                "coluna": "Níveis da coluna", "cefalometria": "Cefalometria do cavum",
                "neuro": "Índices do crânio", "linfonodos": "Níveis linfonodais"}.get(tipo, "Órgãos abdominais")
            nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip()
            chave = (study_uid, tipo)
            tarefa = TA.REGISTRO.nova(titulo, study_uid, nome, "automática",
                                      cancelar=lambda k=chave: self._tirar_da_fila(k))
            self._seg_tarefas[chave] = tarefa.id
        self._seg_proximo()
        return True

    # ------------------------------------------------------------ pedida à mão (0.100.10: pelo navegador)
    _TITULOS = {"abdome": "Órgãos abdominais", "coluna": "Níveis da coluna", "cefalometria": "Cefalometria do cavum",
                "neuro": "Índices do crânio", "linfonodos": "Níveis linfonodais"}

    def _ferramenta(self, tipo: str):
        """(título, escolher_serie, ja_feita) da ferramenta, ou None."""
        from ipe.ai import cefalometria as CF
        from ipe.ai import coluna as COL
        from ipe.ai import ferramentas as FE
        from ipe.ai import linfonodos as LN
        from ipe.ai import neuro as NE
        from ipe.ai import totalseg as TS
        gen = FE.modulo(tipo)
        if gen is not None:
            return gen.TITULO, gen.escolher_serie, gen.ja_feita
        from ipe.ai import externos as X
        m = X.do_tipo(self.settings, tipo)        # 0.100.192: modelos externos (IAs importadas)
        if m is not None:
            filtro = X.auto_config(self.settings, m.id)["serie"]
            return (m.nome, lambda repo, uid, _s, mm=m, f=filtro: X.escolher_serie(repo, uid, mm, f),
                    lambda repo, uid, mm=m: X.ja_feita(repo, uid, mm))
        mapa = {"abdome": (TS.escolher_serie, TS.ja_segmentado), "coluna": (COL.escolher_serie, COL.ja_identificado),
                "cefalometria": (CF.escolher_serie, CF.ja_feita), "neuro": (NE.escolher_serie, NE.ja_feita),
                "linfonodos": (LN.escolher_serie, LN.ja_feita)}
        if tipo not in mapa:
            return None
        return (self._TITULOS[tipo], *mapa[tipo])

    def tipos_manuais(self) -> list[str]:
        from ipe.ai import ferramentas as FE
        return list(self._TITULOS) + FE.tipos() + self.tipos_externos()

    def tipos_externos(self) -> list[str]:
        """0.100.192: os modelos externos ligados e aceitos, como tipos da fila de IA ("ext:<id>")."""
        from ipe.ai import externos as X
        try:
            return [X.tipo_da_fila(m) for m in X.na_fila(self.settings)]
        except Exception:  # noqa: BLE001
            log.exception("modelos externos na fila de IA")
            return []

    def ferramentas_do_exame(self, study_uid: str) -> list[dict]:
        """As ferramentas de IA para este exame: a série que cada uma usaria (ou por que não serve), se o exame já
        tem o resultado e se ela está na fila ou rodando."""
        from ipe.ai import tarefas as TA
        ativas = {t.ferramenta for t in TA.REGISTRO.ativas(study_uid)}
        out = []
        try:                                              # 0.100.106: as de mamografia também
            out.extend(self._ferramentas_mama(study_uid, ativas))
        except Exception:  # noqa: BLE001
            log.exception("ferramentas de mamografia")
        for tipo in self.tipos_manuais():
            try:
                f = self._ferramenta(tipo)
            except Exception:  # noqa: BLE001 - uma ferramenta quebrada não derruba a lista inteira
                log.exception("ferramenta de IA %s", tipo)
                f = None
            if f is None:
                continue
            titulo, escolher, ja = f
            try:
                serie, motivo = escolher(self.repo, study_uid, self.settings)
            except Exception as e:  # noqa: BLE001
                serie, motivo = None, str(e)
            try:
                feita = bool(ja(self.repo, study_uid))
            except Exception:  # noqa: BLE001
                feita = False
            out.append({"tipo": tipo, "titulo": titulo, "serie": serie, "motivo": "" if serie else str(motivo or ""),
                        "ja_feita": feita, "andando": titulo in ativas})
        return out

    def pedir(self, study_uid: str, tipo: str, serie: str | None = None, quem: str = "") -> int:
        """Põe a ferramenta na fila para este exame, pedida à mão (sem olhar o automático nem se já foi feita). Devolve
        o número da tarefa no registro de tarefas de IA."""
        from ipe.ai import tarefas as TA
        from ipe.ai import totalseg as TS
        if tipo in MAMA_TIPOS:                            # 0.100.106: densidade, calcificações, tirar o silicone
            return self._pedir_mama(study_uid, tipo, quem)
        from ipe.ai import externos as X
        if str(tipo).startswith(X.PREFIXO_TIPO):          # 0.100.192: modelo externo (não precisa do TotalSegmentator)
            return self._pedir_externo(study_uid, tipo, serie, f"manual · {quem}" if quem else "manual")
        f = self._ferramenta(tipo)
        if f is None:
            raise KeyError(f"ferramenta desconhecida: {tipo}")
        if not self._seg_simular and not TS.instalado(self.settings):
            raise RuntimeError("o pacote de segmentação (IA) não está instalado neste servidor")
        titulo = f[0]
        chave = (study_uid, tipo)
        if chave in self._seg_fila or titulo in {t.ferramenta for t in TA.REGISTRO.ativas(study_uid)}:
            raise ValueError(f"{titulo} já está na fila ou rodando neste exame")
        info = self.repo.study_info(study_uid) or {}
        nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip()
        if serie:
            self._seg_escolhida[chave] = serie
        self._seg_fila.append(chave)
        tarefa = TA.REGISTRO.nova(titulo, study_uid, nome, f"manual · {quem}" if quem else "manual",
                                  cancelar=lambda k=chave: self._tirar_da_fila(k))
        self._seg_tarefas[chave] = tarefa.id
        self._seg_proximo()
        return tarefa.id

    # ------------------------------------------------------------ 0.100.192: modelos externos (IAs importadas)
    def modelos_externos(self, study_uid: str, info: dict | None = None) -> list[str]:
        """Na chegada: cada modelo externo marcado como automático roda na série que serve (uma vez por exame)."""
        from ipe.ai import externos as X
        feitos = []
        try:
            modelos = X.automaticos(self.settings)
        except Exception:  # noqa: BLE001
            log.exception("modelos externos automáticos")
            return []
        for m in modelos:
            tipo = X.tipo_da_fila(m)
            try:
                if X.ja_feita(self.repo, study_uid, m) or any(c[0] == study_uid and c[1] == tipo
                                                               for c in self._ext_fila):
                    continue
                serie, _motivo = X.escolher_serie(self.repo, study_uid, m, X.auto_config(self.settings, m.id)["serie"])
                if serie is None:
                    continue
                self._pedir_externo(study_uid, tipo, serie, "automática")
                feitos.append(tipo)
            except Exception:  # noqa: BLE001
                log.exception("modelo externo automático %s em %s", m.id, study_uid)
        return feitos

    def _pedir_externo(self, study_uid: str, tipo: str, serie: str | None, origem: str) -> int:
        from ipe.ai import externos as X
        from ipe.ai import tarefas as TA
        m = X.do_tipo(self.settings, tipo)
        if m is None:
            raise KeyError(f"modelo externo desconhecido: {tipo}")
        ok, motivo = X.pode_rodar(self.settings, m)
        if not ok:
            raise RuntimeError(motivo)
        if any(c[0] == study_uid and c[1] == tipo for c in self._ext_fila) or \
                m.nome in {t.ferramenta for t in TA.REGISTRO.ativas(study_uid)}:
            raise ValueError(f"{m.nome} já está na fila ou rodando neste exame")
        info = self.repo.study_info(study_uid) or {}
        nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip()
        item = [study_uid, tipo, serie, None]
        tarefa = TA.REGISTRO.nova(m.nome, study_uid, nome, origem,
                                  cancelar=lambda it=item: self._ext_tirar(it))
        item[3] = tarefa.id
        self._ext_fila.append(item)
        self.changed.emit()
        self._ext_proximo()
        return tarefa.id

    def _ext_tirar(self, item) -> None:
        if item in self._ext_fila:
            self._ext_fila.remove(item)
            from ipe.ai import tarefas as TA
            TA.REGISTRO.mudar(item[3], TA.CANCELADO, etapa="", mensagem="cancelada")
        self.changed.emit()

    def _ext_proximo(self) -> None:
        """Um modelo externo por vez, na fila do CAD/IA pesado (atrás do TotalSegmentator, se houver)."""
        if self._ext_rodando or not self._ext_fila:
            return
        from ipe.ai import externos as X
        from ipe.ai import tarefas as TA
        study_uid, tipo, serie, tid = self._ext_fila.pop(0)
        m = X.do_tipo(self.settings, tipo)
        info = self.repo.study_info(study_uid) or {}
        nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip()
        titulo = m.nome if m is not None else tipo
        if m is None:
            TA.REGISTRO.mudar(tid, TA.ERRO, etapa="", mensagem="o modelo não está mais cadastrado")
            QTimer.singleShot(0, self._ext_proximo)
            return
        if not serie:
            serie, motivo = X.escolher_serie(self.repo, study_uid, m, X.auto_config(self.settings, m.id)["serie"])
            if serie is None:
                TA.REGISTRO.mudar(tid, TA.VAZIO, etapa="", mensagem=str(motivo))
                self.repo.add_job_run("segmentacao", titulo, "vazio", 0, f"{nome}: {motivo}")
                self.changed.emit()
                QTimer.singleShot(0, self._ext_proximo)
                return
        self._ext_rodando = True
        cancelado = {"sim": False}
        TA.REGISTRO.mudar(tid, TA.PREPARANDO, etapa=f"série {serie[-8:]}")
        TA.REGISTRO.ao_cancelar(tid, lambda: cancelado.__setitem__("sim", True))
        inicio = datetime.now()

        def andou(f, t, txt=""):
            if txt:
                TA.REGISTRO.mudar(tid, TA.RODANDO, etapa=str(txt))

        def trabalho():
            return X.rodar(self.repo, self.db, self.storage, self.settings, study_uid, serie, m, andou,
                           lambda: cancelado["sim"], "Ipê (fila de IA)")

        def pronto(out, err) -> None:
            try:
                if err is not None:
                    raise err
                resumo = X.texto_do_resultado(out).splitlines()[0]
                n = int(out.get("rotulos") or 0) + int(out.get("achados") or 0)
                self.repo.add_job_run("segmentacao", titulo, "ok", n, f"{nome}: {resumo}", None, inicio)
                TA.REGISTRO.mudar(tid, TA.PRONTO, etapa="", mensagem=resumo)
                self.segmentacao_pronta.emit(study_uid, {"series": out.get("series") or [], "externo": m.id})
            except Exception as e:  # noqa: BLE001
                if cancelado["sim"] or isinstance(e, X.Cancelado):
                    TA.REGISTRO.mudar(tid, TA.CANCELADO, etapa="", mensagem="cancelado; nada gravado")
                    self.repo.add_job_run("segmentacao", titulo, "vazio", 0, f"{nome}: cancelada", None, inicio)
                else:
                    log.warning("%s em %s: %s", titulo, study_uid, e)
                    TA.REGISTRO.mudar(tid, TA.ERRO, etapa="", mensagem=str(e).splitlines()[0][:200] if str(e) else
                                      type(e).__name__)
                    self.repo.add_job_run("segmentacao", titulo, "error", 0, f"{nome}: {e}", None, inicio)
            finally:
                self._ext_rodando = False
                self.changed.emit()
                QTimer.singleShot(0, self._ext_proximo)

        self.net.run_async(trabalho, pronto, self._pool_ia())

    def _tirar_da_fila(self, chave) -> None:
        self._seg_escolhida.pop(chave, None)
        if chave in self._seg_fila:
            self._seg_fila.remove(chave)
        self._seg_tarefas.pop(chave, None)
        self.changed.emit()

    def _seg_proximo(self) -> None:
        from ipe.ai import coluna as COL
        from ipe.ai import totalseg as TS
        if not self._seg_fila or TS.EM_CURSO:
            if self._seg_fila and TS.EM_CURSO and not getattr(self, "_seg_esperando", False):
                self._seg_esperando = True                         # há uma rodando (talvez à mão)

                def de_novo():
                    self._seg_esperando = False
                    self._seg_proximo()
                QTimer.singleShot(30_000, de_novo)
            return
        study_uid, tipo = self._seg_fila.pop(0)
        from ipe.ai import tarefas as TA
        tid = self._seg_tarefas.pop((study_uid, tipo), None)
        coluna = tipo == "coluna"
        cefalo = tipo == "cefalometria"
        neuro = tipo == "neuro"
        linfo = tipo == "linfonodos"
        from ipe.ai import cefalometria as CF
        from ipe.ai import linfonodos as LN
        from ipe.ai import neuro as NE
        from ipe.ai import ferramentas as FE
        gen = FE.modulo(tipo)                       # 0.99.46: IAs do contrato comum
        titulo = gen.TITULO if gen is not None else {
            "coluna": "Níveis da coluna", "cefalometria": "Cefalometria do cavum",
            "neuro": "Índices do crânio", "linfonodos": "Níveis linfonodais"}.get(tipo, "Órgãos abdominais")
        info = self.repo.study_info(study_uid) or {}
        nome = f"{info.get('patient_name', '')} {info.get('description', '')}".strip()
        escolher = gen.escolher_serie if gen is not None else {
            "coluna": COL.escolher_serie, "cefalometria": CF.escolher_serie,
            "neuro": NE.escolher_serie, "linfonodos": LN.escolher_serie}.get(tipo, TS.escolher_serie)
        serie, motivo = escolher(self.repo, study_uid, self.settings)
        recomendada = ""
        if (study_uid, tipo) in self._seg_escolhida:          # 0.100.10: a série pedida à mão
            pedida = self._seg_escolhida.pop((study_uid, tipo))
            if serie and serie != pedida:                     # 0.100.85: para dizer qual seria, se der erro
                m = self.repo.series_meta(serie) or {}
                recomendada = f"Se {m.get('series_number') or ''} {m.get('description') or ''}".strip()
            serie, motivo = pedida, ""
        if serie is None:
            TA.REGISTRO.mudar(tid, TA.VAZIO, mensagem=str(motivo or ""))
            self.repo.add_job_run("segmentacao", titulo, "vazio", 0, f"{nome}: {motivo}")
            self.changed.emit()
            QTimer.singleShot(0, self._seg_proximo)
            return
        from ipe.imaging.series import FrameCache
        t = TS.Trabalho(self.repo, FrameCache(256), self.settings, study_uid, serie, simular=self._seg_simular)
        if coluna:
            t.tarefas_proprias, t.min_cortes = COL.tarefas, COL.MIN_CORTES
        if cefalo:
            t.tarefas_proprias, t.min_cortes, t.modalidades = CF.tarefas, CF.MIN_CORTES, ("CT",)
            t.motivo_modalidade = "A cefalometria automática é só para TC."
        if neuro:
            t.tarefas_proprias, t.min_cortes, t.modalidades = NE.tarefas, NE.MIN_CORTES, ("MR", "CT")
        if linfo:
            t.tarefas_proprias, t.min_cortes, t.modalidades = LN.tarefas, LN.MIN_CORTES, ("CT",)
        if gen is not None:
            FE.preparar_trabalho(t, gen)
        TS.EM_CURSO.add(study_uid)
        inicio = datetime.now()

        conf = {}
        rodando = [t]                  # o trabalho e os de apoio (âncora, conferência): cancelar mata todos

        def cancelar():
            for x in list(rodando):
                x.cancelar()
        TA.REGISTRO.mudar(tid, TA.PREPARANDO, etapa=f"série {serie[-8:]}")
        TA.REGISTRO.ao_cancelar(tid, cancelar)

        def liberar():                 # 0.99.34: não parou em 15 s depois do Cancelar
            cancelar()
            TS.EM_CURSO.discard(study_uid)
            QTimer.singleShot(0, self._seg_proximo)
        TA.REGISTRO.ao_liberar(tid, liberar)

        def etapa(linha: str) -> None:
            if linha.startswith("ETAPA "):
                TA.REGISTRO.mudar(tid, etapa=linha[6:])

        def trabalho():
            t.preparar()                # volume montado aqui, fora da tela (cache próprio)
            TA.REGISTRO.mudar(tid, TA.RODANDO, etapa="iniciando o TotalSegmentator")
            t.rodar_aqui(etapa)
            if gen is not None:
                return FE.rodar_conta(t, gen, self.settings)
            if cefalo:
                rotulos, versao, _s = t.ler_rotulos()
                return CF.calcular(t.vol, rotulos, self.settings), versao
            if linfo:
                rotulos, versao, _s = t.ler_rotulos()
                mk = LN.marcos(t.vol, rotulos)
                return (mk, LN.mapa(mk, t.vol), rotulos), versao
            if neuro:
                _r, versao, _s = t.ler_rotulos()
                return NE.calcular_do_trabalho(t, self.settings), versao
            if coluna:
                rotulos, versao, _s = t.ler_rotulos()
                niveis = COL.nomear(t.vol, rotulos)
                if niveis.itens and niveis.numeracao.ancora == "modelo":
                    # 0.99.23: contar pela C2 noutra série do exame que pegue da C2 até aqui
                    outra = COL.serie_ancora(self.repo, study_uid, serie, self.settings)
                    if outra and not t.cancelado:
                        ta = TS.Trabalho(self.repo, FrameCache(256), self.settings, study_uid, outra,
                                         simular=self._seg_simular)
                        ta.tarefas_proprias, ta.min_cortes = COL.tarefas_ancora, COL.MIN_CORTES
                        rodando.append(ta)
                        TA.REGISTRO.mudar(tid, etapa="contando a partir de C2 na outra série")
                        try:
                            ta.preparar()
                            ta.rodar_aqui(etapa)
                            ra, _va, _sa = ta.ler_rotulos()
                            desc = (self.repo.series_meta(outra) or {}).get("description", "")
                            niveis = COL.com_ancora(t.vol, rotulos, niveis, COL.nomear(ta.vol, ra), desc)
                        except Exception as e:  # noqa: BLE001
                            log.warning("coluna: contagem pela C2 em %s: %s", outra, e)
                            niveis.numeracao.evidencias.append(f"não contei pela C2: {e}")
                        finally:
                            ta.limpar()
                # 0.99.5: na RM, a mesma conta na outra sagital, para conferir as medidas
                if niveis.itens and COL.quer_conferencia(self.settings, t.modalidade):
                    outra = COL.segunda_serie(self.repo, study_uid, serie, self.settings)
                    if outra and not t.cancelado:
                        t2 = TS.Trabalho(self.repo, FrameCache(256), self.settings, study_uid, outra,
                                         simular=self._seg_simular)
                        t2.tarefas_proprias, t2.min_cortes = COL.tarefas, COL.MIN_CORTES
                        conf["t"] = t2
                        rodando.append(t2)
                        TA.REGISTRO.mudar(tid, etapa="conferindo na segunda sagital")
                        try:
                            t2.preparar()
                            t2.rodar_aqui(etapa)
                            r2, v2, _s2 = t2.ler_rotulos()
                            conf["niveis"], conf["versao"] = COL.nomear(t2.vol, r2), v2
                        except Exception as e:  # noqa: BLE001
                            log.warning("conferência da coluna em %s: %s", study_uid, e)
                return niveis, versao
            return t.ler()

        def pronto(res, err) -> None:
            try:
                if err is not None:
                    raise err
                if t.cancelado:
                    raise TS.Falhou("Cancelada.")
                TA.REGISTRO.mudar(tid, TA.GRAVANDO, etapa="gravando as séries no exame")
                if gen is not None:
                    gres, versao = res
                    saida = FE.gravar(t, gen, gres, versao, self.db, self.storage, self.repo, self.settings)
                    resumo, n_itens = gen.resumo(gres), gen.n_itens(gres)
                    destinos = gen.config(self.settings, gen.CHAVE_DESTINOS)
                elif linfo:
                    (mk, vols, rotulos), versao = res
                    saida = LN.gravar(t, mk, rotulos, versao, self.db, self.storage, repo=self.repo,
                                      volumes=vols)
                    saida["linfonodos"] = mk
                    saida["mapa"] = LN.objeto(mk, study_uid, volumes=vols)
                    resumo = LN.resumo(mk)
                    n_itens = len(vols)
                    destinos = LN.config(self.settings, LN.CHAVE_DESTINOS)
                elif neuro:
                    from ipe.ai import neuro_saida as NS
                    nres, versao = res
                    saida = NS.gravar(t, nres, versao, self.db, self.storage, repo=self.repo,
                                      settings=self.settings)
                    saida["neuro"] = nres
                    resumo = NE.resumo(nres)
                    n_itens = sum(1 for m in nres.medidas.values() if m.valor is not None)
                    destinos = NE.config(self.settings, NE.CHAVE_DESTINOS)
                elif cefalo:
                    from ipe.ai import cefalometria_saida as CS
                    cef, versao = res
                    saida = CS.gravar(t, cef, versao, self.db, self.storage, repo=self.repo,
                                      settings=self.settings)
                    saida["cefalometria"] = cef
                    resumo = CF.resumo(cef)
                    n_itens = sum(1 for m in cef.medidas.values() if m.valor is not None or (m.texto and not m.motivo))
                    destinos = CF.config(self.settings, CF.CHAVE_DESTINOS)
                elif coluna:
                    niveis, versao = res
                    if not niveis.itens:
                        raise TS.Falhou("o TotalSegmentator não achou vértebras nesta série")
                    COL.conferir_anteriores(self.repo, study_uid, niveis)
                    saida = COL.gravar(t, niveis, versao, self.db, self.storage, repo=self.repo)
                    saida["niveis"] = niveis
                    resumo = COL.resumo(niveis)
                    if conf.get("niveis") is not None and conf["niveis"].itens:
                        try:
                            c = COL.gravar(conf["t"], conf["niveis"], conf["versao"], self.db, self.storage,
                                           conferencia=True, repo=self.repo)
                            saida["series"] = list(saida.get("series") or []) + list(c.get("series") or [])
                        except Exception as e:  # noqa: BLE001
                            log.warning("gravar a conferência da coluna: %s", e)
                    if COL.config(self.settings, COL.CHAVE_MEDIR) and saida.get("seg_path"):
                        tab = COL.gravar_tabela(self.repo, self.db, self.storage, study_uid, saida["seg_path"])
                        saida["series"] = list(saida.get("series") or []) + tab["series"]
                        saida["medidas"] = tab["medidas"]
                        if COL.resumo_tabelas(tab):
                            resumo += "; " + COL.resumo_tabelas(tab)
                    n_itens, destinos = len(niveis.itens), COL.config(self.settings, COL.CHAVE_DESTINOS)
                else:
                    from ipe.ai import totalseg_saida as SAIDA
                    saida = SAIDA.gravar(t, res, self.db, self.storage)     # tabela: desenho na tela principal
                    saida["resultado"] = res
                    resumo, n_itens = SAIDA.resumo(res), len(res.estruturas)
                    destinos = TS.config(self.settings, TS.CHAVE_DESTINOS)
                self.repo.add_job_run("segmentacao", titulo, "ok", n_itens, f"{nome}: {resumo}", None, inicio)
                TA.REGISTRO.mudar(tid, TA.PRONTO, etapa="", mensagem=resumo)
                from ipe.automation import destinos as DEST
                DEST.enviar(self.net, self.repo, study_uid, saida.get("series"), destinos, f"{titulo}: {nome}", tipo,
                            ao_enfileirar=self.vigiar_rota(study_uid))
                self.segmentacao_pronta.emit(study_uid, saida)
            except Exception as e:  # noqa: BLE001
                if t.cancelado:
                    TA.REGISTRO.mudar(tid, TA.CANCELADO, etapa="", mensagem="cancelada")
                    self.repo.add_job_run("segmentacao", titulo, "vazio", 0, f"{nome}: cancelada", None, inicio)
                else:
                    log.warning("%s automática de %s: %s", titulo, study_uid, e)
                    TA.REGISTRO.mudar(tid, TA.ERRO, etapa="", mensagem=str(e) + (
                        f" — a série recomendada para esta IA é “{recomendada}”." if recomendada else ""))
                    self.repo.add_job_run("segmentacao", titulo, "error", 0, f"{nome}: {e}", None, inicio)
            finally:
                t.limpar()
                if conf.get("t") is not None:
                    conf["t"].limpar()
                TS.EM_CURSO.discard(study_uid)
                self.changed.emit()
                QTimer.singleShot(0, self._seg_proximo)

        self.net.run_async(trabalho, pronto, self._pool_ia())

    # ------------------------------------------------------------ gestão automática (0.99.6)
    def rodar_gestao(self, regra: dict, now: datetime | None = None, manual: bool = False,
                     espera: float = 2.0) -> bool:
        """Roda uma regra da gestão em segundo plano: confere, manda, confere de novo, grava o relatório
        na regra e no histórico; com erro ou nó fora do ar, marca a repetição para daqui a X minutos."""
        from ipe.network import gestao_auto as GA
        rid = regra["id"]
        if rid in self._gestao_rodando:
            return False
        now = now or datetime.now()
        cfg = regra["config"]
        normal = next_run(cfg.get("schedule", {}), now)
        if not manual:
            self.repo.save_rule({"id": rid, "last_run": now, "next_run": normal})
        else:
            self.repo.save_rule({"id": rid, "last_run": now})
        self._gestao_rodando.add(rid)
        self.gestao_mudou.emit()
        inicio = datetime.now()

        def trabalho():
            return GA.executar(regra, self.repo, self.net.client, self.net.target, sink=self.net.sink,
                               espera=espera)

        def pronto(rel, err) -> None:
            self._gestao_rodando.discard(rid)
            if err is not None:
                rel = GA.Relatorio(regra=regra.get("name", ""), erro=str(err))
            atual = self.repo.rule(rid) or regra
            nova = dict(atual.get("config") or {})
            d = rel.para_dict()
            tent = self._gestao_tentativas.get(rid, 0)
            prox = None
            if rel.precisa_repetir():
                prox = GA.proxima_tentativa(atual, datetime.now(), tent)
                if prox is not None:
                    self._gestao_tentativas[rid] = tent + 1
                    d["repeticao"] = f"tentativa {tent + 1} de {GA.config(atual)['repetir'].get('vezes')}"
            else:
                self._gestao_tentativas.pop(rid, None)
            nova["_ultimo"] = d
            dados = {"id": rid, "config": nova}
            proximo_normal = atual.get("next_run")
            if prox is not None and (proximo_normal is None or prox < proximo_normal):
                dados["next_run"] = prox
                d["proxima_por_erro"] = prox.isoformat(timespec="minutes")
            self.repo.save_rule(dados)
            status = {"ok": "ok", "erro": "error", "offline": "offline"}[rel.situacao]
            self.repo.add_job_run("gestao", regra.get("name", ""), status, len(rel.enviados),
                                  rel.resumo(), rid, inicio)
            if rel.situacao != "ok":
                self.notify.emit("Gestão DICOM", f"{regra.get('name', '')}: {rel.resumo()}")
            self.gestao_mudou.emit()
            self.changed.emit()

        self.net.run_async(trabalho, pronto, self.net.transfer_pool)
        return True

    def gestao_em_curso(self, rule_id: int) -> bool:
        return rule_id in self._gestao_rodando

    def _pool_ia(self):
        """Fila própria para o CAD/IA pesado: não ocupa as linhas das buscas e downloads."""
        if getattr(self, "_pool", None) is None:
            from PySide6.QtCore import QThreadPool
            self._pool = QThreadPool(self)
            self._pool.setMaxThreadCount(1)
        return self._pool

    # ------------------------------------------------------------ anteriores
    def on_study_opened(self, study_uid: str) -> None:
        self.prefetch(study_uid, "open")

    def _prior_nodes(self) -> list[dict]:
        from ipe.network.nodes import prior_nodes
        return prior_nodes(self.repo, self.settings)

    def prefetch(self, study_uid: str, trigger: str) -> bool:
        info = self.repo.study_info(study_uid)
        if info is None or not info.get("patient_id"):
            return False
        rule = prior_rule_for(self.repo.rules("prior"), info.get("modalities", ""), info.get("description", ""))
        if rule is None or not rule["config"].get("on_open" if trigger == "open" else "on_receive", True):
            return False
        if time.time() - self._recent_prefetch.get(study_uid, 0) < 600:
            return False
        nodes = self._prior_nodes()
        if not nodes:
            return False
        self._recent_prefetch[study_uid] = time.time()
        started = datetime.now()
        current = {**info, "study_uid": study_uid}

        def done(res, err) -> None:
            if err is not None:
                self.repo.add_job_run("prior", rule["name"], "error", 0, str(err), rule["id"], started)
                self.changed.emit()
                return
            rows, _errors = res
            chosen = select_priors(rule["config"], current, rows, date.today())
            local = self.repo.instance_counts([r["study_uid"] for r in chosen])
            todo = [r for r in chosen if local.get(r["study_uid"], 0) < max(1, r["num_images"] or 1)]
            from ipe.db import banco as B
            herda = B.banco_de(info)              # 0.99.36: o anterior vai para o banco do exame atual
            for r in todo:
                job = self.net.retrieve(self.repo.node(r["node_id"]), None, r["study_uid"],
                                        f"Anterior (pré-busca): {r['study_date']} {r['modalities']} {r['description']}",
                                        banco=herda)
                self._job_tags[job.id] = {"prefetch": True, "was_new": r["study_uid"] not in local}
            self.repo.add_job_run("prior", rule["name"], "ok", len(todo),
                                  f"{info.get('patient_name', '')}: {len(chosen)} anterior(es), {len(todo)} a baixar",
                                  rule["id"], started)
            self.changed.emit()
        self.net.search(nodes, None, {"patient_id": info["patient_id"]}, done)
        return True

    # ------------------------------------------------------------ limpeza
    def preview_retention(self):
        return retention.plan(self.repo, self.storage, {**self.policy, "enabled": True}, self.open_uids())

    def run_retention(self, force: bool = False) -> int:
        self._last_retention = self._last_disk_check = time.time()
        pol = self.policy
        if not pol.get("enabled") and not force:
            return 0
        started = datetime.now()
        items = retention.plan(self.repo, self.storage, {**pol, "enabled": True}, self.open_uids())
        n = 0
        for stat, reason in items:
            try:
                retention.trash_study(self.repo, stat, self.storage, self.trash_root, reason)
                n += 1
            except Exception as e:  # noqa: BLE001
                log.warning("Limpeza: não apagou %s: %s", stat.study_uid, e)
        purged = retention.purge(self.repo, self.trash_root, int(pol.get("trash_days") or 7))
        self.repo.add_job_run("clean", "Limpeza", "ok", n,
                              f"{n} estudo(s) para a lixeira; {purged} apagado(s) de vez", None, started)
        if n:
            self.notify.emit("Limpeza", f"{n} estudo(s) movido(s) para a lixeira")
        self.changed.emit()
        return n
