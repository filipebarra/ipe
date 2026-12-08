"""Servidor central da intranet: login, RPC do banco (medidas, listas, filmes, usuários…) e
DICOMweb (QIDO-RS, WADO-RS e STOW-RS) sobre HTTP. Roda dentro do programa (Rede → Servidor
central) ou sem janela: `ipe server`.

Autenticação: POST /api/login devolve um token (Authorization: Bearer <token>). Os endpoints
DICOMweb também aceitam Basic (usuário e senha do programa), para outros visualizadores.
"""

from __future__ import annotations

import base64
import json
import os
import logging
import secrets
import shutil
import socket
import ssl
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from ipe import APP_ASCII, APP_NAME, __version__
from ipe.auth.backend import AuthError, LocalAuth
from ipe.auth.session import UserSession
from ipe.central import codec, dicomweb as DW
from ipe.central.rpc import POR_EXAME, POR_LISTA, RPC_METHODS, SERVER_STORAGE_ARG

log = logging.getLogger(__name__)
TOKEN_IDLE_S = 12 * 3600
#: 0.100.104: "Manter conectado neste computador" no Ipê Web — o login vale por 1 dia, mesmo parado
LEMBRAR_S = 24 * 3600


class Bloqueado(AuthError):
    """Endereço bloqueado por senhas erradas demais (0.99.24)."""


def log_abertura_web(d: dict, ip: str = "") -> str:
    """0.100.60: a linha "Abertura web (…)" no registro, igual à "Abertura (…)" do Ipê de mesa — para comparar versões.
    Sem dados do paciente: modalidade, contagens e tempos."""
    import re

    def num(v, casas=2) -> str:
        try:
            return f"{max(0.0, min(float(v), 99999.0)):.{casas}f}".replace(".", ",")
        except (TypeError, ValueError):
            return "?"

    def txt(v, n) -> str:
        return re.sub(r"[^A-Za-z0-9 ._\\/×x-]", "", str(v or ""))[:n]
    rot = f"{txt(d.get('modalidades'), 24) or '?'}, {int(d.get('series') or 0)} séries"
    fim = f" | {txt(d.get('navegador'), 24)} {txt(d.get('tela'), 12)} | {txt(d.get('versao'), 12)}"
    if d.get("tipo") == "tudo":
        linha = (f"Abertura web ({rot}): tudo disponível em {num(d.get('total'))} s — {int(d.get('imagens') or 0)} imagens · "
                 f"{num(d.get('mb'), 1)} MB a {num(d.get('mb_s'), 1)} MB/s · decodificação {num(d.get('decod_ms'), 1)} ms · "
                 f"do cache do navegador {int(d.get('do_cache') or 0)}{fim}")
    else:
        etapas = d.get("etapas") if isinstance(d.get("etapas"), dict) else {}
        partes = " · ".join(f"{txt(k, 12)} {num(v)}" for k, v in list(etapas.items())[:8])
        linha = f"Abertura web ({rot}): primeira imagem em {num(d.get('total'))} s — {partes}{fim}"
    logging.getLogger("ipe.abertura").info("%s", linha)
    return linha


def log_abertura_cliente(texto: str, usuario: str = "", host: str = "", versao: str = "") -> str:
    """0.100.61: a linha "Abertura (…)" de um Ipê de mesa em modo cliente, no registro do servidor como
    "Abertura cliente (…) | usuário@computador | versão"."""
    import re
    limpo = re.sub(r"[\x00-\x1f\x7f]+", " ", str(texto or ""))[:500].strip()
    if not limpo.startswith("Abertura ("):
        return ""
    quem = re.sub(r"[^\w.@:-]", "", f"{usuario}@{host}")[:60]
    linha = "Abertura cliente (" + limpo[len("Abertura ("):] + f" | {quem} | {re.sub(r'[^0-9A-Za-z.]', '', versao)[:12]}"
    logging.getLogger("ipe.abertura").info("%s", linha)
    return linha


class CentralServer:
    def __init__(self, db, repo, storage_root: Path, port: int = 8043, host: str = "0.0.0.0",
                 certfile: str = "", keyfile: str = "", name: str = ""):
        self.db, self.repo, self.storage = db, repo, Path(storage_root)
        self.auth = LocalAuth(repo)
        self.port, self.host = port, host
        self.certfile, self.keyfile = certfile, keyfile
        self.name = name or socket.gethostname()
        self.tokens: dict[str, tuple[UserSession, float]] = {}
        self.lembrados: dict[str, float] = {}      # 0.100.104: token -> até quando vale (manter conectado)
        from ipe.network.acesso import Tentativas
        self.tentativas = Tentativas()      # 0.99.24: 5 senhas erradas em 10 min bloqueiam o endereço
        self._lock = threading.Lock()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.on_import = None            # chamado com a lista de estudos recebidos por STOW
        from ipe.central.leituras import Leituras
        self.leituras = Leituras()       # 0.99.31: quem está laudando cada exame
        from ipe.central.atualizacoes import Atualizacoes
        self.atualizacoes = Atualizacoes(self.storage.parent / "Atualizacoes")   # 0.99.56 (onda B1)
        self.settings = None             # 0.99.91: o visualizador web lê idioma, janelas e protocolos daqui
        self.net = None                  # 0.100.9: a fila de rede (enviar ao PACS pelo navegador)
        self.auto = None                 # 0.100.10: a fila de IA (CAD/IA pedida pelo navegador)
        from ipe.central.casos_publicados import Publicados
        self.casos = Publicados(self.storage.parent / "CasosPublicados")   # 0.100.146: pacotes de casos no mesmo endereço
        from ipe.central.ponte import Ponte
        self.ponte = Ponte()             # chamadas que precisam da linha do laço de eventos

    # ------------------------------------------------------------------ ciclo de vida
    @property
    def running(self) -> bool:
        return self._httpd is not None

    @property
    def scheme(self) -> str:
        return "https" if self.certfile else "http"

    def start(self) -> None:
        if self._httpd is not None:
            return
        from ipe.central import envio
        envio.configurar(self.storage)                       # 0.99.96: cópias de envio do visualizador web
        # 0.100.0: as cópias dos exames recentes ficam prontas em segundo plano (de 30 em 30 min)
        dias = int(self.settings.get("central.htj2k_previo_dias", 14) if self.settings is not None else 14)
        if dias > 0:
            def varrer(repo=self.repo):
                import time as _t
                espera, volta = 20, 0
                while True:
                    for _ in range(espera):
                        _t.sleep(1)
                        if self._httpd is None:
                            return
                    try:
                        # 0.100.38: os exames de hoje e de ontem a cada 2 min (o que acabou de chegar fica pronto
                        # antes de ser aberto); os dos últimos `dias`, de 30 em 30 min, como antes
                        envio.varrer_recentes(repo, dias if volta % 15 == 0 else min(dias, 1))
                    except Exception:  # noqa: BLE001
                        log.exception("cópias de envio dos exames recentes")
                    espera, volta = 120, volta + 1
            threading.Thread(target=varrer, name="ipe-envio-recentes", daemon=True).start()
        server = self

        class Handler(_Handler):
            central = server
        httpd = _Servidor((self.host, self.port), Handler)
        httpd.daemon_threads = True
        if self.certfile:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(self.certfile, self.keyfile or None)
            # 0.100.62: a negociação do HTTPS é feita na linha de cada conexão (`_Servidor.process_request_thread`).
            # Antes a porta inteira era embrulhada: a negociação corria na linha que aceita as conexões, e uma
            # conexão que abria e não dizia nada (o navegador adiantando conexões, um celular que dormiu) parava
            # o servidor inteiro até ser fechada — o Ipê Web "sumia" e só voltava reiniciando.
            httpd.tls = ctx
        self.port = httpd.server_address[1]
        self._httpd = httpd
        self._thread = threading.Thread(target=httpd.serve_forever, name="central-http", daemon=True)
        self._thread.start()
        log.info("Servidor central em %s://%s:%d", self.scheme, self.host, self.port)

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd.fechar_abertas()
            self._httpd = None

    def serve_forever(self) -> None:
        self.start()
        try:
            while self._thread is not None and self._thread.is_alive():
                self._thread.join(1.0)
        except KeyboardInterrupt:
            self.stop()

    # ------------------------------------------------------------------ sessões
    def login(self, username: str, password: str, ip: str = "", lembrar: bool = False) -> tuple[str, UserSession]:
        s = self._login(username, password, ip)
        tok = secrets.token_urlsafe(32)
        with self._lock:
            self.tokens[tok] = (s, time.time())
            if lembrar:
                self.lembrados[tok] = time.time() + LEMBRAR_S
        return tok, s

    def _login(self, username: str, password: str, ip: str = "") -> UserSession:
        """Login com limite de tentativas por endereço."""
        falta = self.tentativas.bloqueado(ip)
        if falta:
            raise Bloqueado(f"muitas senhas erradas deste computador: tente de novo em {int(falta // 60) + 1} min")
        try:
            s = self.auth.login(username, password)
        except AuthError:
            self.tentativas.errou(ip)
            raise
        self.tentativas.acertou(ip)
        return s

    def session_for(self, headers, ip: str = "") -> UserSession | None:
        h = headers.get("Authorization", "") or ""
        if h.startswith("Bearer "):
            tok = h[7:].strip()
            with self._lock:
                item = self.tokens.get(tok)
                ate = self.lembrados.get(tok)
                agora = time.time()
                vencido = (agora > ate) if ate is not None else (item is not None and agora - item[1] > TOKEN_IDLE_S)
                if item is None or vencido:
                    self.tokens.pop(tok, None)
                    self.lembrados.pop(tok, None)
                    return None
                self.tokens[tok] = (item[0], time.time())
                s = item[0]
            if getattr(s, "link_id", None):                  # 0.100.108: link de exame — revogado/vencido cai na hora
                from ipe.central import links_exame as LE
                if not LE.ativo(LE.por_id(self.repo, s.link_id)):
                    with self._lock:
                        self.tokens.pop(tok, None)
                        self.lembrados.pop(tok, None)
                    return None
                return s
            # permissões atualizadas (o admin pode ter mudado o perfil)
            s.perms = self._permissoes(s.role)
            return s
        if h.startswith("Basic "):
            try:
                user, _, pw = base64.b64decode(h[6:]).decode("utf-8").partition(":")
                return self._login(user, pw, ip)
            except (AuthError, ValueError):
                return None
        return None

    #: por quanto tempo o servidor guarda as permissões dos perfis e "quem vê este exame" (0.100.38). Mudança
    #: feita neste processo vale na hora (repository.MUDANCAS); feita por outro processo, em até este tempo.
    GUARDA_S = 5.0

    def _permissoes(self, role: str) -> set:
        from ipe.db.repository import MUDANCAS
        agora = time.monotonic()
        g = self.__dict__.get("_perfis")
        if g is None or g[0] != MUDANCAS["config"] or agora - g[1] > self.GUARDA_S:
            from ipe.auth.permissions import role_permissions
            g = self._perfis = (MUDANCAS["config"], agora, role_permissions(self.repo))
        return set(g[2].get(role, set()))

    def manter_conectado_permitido(self) -> bool:
        """0.100.104: o administrador pode desligar o "Manter conectado" (Configurações ▸ Servidor central)."""
        try:
            return bool(self.settings.get("web.manter_conectado", True)) if getattr(self, "settings", None) else True
        except Exception:  # noqa: BLE001
            return True

    def logout(self, headers) -> None:
        h = headers.get("Authorization", "") or ""
        with self._lock:
            self.tokens.pop(h[7:].strip(), None)
            self.lembrados.pop(h[7:].strip(), None)

    # ------------------------------------------------------------------ RPC
    def rpc(self, s: UserSession, method: str, args: list, kwargs: dict, client_host: str):
        if method == "whoami":
            return {"username": s.username, "full_name": s.full_name, "role": s.role, "user_id": s.user_id,
                    "perms": sorted(s.perms)}
        if method == "my_prefs":
            return self.repo.user_prefs(s.user_id) if s.user_id else {}
        if method == "save_my_prefs":
            if s.user_id:
                self.repo.save_user_prefs(s.user_id, args[0] if args else kwargs.get("prefs", {}))
            return None
        # 0.99.56 (ondas B1 e B2): perfil da estação e atualizações — quem e qual papel vêm da sessão
        if method == "perfil_da_estacao":
            comp = str(args[0] if args else kwargs.get("computador", "") or "")
            return self.repo.perfil_da_estacao(comp, s.username, s.role)
        if method in ("salvar_estado", "estado", "esquecer_estado", "estados_anteriores"):
            # cada um tem o seu: o usuário é sempre o da sessão, nunca o que o cliente mandou
            uid = str(args[0] if args else kwargs.get("study_uid", "") or "")
            if not s.can("view"):
                raise PermissionError("seu perfil não permite (view)")
            if uid and not self.pode_ver(s, uid):
                raise PermissionError("o exame está no banco pessoal de outro usuário")
            if method == "salvar_estado":
                dados = args[1] if len(args) > 1 else kwargs.get("dados", {})
                return self.repo.salvar_estado(uid, dados, s.username)
            return getattr(self.repo, method)(uid, s.username)
        if method in ("salvar_revisao_densidade", "revisoes_densidade"):
            # 0.100.43: o revisor é sempre o da sessão; ver as de todos pede a permissão de usuários
            if not s.can("view"):
                raise PermissionError("seu perfil não permite (view)")
            if method == "revisoes_densidade":
                todos = bool(kwargs.get("todos") or (len(args) > 1 and args[1]))
                if todos and not s.can("users"):
                    raise PermissionError("ver as revisões de todos pede a permissão de usuários")
                return self.repo.revisoes_densidade(s.username, todos=todos)
            uid = str(args[0] if args else kwargs.get("study_uid", "") or "")
            if uid and not self.pode_ver(s, uid):
                raise PermissionError("o exame está no banco pessoal de outro usuário")
            dados = args[1] if len(args) > 1 else kwargs.get("dados", {})
            return self.repo.salvar_revisao_densidade(uid, dados, s.username)
        if method == "atualizacoes_todas":
            return self.atualizacoes.todas()
        if method == "atualizacoes_por_plataforma":                     # 0.100.47
            return self.atualizacoes.todas_por_plataforma()
        if method in ("atualizacao_promover", "atualizacao_retirar"):
            if not s.can("users"):
                raise PermissionError("só quem gerencia usuários publica atualizações")
            if method == "atualizacao_promover":
                d = self.atualizacoes.promover(s.full_name or s.username)
            else:
                canal = str(args[0] if args else kwargs.get("canal", ""))
                plat = str(args[1] if len(args) > 1 else kwargs.get("plataforma", "") or "")
                d = self.atualizacoes.retirar(canal, plat or None)
            self.repo.audit("atualizacao", f"{method}: {d}", user=s.username, host=client_host)
            return d
        # 0.100.37: buscar e baixar do PACS pelo servidor (os nós que ele compartilha com os clientes)
        from ipe.central import pacs_servidor as PS
        if method in PS.RPC:
            return PS.rpc(self, s, method, args, kwargs, client_host)
        # 0.100.49: imprimir numa impressora DICOM que o servidor compartilha
        from ipe.central import filme_web as FW
        if method in FW.RPC:
            return FW.rpc(self, s, method, args, kwargs, client_host)
        # 0.100.100: o Ipê cliente pede a IA ao servidor (a mesma fila do Ipê Web)
        if method in ("ia_ferramentas", "ia_pedir", "ia_tarefas", "ia_cancelar"):
            from ipe.central import ia_web as IAW
            d = (args[0] if args else kwargs.get("corpo")) or {}
            if method == "ia_ferramentas":
                return IAW.ferramentas(self, s, {"study": [str(d.get("study") or "")]})
            if method == "ia_tarefas":
                return IAW.tarefas(self, s, {"study": [str(d.get("study") or "")]})
            if method == "ia_pedir":
                r = IAW.pedir(self, s, d)
                self.repo.audit("ia", f"{d.get('tipo', '')} pedida pelo Ipê cliente {client_host}".strip(),
                                user=s.username, study_uid=str(d.get("study") or ""))
                return r
            return IAW.cancelar(self, s, d)
        # 0.100.179: a reunião ao vivo conduzida pelo Ipê de mesa (os participantes assistem pelo Ipê Web)
        from ipe.central import aovivo as AV
        if method in AV.RPC:
            return AV.rpc(self, s, method, args, kwargs, client_host)
        # 0.100.98: lote a partir de planilha rodando no servidor, pedido pelo Ipê cliente
        from ipe.central import lote_servidor as LS
        if method in LS.RPC:
            return LS.rpc(self, s, method, args, kwargs, client_host)
        if method == "change_my_password":
            old, new = args[0], args[1]
            if self.repo.authenticate(s.username, old) is None:
                raise PermissionError("A senha atual não confere.")
            self.repo.set_password(s.user_id, new)
            return None
        need = RPC_METHODS.get(method)
        if need is None:
            raise PermissionError(f"método não permitido: {method}")
        if need and not s.can(need):
            raise PermissionError(f"seu perfil não permite ({need})")
        # 0.99.31 (onda A1): trava de leitura do laudo
        if method == "leitura_comecar":
            uid = args[0] if args else kwargs.get("study_uid", "")
            forcar = bool(args[1] if len(args) > 1 else kwargs.get("forcar", False))
            if not self.pode_ver(s, uid):
                raise PermissionError("o exame está no banco pessoal de outro usuário")
            r = self.leituras.comecar(uid, s.username, s.full_name, forcar)
            if r.get("assumiu_de"):
                self.repo.audit("assumiu_laudo", f"o laudo estava com {r['assumiu_de']}", user=s.username,
                                study_uid=uid, host=client_host)
            return r
        if method == "leitura_manter":
            return self.leituras.manter(args[0] if args else kwargs.get("study_uids", []), s.username)
        if method == "leitura_terminar":
            return self.leituras.terminar(args[0] if args else kwargs.get("study_uid", ""), s.username)
        if method == "leituras_ativas":
            return self.leituras.ativas()
        if method in ("save_report", "sign_report", "delete_report"):
            if method == "save_report":
                uid = str(((args[0] if args else kwargs.get("data")) or {}).get("study_uid", ""))
            else:
                rep = self.repo.report(args[0] if args else kwargs.get("report_id"))
                uid = (rep or {}).get("study_uid", "")
            motivo = self.leituras.bloqueia(uid, s.username) if uid else ""
            if motivo:
                raise PermissionError(motivo + " (para gravar, abra o laudo e escolha assumir)")
        if method == "abertura_cliente":           # 0.100.61
            log_abertura_cliente(str(args[0] if args else kwargs.get("texto", "")),
                                 s.username, client_host, str(args[1] if len(args) > 1 else kwargs.get("versao", "")))
            return None
        if method == "audit":
            action = args[0] if args else kwargs.get("action", "")
            detail = args[1] if len(args) > 1 else kwargs.get("detail", "")
            study_uid = kwargs.get("study_uid", "")
            host = kwargs.get("host", "") or client_host
            return self.repo.audit(action, detail, user=s.username, study_uid=study_uid, host=host)
        if method == "sign_report":           # quem assina é quem está logado no servidor
            rid = args[0] if args else kwargs.get("report_id")
            status = (args[2] if len(args) > 2 else kwargs.get("status", "final"))
            return self.repo.sign_report(rid, s.full_name or s.username, status)
        # 0.99.28: o banco pessoal vale também no servidor — exame de outro banco não sai daqui
        alvo = ""
        if method in POR_EXAME:
            alvo = str(args[0] if args else kwargs.get("study_uid", "") or "")
        elif method == "save_report":
            alvo = str(((args[0] if args else kwargs.get("data")) or {}).get("study_uid", ""))
        elif method == "save_annotation":
            alvo = str(kwargs.get("study_uid", ""))
        elif method == "delete_instance" and args:
            alvo = self.repo.study_of_sop(str(args[0]))
        if alvo and not self.pode_ver(s, alvo):
            raise PermissionError("o exame está no banco pessoal de outro usuário")
        if method in POR_LISTA and (args or kwargs.get("list_id") is not None):
            lid = args[0] if args else kwargs.get("list_id")
            v = self._visao(s)
            info = self.repo.case_list_info(lid) if v is not None and not v.admin else None
            from ipe.auth import visibilidade as V
            if info is not None and not V.visivel(info, v):
                raise PermissionError("a lista é pessoal de outro usuário")
        if method == "set_study_scope":
            return self.mudar_banco(s, *args, **kwargs)
        if method == "search_studies":              # "todos" e o banco de outro: só o administrador
            v = self._visao(s)
            b = str(kwargs.get("banco", args[5] if len(args) > 5 else "visivel") or "visivel")
            if v is not None and not v.admin and (b == "todos" or b.startswith("usuario:")):
                args = list(args[:5])
                kwargs["banco"] = "visivel"
        if method == "retirar_do_servidor":
            return self.retirar(s, alvo)
        if method == "apagar_series_da_mama":      # 0.100.60: só as séries "(Ipê)" da densidade e das calcificações
            from ipe.ai import mama_sr as MS
            return MS._apagar_anteriores(self.repo, str(alvo or ""), self.storage)
        if method in ("links_exame_criar", "links_exame_listar", "links_exame_revogar"):   # 0.100.108
            from ipe.central import links_exame as LE
            if method == "links_exame_criar":
                kw = dict(kwargs or {})
                tok, link = LE.criar(self.repo, str(alvo or ""), kw.get("perms") or [], kw.get("horas") or 24,
                                     kw.get("rotulo") or "", s.username, kw.get("ips") or [])
                return {"token": tok, "link": link, "caminho": f"/web/#/link/{tok}"}
            arg = str(args[0] if args else kwargs.get("id") or kwargs.get("study_uid") or "")
            if method == "links_exame_listar":
                return [x for x in LE.listar(self.repo, arg) if self.pode_ver(s, x["study_uid"])]
            x = LE.por_id(self.repo, arg)
            if x is None or not self.pode_ver(s, x["study_uid"]):
                raise PermissionError("link de outro exame")
            return LE.revogar(self.repo, arg, s.username)
        if method == "refazer_resumo_do_figado":   # 0.100.102: o resumo (OT) da RM do fígado, depois de revisar
            from ipe.ai import figado_resumo as FR
            return FR.gravar(self.repo, self.db, self.storage, str(alvo or ""))
        if method == "apagar_series_dos_esquemas":  # 0.100.73: só as séries dos esquemas-guia que o Ipê gravou
            from ipe.reporting import esquemas_saida as ES
            return ES.apagar_anteriores(self.repo, str(alvo or ""), self.storage)
        if method == "receber_dados_do_exame":     # o banco do exame não muda por aqui (só por set_study_scope)
            pac = args[0] if args else kwargs.get("pacote_", {})
            if pac.get("study_uid") and not self.pode_ver(s, pac["study_uid"]):
                raise PermissionError("o exame está no banco pessoal de outro usuário")
            return self.repo.receber_dados_do_exame(pac, escopo=False)
        if method in SERVER_STORAGE_ARG:
            args = [args[0], self.storage] if args else []
            kwargs.pop("storage_root", None)
        from ipe.auth.visibilidade import com_visao
        with com_visao(s):                    # 0.99.26: o cliente enxerga o que ele vê, não o que a tela do servidor vê
            return getattr(self.repo, method)(*args, **kwargs)

    # ------------------------------------------------------------------ banco pessoal (0.99.28)
    @staticmethod
    def _visao(s):
        from ipe.auth import visibilidade as V
        with V.com_visao(s):
            return V.visao_atual()

    def pode_ver(self, s: UserSession, study_uid: str) -> bool:
        """O dono, quem ele escolheu, o compartilhado — e o administrador (decisão dele)."""
        from ipe.auth import visibilidade as V
        from ipe.db.repository import MUDANCAS
        if getattr(s, "so_exame", None):                     # 0.100.108: link de exame — só aquele
            return study_uid in (getattr(s, "so_exames", None) or {s.so_exame})    # 0.100.179: os da reunião
        v = self._visao(s)
        if v is None or v.admin:
            return True
        # 0.100.38: guardado por alguns segundos — o navegador pede um quadro de cada vez, e cada pedido fazia
        # esta consulta ao banco
        agora = time.monotonic()
        g = self.__dict__.setdefault("_pode_ver", {})
        chave = (s.username, s.role, study_uid)
        it = g.get(chave)
        if it is not None and it[0] == MUDANCAS["escopo"] and agora - it[1] <= self.GUARDA_S:
            return it[2]
        info = self.repo.study_info(study_uid)
        pode = info is None or V.visivel(info, v)
        if len(g) > 2000:
            g.clear()
        g[chave] = (MUDANCAS["escopo"], agora, pode)
        return pode

    def mudar_banco(self, s: UserSession, study_uids, dono: str = "", visivel_para: str = "") -> int:
        """As mesmas regras do botão direito ▸ Banco: o dono mexe no que é dele; tirar do compartilhado
        pede a permissão de configurar; passar para o banco de outro só o administrador."""
        v = self._visao(s)
        dono = (dono or "").strip()
        if v is not None and not v.admin and dono and dono.lower() != v.usuario.lower():
            raise PermissionError("só o administrador põe exame no banco de outro usuário")
        ok = []
        for uid in study_uids or []:
            info = self.repo.study_info(uid)
            if info is None:
                continue
            atual = (info.get("dono") or "").lower()
            if v is None or v.admin or atual == v.usuario.lower() or (not atual and (not dono or s.can("configure"))):
                ok.append(uid)
        n = self.repo.set_study_scope(ok, dono, visivel_para) if ok else 0
        if n:
            self.repo.audit("moveu_banco", f"{n} exame(s) para o " + (f"banco pessoal de {dono}" if dono
                            else "compartilhado") + " (pelo servidor)", user=s.username,
                            study_uid=ok[0] if len(ok) == 1 else "")
        return n

    def retirar(self, s: UserSession, study_uid: str) -> int:
        """Tira do servidor um exame pessoal que o dono levou para o computador dele."""
        v = self._visao(s)
        info = self.repo.study_info(study_uid)
        if info is None:
            return 0
        if v is not None and not v.admin and (info.get("dono") or "").lower() != v.usuario.lower():
            raise PermissionError("só o dono (ou o administrador) tira o exame pessoal do servidor")
        if v is not None and not v.admin and not info.get("dono"):
            raise PermissionError("exame do compartilhado: tirar do servidor pede a permissão de apagar")
        n = self.repo.delete_study(study_uid, self.storage)
        self.repo.audit("retirou_do_servidor", f"levado para o computador de {s.username}", user=s.username,
                        study_uid=study_uid)
        return n

    # ------------------------------------------------------------------ STOW
    def store(self, parts: list[bytes], s: UserSession, banco: str = "") -> dict:
        """STOW. `banco` = "meu": os exames **novos** já entram no banco pessoal de quem mandou (0.99.28)."""
        from ipe.importer.scanner import Importer
        from ipe.importer.thumbnails import generate_thumbnails
        tmp = Path(tempfile.mkdtemp(prefix="dv_stow_"))
        try:
            uids = set()
            for i, data in enumerate(parts):
                (tmp / f"{i:06d}.dcm").write_bytes(data)
                if banco == "meu":
                    uids.add(_study_uid_de(tmp / f"{i:06d}.dcm"))
            uids.discard("")
            ja = set(self.repo.study_uids_present(list(uids))) if uids else set()
            r = Importer(self.db, self.storage).import_paths([tmp])
            if banco == "meu" and s.username:
                novos = sorted(uids - ja)
                if novos:
                    self.repo.set_study_scope(novos, s.username, "")
            try:
                generate_thumbnails(self.repo, r.new_series)
            except Exception:  # noqa: BLE001
                log.exception("miniaturas (STOW)")
            studies = sorted(r.studies)
            self.repo.audit("upload", f"{len(parts)} arquivo(s) recebidos por STOW", user=s.username)
            if self.on_import:
                try:
                    self.on_import(studies)
                except Exception:  # noqa: BLE001
                    pass
            return {"received": len(parts), "summary": r.summary(), "errors": r.errors, "studies": studies}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


_RUIDO: bytes | None = None


#: 0.100.18: erros relatados pelo navegador, por endereço (no máximo 20 por minuto)
_FALHAS_LINK: dict[str, list[float]] = {}        # 0.100.108: tentativas erradas de link de exame, por IP
_ERROS_WEB: dict[str, list[float]] = {}

class _Servidor(ThreadingHTTPServer):
    """0.100.38: as conexões ficam abertas entre pedidos — então desligar o servidor também fecha as que estão
    abertas (senão, uma conexão guardada por um cliente continuaria sendo atendida pelo servidor já desligado)."""

    #: 0.100.62: o contexto do HTTPS (None = servidor em HTTP)
    tls = None
    #: quanto esperar pelo começo da conversa e pela negociação do HTTPS, em segundos
    ESPERA_TLS = 20

    def __init__(self, *a, **k):
        self._abertas: set = set()
        self._trava_abertas = threading.Lock()
        self.sem_tls: set = set()          # conexões que chegaram em HTTP puro num servidor HTTPS
        super().__init__(*a, **k)

    def process_request_thread(self, request, client_address) -> None:
        """0.100.62: num servidor HTTPS, olha o primeiro byte da conexão **na linha dela**: 0x16 é o começo do
        HTTPS (negocia aqui, com prazo); outra coisa é HTTP puro — atendido só para mandar o navegador para o
        https:// do mesmo endereço. Quem não diz nada em `ESPERA_TLS` segundos é desligado."""
        if self.tls is None:
            return super().process_request_thread(request, client_address)
        try:
            request.settimeout(self.ESPERA_TLS)
            primeiro = request.recv(1, socket.MSG_PEEK)
            if not primeiro:
                raise ConnectionError("fechada sem dizer nada")
            if primeiro == b"\x16":
                seguro = self.tls.wrap_socket(request, server_side=True)
                with self._trava_abertas:
                    self._abertas.discard(request)
                    self._abertas.add(seguro)
                request = seguro
            else:
                with self._trava_abertas:
                    self.sem_tls.add(request)
        except Exception as e:  # noqa: BLE001 - negociação recusada, prazo, conexão fechada
            log.debug("conexão com %s sem HTTPS: %s", client_address[0], e)
            self.shutdown_request(request)
            return
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._trava_abertas:
                self.sem_tls.discard(request)

    def get_request(self):
        sock, endereco = super().get_request()
        with self._trava_abertas:
            self._abertas.add(sock)
        return sock, endereco

    def shutdown_request(self, request) -> None:
        with self._trava_abertas:
            self._abertas.discard(request)
        super().shutdown_request(request)

    def fechar_abertas(self) -> None:
        with self._trava_abertas:
            abertas, self._abertas = list(self._abertas), set()
        for sock in abertas:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
    def handle_error(self, request, client_address) -> None:
        """O cliente fechar a conexão (a janela fechou, o download foi cancelado) não é erro do servidor: vai para
        o registro detalhado, sem a pilha na saída de erros."""
        import sys
        e = sys.exc_info()[1]
        if isinstance(e, (ConnectionError, TimeoutError)):
            log.debug("conexão com %s encerrada: %s", client_address[0], e)
            return
        log.exception("HTTP: erro atendendo %s", client_address[0])


class _Handler(BaseHTTPRequestHandler):
    central: CentralServer = None          # definido na subclasse
    protocol_version = "HTTP/1.1"
    #: 0.100.38: os programas clientes agora deixam a conexão aberta entre os pedidos; a que ficar parada por 5 min
    #: (o computador do cliente dormiu, a rede caiu) é fechada, para não prender uma linha do servidor para sempre
    timeout = 300
    #: 0.100.38: sem o algoritmo de Nagle. O cabeçalho e o corpo da resposta saem em duas gravações; numa conexão
    #: que fica aberta, o sistema segurava o corpo pequeno (uma resposta de RPC, um JSON do site) até o outro lado
    #: confirmar o cabeçalho — e a confirmação atrasada custa 40 ms no Linux e até 200 ms no Windows, por pedido.
    disable_nagle_algorithm = True
    server_version = f"{APP_ASCII}/{__version__}"

    def log_message(self, fmt, *args) -> None:  # noqa: D401
        log.debug("HTTP %s " + fmt, self.client_address[0], *args)

    # ------------------------------------------------------------------ respostas
    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8",
              extra: dict | None = None) -> None:
        from ipe.central import web as WEB
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        cab = WEB.cabecalhos(bool(self.central.certfile), pagina=ctype.startswith("text/html"))
        cab.update(extra or {})
        for k, v in cab.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, obj, raw: bool = False) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8") if raw else codec.dumps(obj)
        self._send(code, body)

    def _error(self, code: int, msg: str) -> None:
        self._json(code, {"error": msg}, raw=True)

    def _body(self) -> bytes:
        if getattr(self, "_corpo_guardado", None) is not None:       # 0.100.108: o portão do link já leu
            return self._corpo_guardado
        n = int(self.headers.get("Content-Length") or 0)
        self._corpo_lido = True
        return self.rfile.read(n) if n else b""

    def _sobra_do_corpo(self) -> None:
        """0.100.38: a conexão fica aberta para o próximo pedido — se este foi respondido sem o corpo ser lido (sem
        login, sem permissão, rota errada), o que sobrou dele seria lido como o começo do pedido seguinte. Corpo
        pequeno é lido e jogado fora; grande, a conexão é fechada."""
        if getattr(self, "_corpo_lido", False):
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            n = 0
        if n <= 0:
            return
        if n > 4 << 20:
            self.close_connection = True
            return
        try:
            self.rfile.read(n)
        except OSError:
            self.close_connection = True

    def _entrar_com_link(self, c) -> None:
        """0.100.108: troca o token do link de exame por uma sessão presa ao exame."""
        from ipe.central import links_exame as LE
        ip = self.client_address[0]
        agora = time.time()
        falhas = [t for t in _FALHAS_LINK.get(ip, []) if agora - t < 600]
        if len(falhas) >= 20:
            return self._error(429, "tentativas demais; espere alguns minutos")
        try:
            d = json.loads(self._body() or b"{}")
            link = LE.usar(c.repo, str(d.get("token") or ""), ip)
        except (ValueError, PermissionError) as e:
            _FALHAS_LINK[ip] = falhas + [agora]
            try:
                c.repo.audit("link_exame_negado", str(e), user="link", host=ip)
            except Exception:  # noqa: BLE001
                pass
            return self._error(403, str(e))
        s = LE.sessao(link)
        tok = secrets.token_urlsafe(32)
        with c._lock:
            c.tokens[tok] = (s, agora)
            c.lembrados[tok] = min(float(link["expira"]), agora + LEMBRAR_S)
        return self._json(200, {"token": tok, "study": link["study_uid"], "username": s.username,
                                "full_name": s.full_name, "role": "link", "user_id": None, "perms": sorted(s.perms),
                                "link": sorted(s.link_perms), "expira": int(link["expira"]),
                                "estudos": list(link.get("estudos") or [link["study_uid"]]),
                                "anon": bool(link.get("anon"))}, raw=True)

    def _auth(self) -> UserSession | None:
        try:
            s = self.central.session_for(self.headers, self.client_address[0])
        except Bloqueado as e:
            self._error(429, str(e))
            return None
        if s is None:
            self.send_response(401)
            if not self.headers.get("X-Ipe-Web"):        # 0.99.91: no site, sem a janela de senha do navegador
                self.send_header("WWW-Authenticate", 'Basic realm="Ipe"')
            self.send_header("Content-Type", "application/json")
            body = b'{"error": "login necessario"}'
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        return s

    # ------------------------------------------------------------------ rotas
    def _para_https(self) -> bool:
        """0.100.62: pedido em HTTP puro a um servidor HTTPS → o mesmo endereço em https:// (308)."""
        if self.request not in getattr(self.server, "sem_tls", ()):
            return False
        host = (self.headers.get("Host") or "").strip() or f"{self.server.server_address[0]}:{self.server.server_address[1]}"
        self.send_response(308)
        self.send_header("Location", f"https://{host}{self.path}")
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        return True

    def do_GET(self) -> None:  # noqa: N802
        if self._para_https():
            return
        self._corpo_guardado = None
        try:
            self._route("GET")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa: BLE001
            log.exception("HTTP GET")
            self._error(500, str(e))

    def do_POST(self) -> None:  # noqa: N802
        if self._para_https():
            return
        self._corpo_lido = False
        # 0.100.178: a conexão é reaproveitada (HTTP/1.1): o corpo guardado pelo portão do link no pedido anterior não
        # pode valer para este — o "entrar" da sessão ao vivo chegava com o corpo de outro pedido
        self._corpo_guardado = None
        try:
            self._route("POST")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as e:  # noqa: BLE001
            log.exception("HTTP POST")
            self._error(500, str(e))
        finally:
            self._sobra_do_corpo()

    def _route(self, method: str) -> None:
        parts = urlsplit(self.path)
        path = unquote(parts.path).rstrip("/")
        c = self.central
        if c.casos.tratar(self, method):             # 0.100.146: pacote de casos publicado (/casosmama/…)
            return
        if path == "/api/ping":
            return self._json(200, {"ok": True, "app": APP_NAME, "version": __version__, "name": c.name}, raw=True)
        if path == "/api/velocidade" and method == "GET":  # 0.100.1: o teste de rede do cliente (dados que não comprimem)
            if self.central.session_for(self.headers, self.client_address[0]) is None:
                return self._error(401, "login necessário")
            try:
                mb = max(0.1, min(8.0, float((parse_qs(parts.query).get("mb") or ["2"])[0])))
            except ValueError:
                mb = 2.0
            global _RUIDO
            if _RUIDO is None:
                _RUIDO = os.urandom(1 << 20)
            n = int(mb * (1 << 20))
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(n))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            while n > 0:
                b = _RUIDO[:min(n, len(_RUIDO))]
                self.wfile.write(b)
                n -= len(b)
            return
        if path == "/api/ac" and method == "GET":         # 0.99.74: a AC interna, para o cliente confiar (público)
            from ipe.core.certificados import ac_ao_lado
            pem = ac_ao_lado(c.certfile)
            if pem is None:
                return self._error(404, "este servidor não tem AC interna")
            return self._send(200, pem, "application/x-pem-file")
        if path == "/web" or path.startswith("/web/"):                   # 0.99.91: o visualizador web (público)
            from ipe.central import web as WEB
            bruto = unquote(parts.path)
            if bruto == "/web":
                return self._send(301, b"", "text/plain", {"Location": "/web/"})
            achado = WEB.arquivo_estatico(bruto[len("/web/"):])
            if achado is None:
                return self._error(404, "arquivo do site não encontrado" if WEB.site_instalado()
                                   else "o visualizador web não está instalado neste servidor")
            return self._send(200, achado[0], achado[1])
        if path == "" and method == "GET":
            return self._send(302, b"", "text/plain", {"Location": "/web/"})
        if path == "/api/login" and method == "POST":
            try:
                data = json.loads(self._body() or b"{}")
                lembrar = bool(data.get("lembrar")) and c.manter_conectado_permitido()
                tok, s = c.login(data.get("username", ""), data.get("password", ""), self.client_address[0],
                                 lembrar=lembrar)
            except Bloqueado as e:
                return self._error(429, str(e))
            except AuthError as e:
                c.repo.audit("login_falhou", f"{data.get('username', '')}", user=data.get("username", "?"),
                             host=self.client_address[0])
                return self._error(401, str(e))
            if lembrar:
                c.repo.audit("login_lembrar", "manter conectado por 1 dia (navegador)", user=s.username,
                             host=self.client_address[0])
            return self._json(200, {"token": tok, "lembrar_ate": int(c.lembrados.get(tok, 0)),
                                    "username": s.username, "full_name": s.full_name,
                                    "role": s.role, "user_id": s.user_id, "perms": sorted(s.perms),
                                    "must_change": bool(getattr(s, "must_change", False))}, raw=True)
        if path == "/api/web/erro" and method == "POST":                    # 0.100.18: erro do navegador no registro
            ip = self.client_address[0]
            agora = time.time()
            vistos = [t for t in _ERROS_WEB.get(ip, []) if agora - t < 60]
            if len(vistos) < 20:
                _ERROS_WEB[ip] = vistos + [agora]
                try:
                    d = json.loads((self._body() or b"{}")[:6000])
                    log.warning("Navegador %s: erro em %s: %s | %s | tela %s, seguro=%s | %s", ip,
                                str(d.get("onde", ""))[:40], str(d.get("erro", ""))[:500], str(d.get("navegador", ""))[:300],
                                str(d.get("tela", ""))[:20], d.get("seguro"), str(d.get("pilha", ""))[:1500].replace("\n", " ⏎ "))
                except Exception:  # noqa: BLE001
                    pass
            return self._json(200, {"ok": True}, raw=True)
        if path == "/api/link/entrar" and method == "POST":      # 0.100.108: link de exame (público)
            return self._entrar_com_link(c)
        s = self._auth()
        if s is None:
            return None
        if getattr(s, "so_exame", None):                         # 0.100.108: o link só vê o exame dele
            from ipe.central import links_exame as LE
            corpo = b""
            if method == "POST":
                corpo = self._body()
                self._corpo_guardado = corpo
            motivo = LE.portao(c.repo, s, method, path, parts.query, corpo)
            if motivo:
                return self._error(403, motivo)
        if path == "/api/logout":
            c.logout(self.headers)
            return self._json(200, {"ok": True}, raw=True)
        if path == "/api/rpc" and method == "POST":
            try:
                req = codec.loads(self._body())
                res = c.rpc(s, req["method"], list(req.get("args") or []), dict(req.get("kwargs") or {}),
                            self.client_address[0])
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, {"result": res})
        if path == "/api/web/config" and method == "GET":
            from ipe.central import web as WEB
            prefs = c.repo.user_prefs(s.user_id) if s.user_id else {}
            return self._json(200, WEB.configuracao(c.settings, prefs, {
                "username": s.username, "full_name": s.full_name, "role": s.role, "perms": sorted(s.perms),
                "must_change": bool(getattr(s, "must_change", False))}), raw=True)
        if path.startswith("/api/web/medidas"):                          # 0.99.93 (W2): medidas no banco
            from ipe.central import web as WEB
            try:
                r = WEB.medidas(c.repo, s, method, path, parse_qs(parts.query),
                                json.loads(self._body() or b"{}") if method == "POST" else {}, c.pode_ver)
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/filme/"):                              # 0.100.11: filme do navegador
            from ipe.central import filme_web as FW
            try:
                if method == "GET" and path == "/api/web/filme/opcoes":
                    return self._json(200, FW.opcoes(c, s), raw=True)
                if method != "POST":
                    return self._error(405, "método")
                corpo = json.loads(self._body() or b"{}")
                if path == "/api/web/filme/previa":
                    return self._send(200, FW.previa(c, s, corpo), "image/png")
                if path == "/api/web/filme/pdf":
                    return self._send(200, FW.pdf(c, s, corpo), "application/pdf")
                if path == "/api/web/filme/imprimir":
                    return self._json(200, FW.imprimir(c, s, corpo), raw=True)
                return self._error(404, "rota")
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            except Exception as e:  # noqa: BLE001 - impressora fora, papel errado…
                log.exception("filme do navegador")
                return self._error(502, f"{type(e).__name__}: {e}")
        if path in ("/api/web/ia", "/api/web/ia/pedir", "/api/web/ia/tarefas", "/api/web/ia/cancelar"):
            from ipe.central import ia_web as IA                             # 0.100.10: CAD/IA pelo navegador
            try:
                if method == "GET" and path == "/api/web/ia":
                    r = IA.ferramentas(c, s, parse_qs(parts.query))
                elif method == "GET" and path == "/api/web/ia/tarefas":
                    r = IA.tarefas(c, s, parse_qs(parts.query))
                elif method == "POST" and path in ("/api/web/ia/pedir", "/api/web/ia/cancelar"):
                    corpo = json.loads(self._body() or b"{}")
                    r = (IA.pedir if path.endswith("pedir") else IA.cancelar)(c, s, corpo)
                else:
                    return self._error(405, "método")
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            except (RuntimeError, TimeoutError) as e:
                return self._error(503, str(e))
            return self._json(200, r, raw=True)
        if path in ("/api/web/lista/situacoes", "/api/web/lista/previa"):   # 0.100.20: lista com prévia e filtros
            from ipe.central import lista_web as LW
            try:
                if method == "POST" and path.endswith("situacoes"):
                    r = LW.situacoes(c, s, json.loads(self._body() or b"{}"))
                elif method == "GET" and path.endswith("previa"):
                    r = LW.previa(c, s, parse_qs(parts.query))
                else:
                    return self._error(405, "método")
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path in ("/api/web/anexos", "/api/web/documentos", "/api/web/documento"):
            from ipe.central import anexos_web as AW                        # 0.100.55: anexar PDF/imagens
            q = parse_qs(parts.query)
            try:
                if method == "POST" and path == "/api/web/anexos":
                    n = int(self.headers.get("Content-Length") or 0)
                    if n > AW.LIMITE_BYTES * 4 // 3 + (1 << 20):
                        return self._error(413, "arquivos grandes demais (até 80 MB de uma vez)")
                    r = AW.anexar(c, s, json.loads(self._body() or b"{}"))
                elif method == "GET" and path == "/api/web/documentos":
                    r = AW.documentos(c, s, (q.get("study") or [""])[0])
                elif method == "GET" and path == "/api/web/documento":
                    dados, mime, _t = AW.documento(c, s, (q.get("study") or [""])[0], (q.get("sop") or [""])[0])
                    return self._send(200, dados, mime)
                else:
                    return self._error(405, "método")
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path in ("/api/web/calcvasc", "/api/web/calcvasc/medir", "/api/web/calcvasc/confirmar",
                    "/api/web/calcvasc/previa"):
            from ipe.central import calc_vascular_web as CW                 # 0.100.51: calcificações vasculares
            q = parse_qs(parts.query)
            try:
                if method == "GET" and path == "/api/web/calcvasc/previa":
                    png = CW.previa(c, s, (q.get("study") or [""])[0], int((q.get("i") or ["-1"])[0]))
                    return self._send(200, png, "image/png")
                if method == "GET" and path == "/api/web/calcvasc":
                    r = CW.ver(c, s, (q.get("study") or [""])[0])
                elif method == "POST":
                    d = json.loads(self._body() or b"{}")
                    if path == "/api/web/calcvasc/medir":
                        r = CW.medir(c, s, str(d.get("study") or ""), bool(d.get("de_novo")))
                    elif path == "/api/web/calcvasc/confirmar":
                        r = CW.confirmar(c, s, str(d.get("study") or ""), str(d.get("grau") or ""))
                    else:
                        return self._error(404, "rota")
                else:
                    return self._error(405, "método")
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path in ("/api/web/densidade", "/api/web/densidade/medir", "/api/web/densidade/confirmar"):
            from ipe.central import densidade_web as DW                     # 0.100.50: densidade mamária
            try:
                if method == "GET" and path == "/api/web/densidade":
                    r = DW.ver(c, s, (parse_qs(parts.query).get("study") or [""])[0])
                elif method == "POST":
                    d = json.loads(self._body() or b"{}")
                    if path == "/api/web/densidade/medir":
                        r = DW.medir(c, s, str(d.get("study") or ""), bool(d.get("de_novo")))
                    elif path == "/api/web/densidade/confirmar":
                        r = DW.confirmar(c, s, str(d.get("study") or ""), str(d.get("categoria") or ""))
                    else:
                        return self._error(404, "rota")
                else:
                    return self._error(405, "método")
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path in ("/api/web/achados", "/api/web/achados/revisar"):      # 0.100.16: revisar achados de IA
            from ipe.central import achados_web as AW
            try:
                if method == "GET" and path == "/api/web/achados":
                    r = AW.achados(c, s, parse_qs(parts.query))
                elif method == "POST" and path == "/api/web/achados/revisar":
                    r = AW.revisar(c, s, json.loads(self._body() or b"{}"))
                else:
                    return self._error(405, "método")
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/impressoes/"):                         # 0.100.68: Impressões e Painel (admin e técnico)
            from ipe.central import impressoes_web as IW
            acao = path.rsplit("/", 1)[-1]
            try:
                if method == "GET" and acao == "folha":
                    return self._send(200, IW.folha(c, s, parse_qs(parts.query)), "image/png")
                corpo = json.loads(self._body() or b"{}") if method == "POST" else {}
                r = IW.rota(c, s, method, acao, parse_qs(parts.query), corpo)
            except PermissionError as e:
                return self._error(403, str(e))
            except LookupError as e:
                return self._error(404, str(e).strip("'"))
            except (TypeError, ValueError, RuntimeError) as e:
                return self._error(400, str(e))
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/esquemas/"):                           # 0.100.72: esquemas-guia do laudo
            from ipe.central import esquemas_web as EW
            try:
                corpo = json.loads(self._body() or b"{}") if method == "POST" else {}
                r = EW.rota(c, s, method, path.rsplit("/", 1)[-1], parse_qs(parts.query), corpo, self.client_address[0])
            except PermissionError as e:
                return self._error(403, str(e))
            except LookupError as e:
                return self._error(404, str(e).strip("'"))
            except (TypeError, ValueError, RuntimeError) as e:
                return self._error(400, str(e))
            if isinstance(r, bytes):
                return self._send(200, r, "image/png", {"Cache-Control": "no-store"})
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/aovivo/"):                             # 0.100.178: compartilhar ao vivo
            from ipe.central import aovivo as AV
            acao = path.rsplit("/", 1)[-1]
            try:
                if method == "GET" and acao == "ouvir":
                    return AV.ouvir(c, s, parse_qs(parts.query), self)
                corpo = json.loads(self._body() or b"{}") if method == "POST" else {}
                r = AV.rota(c, s, method, acao, parse_qs(parts.query), corpo)
            except PermissionError as e:
                return self._error(403, str(e))
            except LookupError as e:
                return self._error(404, str(e).strip("'"))
            except (TypeError, ValueError, KeyError) as e:
                return self._error(400, str(e).strip("'"))
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/listas/"):                             # 0.100.179: listas de casos e reunião
            from ipe.central import listas_web as LW
            try:
                corpo = json.loads(self._body() or b"{}") if method == "POST" else {}
                r = LW.rota(c, s, method, path.rsplit("/", 1)[-1], parse_qs(parts.query), corpo)
            except PermissionError as e:
                return self._error(403, str(e))
            except LookupError as e:
                return self._error(404, str(e).strip("'"))
            except (TypeError, ValueError, KeyError) as e:
                return self._error(400, str(e).strip("'"))
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/odonto/"):                             # 0.100.178: odontologia no Ipê Web
            from ipe.central import odonto_web as OW
            try:
                corpo = json.loads(self._body() or b"{}") if method == "POST" else {}
                r = OW.rota(c, s, method, path.rsplit("/", 1)[-1], parse_qs(parts.query), corpo, self.client_address[0])
            except PermissionError as e:
                return self._error(403, str(e))
            except LookupError as e:
                return self._error(404, str(e).strip("'"))
            except (TypeError, ValueError, RuntimeError, KeyError) as e:
                return self._error(400, str(e).strip("'"))
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/pirads/"):                             # 0.100.79: PI-RADS (RM de próstata)
            from ipe.central import pirads_web as PW
            try:
                corpo = json.loads(self._body() or b"{}") if method == "POST" else {}
                r = PW.rota(c, s, method, path.rsplit("/", 1)[-1], parse_qs(parts.query), corpo, self.client_address[0])
            except PermissionError as e:
                return self._error(403, str(e))
            except LookupError as e:
                return self._error(404, str(e).strip("'"))
            except (TypeError, ValueError, RuntimeError) as e:
                return self._error(400, str(e))
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/cadastros/"):                          # 0.100.71: Cadastros (só administradores)
            from ipe.central import cadastros_web as CW
            try:
                corpo = json.loads(self._body() or b"{}") if method == "POST" else {}
                r = CW.rota(c, s, method, path.rsplit("/", 1)[-1], parse_qs(parts.query), corpo, self.client_address[0])
            except PermissionError as e:
                return self._error(403, str(e))
            except LookupError as e:
                return self._error(404, str(e).strip("'"))
            except (TypeError, ValueError, RuntimeError) as e:
                return self._error(400, str(e))
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/gestao/"):                             # 0.100.63: a Gestão DICOM (só administradores)
            from ipe.central import gestao_web as GW
            try:
                corpo = json.loads(self._body() or b"{}") if method == "POST" else {}
                r = GW.rota(c, s, method, path.rsplit("/", 1)[-1], parse_qs(parts.query), corpo, self.client_address[0])
            except PermissionError as e:
                return self._error(403, str(e))
            except LookupError as e:
                return self._error(404, str(e).strip("'"))
            except (TypeError, ValueError, RuntimeError) as e:
                return self._error(400, str(e))
            return self._json(200, r, raw=True)
        if path in ("/api/web/links", "/api/web/links/revogar"):            # 0.100.109: link do exame pelo navegador
            from ipe.central import links_exame as LE
            if not s.can("export") or getattr(s, "so_exame", None):
                return self._error(403, "criar link de exame pede a permissão de exportar")
            try:
                if method == "GET":
                    study = (parse_qs(parts.query).get("study") or [""])[0]
                    if not study or not c.pode_ver(s, study):
                        return self._error(403, "exame fora do seu banco")
                    r = {"links": LE.listar(c.repo, study), "permissoes": {k: v[0] for k, v in LE.PERMISSOES.items()},
                         "validades": list(LE.VALIDADES_H)}
                elif path == "/api/web/links" and method == "POST":
                    d = json.loads(self._body() or b"{}")
                    study = str(d.get("study") or "")
                    if not study or not c.pode_ver(s, study):
                        return self._error(403, "exame fora do seu banco")
                    tok, link = LE.criar(c.repo, study, d.get("perms") or [], d.get("horas") or 24,
                                         str(d.get("rotulo") or ""), s.username)
                    r = {"link": link, "caminho": f"/web/#/link/{tok}"}
                elif method == "POST":
                    d = json.loads(self._body() or b"{}")
                    x = LE.por_id(c.repo, str(d.get("id") or ""))
                    if x is None or not c.pode_ver(s, x["study_uid"]):
                        return self._error(403, "link de outro exame")
                    r = {"ok": LE.revogar(c.repo, x["id"], s.username)}
                else:
                    return self._error(405, "método")
            except (TypeError, ValueError) as e:
                return self._error(400, str(e))
            return self._json(200, r, raw=True)
        if path == "/api/web/abrir" and method == "POST":                     # 0.100.103: chamada externa
            from ipe.central import abrir_web as AW
            try:
                r = AW.buscar(c, s, json.loads(self._body() or b"{}"))
            except PermissionError as e:
                return self._error(403, str(e))
            except (TypeError, ValueError, RuntimeError) as e:
                return self._error(400, str(e))
            return self._json(200, r, raw=True)
        if path.startswith("/api/web/pacs/"):                               # 0.100.37: buscar e baixar do PACS
            from ipe.central import pacs_servidor as PS
            try:
                acao = path.rsplit("/", 1)[-1]
                if method == "GET" and acao == "nos":
                    r = PS.nos(c, s)
                elif method == "GET" and acao == "downloads":
                    r = PS.downloads(c, s)
                elif method == "POST":
                    corpo = json.loads(self._body() or b"{}")
                    if acao == "buscar":
                        r = PS.buscar(c, s, corpo.get("no"), corpo.get("filtros") or {}, "web")
                    elif acao == "series":
                        r = PS.series(c, s, corpo.get("no"), corpo.get("study") or "")
                    elif acao == "baixar":
                        r = PS.baixar(c, s, corpo.get("no"), corpo.get("study") or "", corpo.get("series"),
                                      corpo.get("rotulo") or "", corpo.get("banco"), "web")
                    elif acao == "cancelar":
                        r = PS.cancelar(c, s, corpo.get("id"))
                    else:
                        return self._error(404, "rota")
                else:
                    return self._error(405, "método")
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            except RuntimeError as e:
                return self._error(503, str(e))
            except Exception as e:  # noqa: BLE001 - o PACS não respondeu, recusou…
                log.warning("PACS pelo navegador: %s", e)
                return self._error(502, f"PACS: {e}")
            return self._json(200, r, raw=True)
        if path in ("/api/web/destinos", "/api/web/enviar", "/api/web/envios", "/api/web/envios/cancelar"):
            from ipe.central import envios_web as EW                       # 0.100.9: enviar ao PACS
            try:
                if path == "/api/web/destinos" and method == "GET":
                    r = EW.destinos(c, s)
                elif path == "/api/web/envios" and method == "GET":
                    r = EW.envios(c, s)
                elif method == "POST":
                    corpo = json.loads(self._body() or b"{}")
                    r = (EW.enviar if path.endswith("enviar") else EW.cancelar)(c, s, corpo)
                else:
                    return self._error(405, "método")
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            except RuntimeError as e:
                return self._error(503, str(e))
            return self._json(200, r, raw=True)
        if path == "/api/web/overlays" and method == "GET":                # 0.100.2: overlay / CAD
            from ipe.central import web as WEB
            try:
                r = WEB.overlays(c.repo, s, parse_qs(parts.query), c.pode_ver, c.settings)
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path == "/api/web/series_ia" and method == "GET":               # 0.100.14: selo IA nas miniaturas
            from ipe.central import web as WEB
            try:
                r = WEB.series_ia(c.repo, s, parse_qs(parts.query), c.pode_ver)
            except PermissionError as e:
                return self._error(403, str(e))
            return self._json(200, r, raw=True)
        if path in ("/api/web/suv", "/api/web/seg") and method == "GET":   # 0.99.94 (W3): PET/CT
            from ipe.central import web as WEB
            fn = WEB.suv_da_serie if path.endswith("suv") else WEB.seg_mapa
            try:
                r = fn(c.repo, s, parse_qs(parts.query), c.pode_ver)
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path in ("/api/web/mamografia", "/api/web/dinamica", "/api/web/dinamica_movimento") and method == "GET":
            from ipe.central import web as WEB
            prefs = c.repo.user_prefs(s.user_id) if s.user_id else {}
            fn = {"/api/web/mamografia": WEB.mamografia, "/api/web/dinamica": WEB.dinamica,
                  "/api/web/dinamica_movimento": WEB.dinamica_movimento}[path]
            try:
                r = fn(c.repo, s, parse_qs(parts.query), c.pode_ver, c.settings, prefs)
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path == "/api/web/laudo" and method == "GET":                  # 0.99.98 (W6): laudo no navegador
            from ipe.central import web as WEB
            try:
                r = WEB.laudo(c.repo, s, parse_qs(parts.query), c.pode_ver, c.leituras, getattr(c, "settings", None))
            except PermissionError as e:
                return self._error(403, str(e))
            except (KeyError, TypeError, ValueError) as e:
                return self._error(400, f"{type(e).__name__}: {e}")
            return self._json(200, r, raw=True)
        if path in ("/api/web/birads_texto", "/api/web/laudo_pdf", "/api/web/laudo_assinado") and method == "POST":
            from ipe.central import laudo_web as LW                         # 0.100.4: fim do laudo no navegador
            data = json.loads(self._body() or b"{}")
            if not s.can("view"):
                return self._error(403, "sem permissão")
            if path == "/api/web/birads_texto":
                return self._json(200, LW.textos_birads(data.get("fields") or {}), raw=True)
            rep = c.repo.report(int(data.get("id") or 0))
            if not rep or not c.pode_ver(s, rep.get("study_uid", "")):
                return self._error(404, "laudo não encontrado")
            info = c.repo.study_info(rep["study_uid"]) or {}
            op = {k: data[k] for k in ("cabecalho", "assinatura", "pdf", "sr") if k in data}
            pref = {**LW.preferencias(getattr(c, "settings", None), s.username, info), **op}
            if path == "/api/web/laudo_pdf":
                try:
                    from ipe.reporting import esquemas_saida as ES
                    pdf = LW.pdf_do_laudo(info, rep, pref["cabecalho"], pref["assinatura"],
                                          ES.figuras(c.repo, rep["study_uid"], so_do_laudo=True))
                except Exception as e:  # noqa: BLE001
                    log.exception("laudo web: PDF")
                    return self._error(500, f"PDF: {e}")
                if s.can("report"):
                    LW.guardar_preferencias(getattr(c, "settings", None), s.username, op)
                c.repo.audit("laudo_pdf", rep.get("title") or "", s.username, rep["study_uid"], self.client_address[0])
                return self._send(200, pdf, "application/pdf")
            # depois de assinar: o PDF e o SR no exame e a busca ativa — uma vez por laudo
            if not s.can("sign_report"):
                return self._error(403, "sem permissão para assinar")
            if rep.get("status") not in ("final", "amended"):
                return self._error(409, "o laudo ainda não foi assinado")
            feitos = c.__dict__.setdefault("_laudos_exportados", set())
            if rep["id"] in feitos:
                return self._json(200, {"mensagens": []}, raw=True)
            feitos.add(rep["id"])
            LW.guardar_preferencias(getattr(c, "settings", None), s.username, op)
            msgs = LW.depois_de_assinar(c.repo, c.storage, rep, info, {**pref, "usuario": s.username},
                                        getattr(c, "settings", None))
            return self._json(200, {"mensagens": msgs}, raw=True)
        if path == "/api/web/abertura" and method == "POST":                # 0.100.60: o tempo de abertura no navegador
            try:
                log_abertura_web(json.loads((self._body() or b"{}")[:4000]), self.client_address[0])
            except Exception:  # noqa: BLE001
                pass
            return self._json(200, {"ok": True}, raw=True)
        if path == "/api/web/abriu" and method == "POST":
            data = json.loads(self._body() or b"{}")
            uid = str(data.get("study_uid", ""))
            if uid and c.pode_ver(s, uid):
                c.repo.audit("web_abriu", f"abriu no navegador: {uid}", user=s.username, host=self.client_address[0])
            return self._json(200, {"ok": True}, raw=True)
        if path.startswith("/api/atualizacao"):
            return self._atualizacao(method, path, parse_qs(parts.query), s)
        if path.startswith("/dicomweb"):
            return self._dicomweb(method, path[len("/dicomweb"):], parse_qs(parts.query), s)
        return self._error(404, "rota desconhecida")

    # ------------------------------------------------------------------ atualizações (0.99.56, onda B1)
    def _atualizacao(self, method: str, path: str, q: dict, s: UserSession) -> None:
        from ipe.central import atualizacoes as AT
        c = self.central
        first = lambda k: (q.get(k) or [""])[0]          # noqa: E731
        canal = first("canal") or "estavel"
        if canal not in ("estavel", "teste"):
            return self._error(400, "canal desconhecido")
        plataforma = first("plataforma")                  # 0.100.47: o cliente diz o seu sistema
        if plataforma and plataforma not in AT.PLATAFORMAS:
            return self._error(400, "plataforma desconhecida")
        if method == "GET" and path == "/api/atualizacao":
            return self._json(200, c.atualizacoes.info(canal, plataforma or None) or {}, raw=True)
        if method == "GET" and path == "/api/atualizacao/pacote":
            arq = c.atualizacoes.caminho(canal, plataforma or None)
            if arq is None:
                return self._error(404, "nenhum pacote neste canal")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(arq.stat().st_size))
            self.end_headers()
            with open(arq, "rb") as f:
                shutil.copyfileobj(f, self.wfile, 1 << 20)
            return None
        if method == "POST" and path == "/api/atualizacao":
            if not s.can("users"):
                return self._error(403, "só quem gerencia usuários publica atualizações")
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0:
                return self._error(400, "pacote vazio")
            tmp = Path(tempfile.mkdtemp(prefix="ipe_atualiza_"))
            try:
                arq = tmp / "pacote"
                with open(arq, "wb") as f:                   # em pedaços: o instalador tem centenas de MB
                    self._corpo_lido = True
                    falta = n
                    while falta > 0:
                        bloco = self.rfile.read(min(falta, 1 << 20))
                        if not bloco:
                            break
                        f.write(bloco)
                        falta -= len(bloco)
                try:
                    d = c.atualizacoes.publicar(arq, first("nome") or "pacote", first("versao"), canal,
                                                first("notas"), s.full_name or s.username, plataforma)
                except ValueError as e:
                    return self._error(400, str(e))
                c.repo.audit("atualizacao", f"publicou {d['versao']} ({d.get('plataforma', '')}) no canal {canal}",
                             user=s.username,
                             host=self.client_address[0])
                return self._json(200, d, raw=True)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        return self._error(404, "rota desconhecida")

    # ------------------------------------------------------------------ DICOMweb
    def _dicomweb(self, method: str, path: str, q: dict, s: UserSession) -> None:
        c = self.central
        seg = [p for p in path.split("/") if p]
        if method == "POST" and seg == ["studies"]:
            if not s.can("import"):
                return self._error(403, "seu perfil não permite importar")
            boundary = DW.boundary_of(self.headers.get("Content-Type", ""))
            parts = DW.split_multipart(self._body(), boundary)
            banco = (self.headers.get("X-Ipe-Banco", "") or "").strip().lower()
            return self._json(200, c.store(parts, s, banco=banco), raw=True)
        if not s.can("view"):
            return self._error(403, "sem permissão")
        if len(seg) >= 2 and seg[0] == "studies" and not c.pode_ver(s, seg[1]):
            return self._error(404, "nada encontrado")        # 0.99.28: exame do banco pessoal de outro
        # QIDO-RS
        if seg == ["studies"]:
            first = lambda k: (q.get(k) or [""])[0]
            text = first("PatientName").replace("*", "") or first("PatientID") or first("AccessionNumber")
            date = first("StudyDate")
            d_from, _, d_to = date.partition("-")
            from ipe.auth.visibilidade import com_visao
            with com_visao(s):                # 0.99.28: a busca vê o que quem pede vê
                rows = c.repo.search_studies(text=text, modality=first("ModalitiesInStudy"),
                                             date_from=d_from, date_to=d_to or d_from if date else "",
                                             limit=int(first("limit") or 500))
            if first("StudyInstanceUID"):
                rows = [r for r in rows if r.study_uid == first("StudyInstanceUID")]
            js = [DW.study_json(r) for r in rows]
            if getattr(s, "anon_nomes", None) is not None:      # 0.100.179: reunião anonimizada (link de convidado)
                from ipe.central import listas_web as LW
                js = LW.anonimizar_json(js, s.anon_nomes)
            return self._send(200, json.dumps(js).encode(), "application/dicom+json")
        if len(seg) == 3 and seg[0] == "studies" and seg[2] == "series":
            rows = c.repo.series_for_study(seg[1])
            return self._send(200, json.dumps([DW.series_json(r) for r in rows]).encode(), "application/dicom+json")
        if len(seg) == 5 and seg[0] == "studies" and seg[2] == "series" and seg[4] == "instances":
            rows = c.repo.instances_for_series(seg[3])
            return self._send(200, json.dumps([DW.instance_json(seg[1], seg[3], i) for i in rows]).encode(),
                              "application/dicom+json")
        # 0.99.91: o que o visualizador web pede (metadados, quadros, miniatura)
        if len(seg) == 5 and seg[0] == "studies" and seg[2] == "series" and seg[4] == "metadata":
            from ipe.central import web as WEB
            # 0.99.99: lido em paralelo e guardado; e as outras séries do exame já começam a ser lidas
            if (q.get("fresco") or [""])[0]:              # 0.100.105: a série cresceu (exame chegando)
                WEB.CAMINHOS.esquecer(seg[3])
            WEB.aquecer_exame(c.repo, seg[1], "/dicomweb", primeiro=seg[3])
            pronto = WEB.metadados_prontos(c.repo, seg[1], seg[3], "/dicomweb")
            if not pronto:
                return self._error(404, "nada encontrado")
            corpo, gz = pronto
            if getattr(s, "anon_nomes", None) is not None:      # 0.100.179: reunião anonimizada
                from ipe.central import listas_web as LW
                corpo = json.dumps(LW.anonimizar_json(json.loads(corpo), s.anon_nomes)).encode()
                return self._send(200, corpo, "application/dicom+json")
            # 0.99.96: as cópias de envio da série começam já (o navegador vai pedir os quadros em seguida)
            from ipe.central import envio
            envio.preparar_serie([p for p in WEB.CAMINHOS.da_serie(c.repo, seg[3]).values() if p])
            if "gzip" in (self.headers.get("Accept-Encoding") or "") and len(corpo) > 4096:
                return self._send(200, gz, "application/dicom+json",      # os metadados de uma TC: ~10× menores
                                  extra={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
            return self._send(200, corpo, "application/dicom+json")
        if len(seg) == 5 and seg[0] == "studies" and seg[2] == "series" and seg[4] == "thumbnail":
            png = next((r.thumbnail for r in c.repo.series_for_study(seg[1]) if r.series_uid == seg[3]), None)
            if not png:                                       # ainda não feita: faz agora (a do Ipê)
                from ipe.importer.thumbnails import generate_thumbnails
                try:
                    generate_thumbnails(c.repo, [seg[3]])
                except Exception:  # noqa: BLE001
                    log.exception("miniatura (web)")
                png = next((r.thumbnail for r in c.repo.series_for_study(seg[1]) if r.series_uid == seg[3]), None)
            if not png:
                return self._error(404, "sem miniatura")
            return self._send(200, bytes(png), "image/png")
        if len(seg) == 8 and seg[0] == "studies" and seg[4] == "instances" and seg[6] == "frames":
            from ipe.central import web as WEB
            caminho = WEB.CAMINHOS.da_serie(c.repo, seg[3]).get(seg[5])
            if not caminho or not Path(caminho).exists():
                return self._error(404, "nada encontrado")
            from ipe.central import envio
            # 0.99.96: o conteúdo de uma instância não muda — o navegador guarda e só revalida (304, sem corpo).
            # "no-cache" (e não "immutable"): a revalidação passa pela senha, então outro usuário no mesmo navegador
            # não vê do cache o que não pode ver.
            tag = envio.etag(caminho, seg[7])
            cache = {"Cache-Control": "private, no-cache", "ETag": tag} if tag else {}
            if tag and self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                for k, v in cache.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            try:
                numeros = [int(x) for x in seg[7].split(",") if x.strip()]
                # 0.100.38: com a cópia de envio pronta, ela sai direto do cache — sem abrir o arquivo original
                # (antes, o original inteiro era lido e interpretado a cada quadro, mesmo com a cópia pronta)
                partes = envio.quadros_prontos(caminho, numeros)
                if partes is None:
                    with envio.atendendo():
                        partes = WEB.quadros_para_web(caminho, numeros)
            except (ValueError, IndexError) as e:
                return self._error(400, str(e))
            boundary = DW.new_boundary()
            corpo = WEB.multipart_quadros(partes, boundary)
            return self._send(200, corpo, f'multipart/related; type="application/octet-stream"; boundary={boundary}',
                              extra=cache)
        # WADO-RS
        files: list[str] = []
        metas: dict | None = None
        # 0.100.38: o Ipê cliente pede as colunas de cada imagem junto (cabeçalho da parte): ele grava no cache
        # sem reler o arquivo. E pede de uma vez a imagem do meio de cada série (…/amostras), para abrir o exame.
        direto = bool(self.headers.get("X-Ipe-Cliente"))
        linhas = None
        if len(seg) == 3 and seg[0] == "studies" and seg[2] == "amostras":
            quais = [u for u in (q.get("series") or [""])[0].split(",") if u]
            por_serie: dict[str, list] = {}
            for ln in c.repo.instancias_para_envio(seg[1], quais or None):
                por_serie.setdefault(ln["series_uid"], []).append(ln)
            linhas = [v[len(v) // 2] for v in por_serie.values() if v]
        elif direto and len(seg) == 2 and seg[0] == "studies":
            linhas = c.repo.instancias_para_envio(seg[1])
        elif direto and len(seg) == 4 and seg[0] == "studies" and seg[2] == "series":
            linhas = c.repo.instancias_para_envio(seg[1], [seg[3]])
        elif direto and len(seg) == 6 and seg[4] == "instances":
            linhas = c.repo.instancias_para_envio(seg[1], [seg[3]], seg[5])
        elif len(seg) == 2 and seg[0] == "studies":
            files = c.repo.files_for_study(seg[1])
        elif len(seg) == 4 and seg[0] == "studies" and seg[2] == "series":
            files = c.repo.files_for_study(seg[1], [seg[3]])
        elif len(seg) == 6 and seg[4] == "instances":
            files = [i["path"] for i in c.repo.instances_for_series(seg[3]) if i["sop_uid"] == seg[5]]
        else:
            return self._error(404, "rota DICOMweb desconhecida")
        if linhas is not None:
            linhas = [ln for ln in linhas if ln["file_path"] and Path(ln["file_path"]).exists()]
            files = [ln["file_path"] for ln in linhas]
            metas = {ln["file_path"]: {k: v for k, v in ln.items() if k != "file_path"} for ln in linhas}
        else:
            files = [f for f in files if f and Path(f).exists()]
        if not files:
            return self._error(404, "nada encontrado")
        boundary = DW.new_boundary()
        ctype = f'multipart/related; type="application/dicom"; boundary={boundary}'
        # 0.100.0: o programa ligado ao servidor pode pedir os pixels em HTJ2K sem perda (2 a 4× menos bytes na
        # rede); o acervo não muda — vai a cópia de envio, conferida, feita aqui (4 de cada vez, à frente) e guardada
        from ipe.central import envio
        if envio.HTJ2K_RPCL in (self.headers.get("Accept") or "") and envio.codec() == "htj2k":
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            from concurrent.futures import ThreadPoolExecutor

            def mandar(b: bytes) -> None:
                if b:
                    self.wfile.write(f"{len(b):X}\r\n".encode("ascii") + b + b"\r\n")
            # quem estiver pronto vai comprimido; o que ainda não ficou pronto quando chega a vez vai como está
            # (numa rede rápida, esperar a compressão seria mais lento que mandar) — e fica pronto para a próxima
            ex = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ipe-wado")
            try:
                with envio.atendendo():
                    futuros = [ex.submit(envio.arquivo_para_rede, f) if not envio.pronto_para_rede(f) else None
                               for f in files]
                    for f, fut in zip(files, futuros):
                        if fut is None:
                            caminho = envio.arquivo_para_rede(f)
                        elif fut.done():
                            caminho = fut.result()
                        else:
                            caminho = f
                        m = None
                        if metas is not None:                 # a sintaxe do que vai, não a do acervo
                            m = dict(metas[f], transfer_syntax=envio.HTJ2K_RPCL) if caminho != f else metas[f]
                            m = {str(caminho): m}
                        for chunk in DW.multipart_iter([caminho], boundary, final=False, metas=m):
                            mandar(chunk)
            finally:
                ex.shutdown(wait=False, cancel_futures=True)
            mandar(f"--{boundary}--\r\n".encode("ascii"))
            self.wfile.write(b"0\r\n\r\n")
            return
        if metas is not None:                                 # o tamanho muda com os cabeçalhos: em pedaços
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for chunk in DW.multipart_iter(files, boundary, metas=metas):
                if chunk:
                    self.wfile.write(f"{len(chunk):X}\r\n".encode("ascii") + chunk + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
            return
        total = _multipart_length(files, boundary)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(total))
        self.end_headers()
        for chunk in DW.multipart_iter(files, boundary):
            self.wfile.write(chunk)


def _study_uid_de(path) -> str:
    try:
        import pydicom
        return str(pydicom.dcmread(str(path), stop_before_pixels=True, specific_tags=["StudyInstanceUID"],
                                   force=True).get("StudyInstanceUID", "") or "")
    except Exception:  # noqa: BLE001
        return ""


def _multipart_length(files, boundary: str) -> int:
    """Tamanho exato do corpo multipart (para Content-Length) sem ler os arquivos."""
    total = 0
    for p in files:
        size = Path(p).stat().st_size
        total += len((f"--{boundary}\r\nContent-Type: application/dicom\r\n"
                      f"Content-Length: {size}\r\n\r\n").encode("ascii")) + size + 2
    return total + len(f"--{boundary}--\r\n")
