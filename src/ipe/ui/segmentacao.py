"""Segmentar órgãos abdominais pela tela (0.98): banco ▸ botão direito na série, ou quadro ▸ botão
direito. O TotalSegmentator roda num processo separado (QProcess) — a tela não trava, a barra mostra
a etapa e o tempo, e Cancelar mata o processo. Uma segmentação por vez: em CPU, duas ao mesmo tempo
só deixam as duas mais lentas.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from ipe.ai import totalseg as TS

log = logging.getLogger(__name__)

_rodando: list = []            # a segmentação em curso (e a referência que a mantém viva)
_rodando_servidor: list = []   # 0.100.100: as pedidas ao servidor central (só a referência; não ocupam este PC)
_fila: list = []               # 0.100.101: as pedidas enquanto outra rodava — começam sozinhas, na ordem
_vigia: list = []              # o QTimer que olha a fila


def _vigiar_fila() -> None:
    """A cada 2 s, se nada roda e há alguém na fila, o primeiro começa (inclusive depois de uma automática)."""
    if _vigia:
        if not _vigia[0].isActive():
            _vigia[0].start()
        return
    t = QTimer(QApplication.instance())
    t.setInterval(2000)

    def olhar():
        if not _fila:
            t.stop()
            return
        if ocupado():
            from ipe.ai import tarefas as TA
            for i, s in enumerate(list(_fila), start=1):
                TA.REGISTRO.mudar(getattr(s, "tarefa", None), etapa=f"na fila ({i}º)")
            return
        _fila.pop(0)._sair_da_fila()
    t.timeout.connect(olhar)
    _vigia.append(t)
    t.start()


def _valido(obj) -> bool:
    """O objeto do Qt ainda existe (não foi apagado junto com a janela que o criou)?"""
    if obj is None:
        return False
    try:
        import shiboken6
        return shiboken6.isValid(obj)
    except Exception:  # noqa: BLE001
        return True


def _limpar_mortas() -> None:
    """Tira da lista as segmentações cujo objeto o Qt já apagou (0.99.34) e libera o exame delas: antes,
    uma segmentação perdida deixava o programa "ocupado" para sempre — nenhuma outra IA rodava."""
    from ipe.ai import tarefas as TA
    for s in list(_rodando):
        if not _valido(s):
            _rodando.remove(s)
            uid = getattr(s, "_study_uid", "")
            TS.EM_CURSO.discard(uid)
            TA.REGISTRO.mudar(getattr(s, "tarefa", None), TA.ERRO, etapa="",
                              mensagem="interrompida (a janela que a rodava foi fechada)")


def ocupado() -> bool:
    _limpar_mortas()
    return bool(_rodando) or bool(TS.EM_CURSO)


# ------------------------------------------------------------------ instalar (versão 1: baixa uma vez)
def instalador() -> Path | None:
    """O instalar_segmentacao.bat (.sh no Linux): no pacote vem junto do programa; rodando do
    código-fonte, está na pasta do projeto."""
    from ipe.core.runtime import resource_dir
    nome = "instalar_segmentacao.bat" if sys.platform == "win32" else "instalar_segmentacao.sh"
    base = resource_dir()
    for c in (base / nome, base.parent.parent / nome, base.parent / nome):
        if c.is_file():
            return c
    return None


URL_VCREDIST = "https://aka.ms/vs/17/release/vc_redist.x64.exe"


def tem_visual_cpp(plataforma: str | None = None) -> bool:
    """0.99.72: o Microsoft Visual C++ Redistributable 2015-2022 x64, que o PyTorch precisa no Windows (o Ipê em
    si e o Python não). Fora do Windows, sempre True."""
    if not (plataforma or sys.platform).startswith("win"):
        return True
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64",
                            0, winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)) as k:
            if int(winreg.QueryValueEx(k, "Installed")[0]) == 1:
                return True
    except OSError:
        pass
    sistema = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    return (sistema / "vcruntime140_1.dll").is_file() and (sistema / "msvcp140.dll").is_file()


def abrir_instalador(janela, perguntar: bool = True) -> bool:
    """Abre o instalador numa janela própria (ele mostra o andamento e pede para fechar no fim).
    O programa não precisa ser reiniciado: o menu passa a funcionar quando o ambiente existir."""
    arq = instalador()
    if arq is None:
        QMessageBox.warning(janela, "Instalar a segmentação",
                            "Não achei o instalar_segmentacao junto do programa. Reinstale o Ipê.")
        return False
    if perguntar:
        ja = TS.instalado(None)
        texto = ("A segmentação já está instalada neste computador. Rodar o instalador de novo atualiza o "
                 "TotalSegmentator e confere os modelos." if ja else
                 "A segmentação de órgãos usa o TotalSegmentator, que é instalado uma vez, à parte do "
                 "programa: PyTorch (só CPU), TotalSegmentator e os modelos dos órgãos abdominais.\n\n"
                 "Precisa de internet e de uns 5 GB livres; leva de 10 a 30 minutos. Pode continuar "
                 "usando o programa enquanto instala.")
        if not tem_visual_cpp():
            texto += "\n\n" + (f"Falta neste computador o Microsoft Visual C++ Redistributable (x64), que o PyTorch "
                                 f"precisa. O instalador tenta instalá-lo sozinho; se preferir, instale antes:\n"
                                 f"{URL_VCREDIST}")
        if QMessageBox.question(janela, "Instalar a segmentação", texto + "\n\nAbrir o instalador agora?") \
                != QMessageBox.Yes:
            return False
    from ipe.core import i18n
    from ipe.core.runtime import ambiente_do_sistema
    from ipe.ui import instalador_janela as IJ
    idioma = i18n.current()
    os.environ["IPE_LANG"] = idioma                    # 0.100.13: o instalador fala o idioma do Ipê
    env = ambiente_do_sistema()
    env["IPE_LANG"] = idioma
    cmd = ["cmd", "/c", str(arq)] if sys.platform == "win32" else ["bash", str(arq)]

    def conferir():
        ok = TS.instalado(None)
        return ok, ("" if ok else "o ambiente da segmentação não foi criado")
    # 0.100.27: a instalação roda dentro de uma janela do Ipê, com o andamento, os erros e o veredito no fim
    IJ.abrir("segmentacao", "Instalar a segmentação (TotalSegmentator)", cmd, env, conferir, janela)
    return True


def abrir_instalador_extras(janela, modelos=(), settings=None, perguntar: bool = True, texto: str = "") -> bool:
    """0.99.83: MedSAM2, autoPET e BraTS — numa janela de console própria, com o Python da segmentação."""
    from ipe.ai import extras as EX
    cmd = EX.comando_do_instalador(modelos, settings)
    if cmd is None:
        if QMessageBox.question(janela, "Modelos extras",
                                "Os modelos extras rodam no ambiente da segmentação, que ainda não está instalado "
                                "neste computador.\n\nInstalar a segmentação primeiro?") == QMessageBox.Yes:
            abrir_instalador(janela, perguntar=False)
        return False
    if perguntar:
        texto = texto or ("Instala no ambiente da segmentação (uma vez, com internet):\n\n"
                 "• MedSAM2 — segmentar qualquer lesão por uma caixa (156 MB);\n"
                 "• autoPET — lesões no PET-FDG, para o volume metabólico (MTV) e a TLG (o modelo do Zenodo);\n"
                 "• BraTS — glioma na RM: captante, necrose e edema (19 MB);\n"
                 "• FLAMeS — lesões de substância branca no FLAIR: número, volume e regiões (2,4 GB);\n"
                 "• Medula — TotalSpineSeg num ambiente próprio: medula, canal e níveis da coluna (cerca de 3 GB).\n\n"
                 "Agora:\n" + EX.texto_prontidao(settings) + "\n\nAbrir o instalador?")
        if QMessageBox.question(janela, "Modelos extras", texto) != QMessageBox.Yes:
            return False
    from ipe.core.runtime import ambiente_do_sistema
    env = ambiente_do_sistema()
    env["IPE_PESOS"] = str(EX.pasta_pesos())
    env["PYTHONIOENCODING"] = "utf-8"
    for k in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(k, None)
    from ipe.ui import instalador_janela as IJ
    pedidos = [m for m in modelos if m in EX.TODOS] or list(EX.MODELOS)         # os de pesquisa: só pelo nome

    def conferir():
        faltas = [f"{EX.NOMES[m]}: {EX.prontidao(m, settings).falta}" for m in pedidos
                  if not EX.prontidao(m, settings).pronto]
        return (not faltas), "; ".join(faltas)
    IJ.abrir("extras", "Instalar os modelos extras de IA", [*cmd, "--sem-pausa"], env, conferir, janela)
    return True


class Segmentacao(QObject):
    """`terminou(saida, mensagem)`: saida = dict de `totalseg_saida.gravar` ou None (falhou/cancelou)."""
    terminou = Signal(object, str)

    def __init__(self, janela, repo, settings, storage_root, study_uid: str, series_uid: str,
                 cache=None, simular: bool = False, tipo: str = "abdome"):
        # 0.99.34, relato dele: *"fechei o exame e quando abri novamente já se passaram 30 minutos e a
        # segmentação ainda não acabou. não consigo cancelar"*. A segmentação era filha da aba do exame:
        # fechar o exame apagava ela e o processo, mas a tarefa ficava "rodando" e o exame "ocupado", e o
        # Cancelar chamava um objeto que já não existia. Agora ela pertence ao programa: continua rodando
        # com o exame fechado e grava o resultado no exame do mesmo jeito.
        super().__init__(QApplication.instance() or janela)
        if cache is None:
            from ipe.imaging.series import FrameCache
            cache = FrameCache(256)
        self._janela, self.repo, self.storage = janela, repo, storage_root
        self._study_uid = study_uid
        self.nota_estacoes = ""
        if tipo == "coluna":
            series_uid = self._emendar_estacoes(repo, settings, storage_root, study_uid, series_uid, cache)
        self.trabalho = TS.Trabalho(repo, cache, settings, study_uid, series_uid, simular=simular)
        self.tipo = tipo                         # "abdome" (órgãos) | "coluna" (níveis, 0.99.2)
        if tipo == "coluna":
            from ipe.ai import coluna as COL
            self.trabalho.tarefas_proprias = COL.tarefas
            self.trabalho.min_cortes = COL.MIN_CORTES
        if tipo == "cefalometria":
            from ipe.ai import cefalometria as CF
            self.trabalho.tarefas_proprias = CF.tarefas
            self.trabalho.min_cortes = CF.MIN_CORTES
            self.trabalho.modalidades = ("CT",)
            self.trabalho.motivo_modalidade = "A cefalometria automática é só para TC."
        if tipo == "linfonodos":
            from ipe.ai import linfonodos as LN
            self.trabalho.tarefas_proprias = LN.tarefas
            self.trabalho.min_cortes = LN.MIN_CORTES
            self.trabalho.modalidades = ("CT",)
            self.trabalho.motivo_modalidade = "O mapa dos níveis linfonodais é feito na TC."
        if tipo == "neuro":
            from ipe.ai import neuro as N
            self.trabalho.tarefas_proprias = N.tarefas
            self.trabalho.min_cortes = N.MIN_CORTES
            self.trabalho.modalidades = ("MR", "CT")
            self.trabalho.motivo_modalidade = "Os índices do crânio são para RM ou TC."
        if tipo == "medsam2":                     # 0.99.83: a caixa vem da tela (viewer_tab.caixa_ia)
            from ipe.ai import medsam2 as MS
            self.trabalho.min_cortes = 1
            self.trabalho.modalidades = MS.MODALIDADES
            self.trabalho.motivo_modalidade = "O MedSAM2 segmenta TC, RM e PET."
        from ipe.ai import ferramentas as FE
        self._generica = FE.modulo(tipo)          # 0.99.46: as IAs do contrato comum (nódulos…)
        if self._generica is not None:
            FE.preparar_trabalho(self.trabalho, self._generica)
        self.titulo = self._generica.TITULO if self._generica is not None else {
                       "coluna": "Identificar vértebras e discos",
                       "cefalometria": "Cefalometria automática",
                       "neuro": "Índices do crânio (IA)",
                       "linfonodos": "Níveis linfonodais (IA)",
                       "medsam2": "Segmentar pela caixa (MedSAM2)"}.get(tipo, "Segmentar órgãos")
        self.proc: QProcess | None = None
        self._dlg: QProgressDialog | None = None
        self.etapa = "preparando"
        self.fase = "principal"                  # "conferencia": a segunda sagital da coluna (0.99.5)
        self._primeira: dict | None = None
        self._pend_coluna: dict | None = None   # 0.99.23: a principal esperando a série com a C2
        self.inicio = 0.0
        self.cancelado = False
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._atualizar)
        self._timer.timeout.connect(self._anotar_filhos)
        self._filhos: set[int] = set()

    # ------------------------------------------------------------ janela e progresso (podem sumir)
    @property
    def janela(self):
        """A janela de onde veio o pedido; se ela fechou, a janela ativa do programa (ou nenhuma)."""
        if _valido(self._janela):
            return self._janela
        return QApplication.activeWindow()

    def janela_viva(self) -> bool:
        return _valido(self._janela)

    @property
    def dlg(self):
        return self._dlg if _valido(self._dlg) else None

    @dlg.setter
    def dlg(self, valor) -> None:
        self._dlg = valor

    # ------------------------------------------------------------ começo
    def iniciar(self) -> bool:
        # 0.100.100: no Ipê cliente, a IA roda no servidor (padrão) ou aqui, conforme a preferência e o perfil
        if not self.trabalho.simular and self.tipo != "medsam2":
            from ipe.ai import onde as OND
            onde, aviso = OND.decidir(self.repo, self.trabalho.settings)
            if onde == OND.SERVIDOR:
                return self._no_servidor(aviso)
        if not self.trabalho.simular and not TS.instalado(self.trabalho.settings):
            if QMessageBox.question(
                    self.janela, self.titulo,
                    "A segmentação ainda não está instalada neste computador. Ela é baixada uma vez "
                    "(uns 5 GB, de 10 a 30 minutos) e fica pronta para sempre.\n\nInstalar agora?") \
                    == QMessageBox.Yes:
                abrir_instalador(self.janela, perguntar=False)
            return False
        if ocupado() and not getattr(self, "_saindo_da_fila", False):
            # 0.100.101: já há uma IA rodando — esta entra na fila e começa sozinha quando a outra terminar
            return self._para_a_fila()
        extra = "medsam2" if self.tipo == "medsam2" else getattr(self._generica, "MODELO_EXTRA", "")
        if extra and not self.trabalho.simular:          # 0.99.83: MedSAM2, autoPET, BraTS
            from ipe.ai import extras as EX
            if EX.e_pesquisa(extra) and (not EX.licenca_aceita(self.trabalho.settings, extra)
                                         or not EX.prontidao(extra, self.trabalho.settings).pronto):
                # 0.100.79: modelo de pesquisa — a licença e a instalação à parte vêm antes
                texto = (EX.motivo(extra, self.trabalho.settings) or
                         f"{EX.NOMES[extra]}: falta aceitar a licença deste modelo de pesquisa.")
                if QMessageBox.question(self.janela, self.titulo, texto + "\n\nVer a licença e instalar agora?") \
                        == QMessageBox.Yes:
                    from ipe.ui.licenca_pesquisa import instalar_pesquisa
                    instalar_pesquisa(self.janela, extra, self.trabalho.settings)
                return False
            if not EX.prontidao(extra, self.trabalho.settings).pronto:
                if QMessageBox.question(self.janela, self.titulo, EX.motivo(extra, self.trabalho.settings) +
                                        "\n\nAbrir o instalador agora?") == QMessageBox.Yes:
                    abrir_instalador_extras(self.janela, (extra,), self.trabalho.settings, perguntar=False)
                return False
        _rodando.append(self)
        TS.EM_CURSO.add(self.trabalho.study_uid)
        from ipe.ai import tarefas as TA                   # 0.99.32: aparece em "Tarefas de IA"
        try:
            info = self.repo.study_info(self.trabalho.study_uid) or {}
        except Exception:  # noqa: BLE001
            info = {}
        if getattr(self, "tarefa", None) is not None:        # saiu da fila: a mesma tarefa segue
            TA.REGISTRO.mudar(self.tarefa, TA.PREPARANDO, etapa="")
            TA.REGISTRO.ao_cancelar(self.tarefa, self.cancelar)
        else:
            self.tarefa = TA.REGISTRO.nova(self.titulo, self.trabalho.study_uid,
                                           f"{info.get('patient_name', '')} {info.get('description', '')}".strip(),
                                           "manual", TA.PREPARANDO, cancelar=self.cancelar).id
        eu = self
        TA.REGISTRO.ao_liberar(self.tarefa, lambda: _liberar(eu))
        self.dlg = QProgressDialog("Montando o volume da série…", "Cancelar", 0, 0, self.janela)
        self.dlg.setWindowTitle(self.titulo)
        self.dlg.setWindowModality(Qt.NonModal)          # dá para continuar lendo enquanto roda
        self.dlg.setMinimumDuration(0)
        self.dlg.setMinimumWidth(460)
        self.dlg.canceled.connect(self.cancelar)
        self.dlg.show()
        QApplication.processEvents()
        return self._lancar()

    # ------------------------------------------------------------ fila local (0.100.101)
    def _para_a_fila(self) -> bool:
        """Pedido dele: *"tentei rodar uma ia, mas fui bloqueado pois já tinha uma rodando. não quero que isso
        aconteça. avise que já tem uma e coloque na fila"*."""
        from ipe.ai import tarefas as TA
        try:
            info = self.repo.study_info(self.trabalho.study_uid) or {}
        except Exception:  # noqa: BLE001
            info = {}
        eu = self

        def tirar_da_fila():
            if eu in _fila:
                _fila.remove(eu)
            TA.REGISTRO.mudar(eu.tarefa, TA.CANCELADO, etapa="", mensagem="tirada da fila")
        self.tarefa = TA.REGISTRO.nova(self.titulo, self.trabalho.study_uid,
                                       f"{info.get('patient_name', '')} {info.get('description', '')}".strip(),
                                       "manual", TA.FILA, cancelar=tirar_da_fila).id
        _fila.append(self)
        n = len(_fila)
        TA.REGISTRO.mudar(self.tarefa, etapa=f"na fila ({n}º)")
        _vigiar_fila()
        texto = (f"Já há uma IA rodando. “{self.titulo}” entrou na fila ({n}º) e começa sozinha quando a outra "
                 "terminar. Para acompanhar ou tirar da fila: Aplicações ▸ Tarefas de IA… (também no menu Exibir).")
        sinal = getattr(self.janela, "status_message", None) if self.janela_viva() else None
        if sinal is not None:
            try:
                sinal.emit(texto)
            except RuntimeError:
                pass
        if self.janela_viva():
            caixa = QMessageBox(QMessageBox.Information, self.titulo, texto, QMessageBox.Ok, self.janela)
            caixa.setWindowModality(Qt.NonModal)              # aviso, não bloqueia
            caixa.setAttribute(Qt.WA_DeleteOnClose)
            caixa.show()
        return True

    def _sair_da_fila(self) -> None:
        self._saindo_da_fila = True
        try:
            if not self.iniciar():
                from ipe.ai import tarefas as TA
                TA.REGISTRO.mudar(self.tarefa, TA.ERRO, etapa="", mensagem="não começou ao sair da fila")
        except Exception as e:  # noqa: BLE001
            log.exception("começar a IA que estava na fila")
            from ipe.ai import tarefas as TA
            TA.REGISTRO.mudar(self.tarefa, TA.ERRO, etapa="", mensagem=str(e))
        finally:
            self._saindo_da_fila = False

    # ------------------------------------------------------------ no servidor central (Ipê cliente, 0.100.100)
    def _no_servidor(self, aviso: str = "") -> bool:
        from ipe.ai import tarefas as TA
        uid = self.trabalho.study_uid
        try:
            r = self.repo.client.rpc("ia_pedir", {"study": uid, "tipo": self.tipo, "serie": self.trabalho.series_uid})
        except Exception as e:  # noqa: BLE001
            QMessageBox.information(self.janela, self.titulo, f"O servidor central não aceitou o pedido: {e}")
            return False
        self._tid_servidor = int((r or {}).get("tarefa") or 0)
        try:
            info = self.repo.study_info(uid) or {}
        except Exception:  # noqa: BLE001
            info = {}
        repo, tid = self.repo, self._tid_servidor

        def cancelar_no_servidor():
            try:
                repo.client.rpc("ia_cancelar", {"id": tid})
            except Exception:  # noqa: BLE001
                log.warning("cancelar a IA no servidor", exc_info=True)
        self.tarefa = TA.REGISTRO.nova(self.titulo + " (no servidor)", uid,
                                       f"{info.get('patient_name', '')} {info.get('description', '')}".strip(),
                                       "manual · servidor", TA.FILA, cancelar=cancelar_no_servidor).id
        texto = "Rodando no servidor central…" + (f"\n({aviso})" if aviso else "")
        self.dlg = QProgressDialog(texto, "Cancelar", 0, 0, self.janela)
        self.dlg.setWindowTitle(self.titulo)
        self.dlg.setWindowModality(Qt.NonModal)
        self.dlg.setMinimumDuration(0)
        self.dlg.setMinimumWidth(460)
        self.dlg.canceled.connect(cancelar_no_servidor)
        self.dlg.show()
        self._aviso_servidor = aviso
        self._baixando = None
        self._timer_servidor = QTimer(self)
        self._timer_servidor.setInterval(2000)
        self._timer_servidor.timeout.connect(self._acompanhar_servidor)
        self._timer_servidor.start()
        _rodando_servidor.append(self)
        return True

    def _acompanhar_servidor(self) -> None:
        from ipe.ai import tarefas as TA
        uid = self.trabalho.study_uid
        if self._baixando is not None:                  # a IA terminou: trazendo as séries novas para o cache
            if self._baixando[0].is_alive():
                return
            self._fim_servidor(True, self._msg_servidor)
            return
        try:
            lista = self.repo.client.rpc("ia_tarefas", {"study": uid}).get("tarefas") or []
        except Exception as e:  # noqa: BLE001
            if self.dlg is not None:
                self._rotulo_dlg(f"Sem resposta do servidor: {e}")
            return
        t = next((x for x in lista if int(x.get("id") or 0) == self._tid_servidor), None)
        if t is None:
            return
        if t.get("ativa"):
            TA.REGISTRO.mudar(self.tarefa, TA.RODANDO, etapa=t.get("etapa") or t.get("rotulo") or "")
            if self.dlg is not None:
                self._rotulo_dlg("No servidor central: " + (t.get("etapa") or t.get("rotulo") or "") +
                                      (f"\n({self._aviso_servidor})" if self._aviso_servidor else ""))
            return
        if t.get("estado") != TA.PRONTO:
            self._fim_servidor(False, t.get("mensagem") or t.get("rotulo") or "A IA não terminou no servidor.")
            return
        self._msg_servidor = t.get("mensagem") or "Pronto."
        TA.REGISTRO.mudar(self.tarefa, TA.GRAVANDO, etapa="trazendo o resultado do servidor")
        if self.dlg is not None:
            self._rotulo_dlg("Pronto no servidor: trazendo o resultado…")
        try:
            self._baixando = self.repo.baixar_em_segundo_plano(uid)
        except Exception:  # noqa: BLE001
            log.exception("trazer o resultado da IA do servidor")
            self._fim_servidor(True, self._msg_servidor)

    def _fim_servidor(self, ok: bool, msg: str) -> None:
        from ipe.ai.texto_tabela import M                       # 0.100.185: no idioma do programa
        msg = M(msg)
        from ipe.ai import tarefas as TA
        self._timer_servidor.stop()
        if self in _rodando_servidor:
            _rodando_servidor.remove(self)
        if self.dlg is not None:
            self.dlg.blockSignals(True)
            self.dlg.close()
            self.dlg = None
        TA.REGISTRO.mudar(self.tarefa, TA.PRONTO if ok else TA.ERRO, etapa="", mensagem=msg)
        if not self.janela_viva():
            return
        j = self.janela
        if ok:
            vistos = getattr(j, "_overlay_studies", None)
            if isinstance(vistos, set):                 # as SEG novas do exame entram nas sobreposições
                vistos.discard(self.trabalho.study_uid)
            for nome in ("recarregar_series", "carregar_overlays", "achados_mudaram"):
                fn = getattr(j, nome, None)
                if fn is not None:
                    try:
                        fn()
                    except Exception:  # noqa: BLE001
                        log.debug("atualizar a aba depois da IA no servidor: %s", nome, exc_info=True)
        sinal = getattr(j, "status_message", None)
        if sinal is not None:
            sinal.emit(f"{self.titulo} (servidor): {msg.splitlines()[0] if msg else ''}")
        QMessageBox.information(j, self.titulo, ("Feito no servidor central.\n\n" if ok else "") + (msg or ""))

    def _lancar(self) -> bool:
        """Monta o volume do trabalho atual e inicia o processo (a segunda sagital usa o mesmo caminho)."""
        try:
            self.trabalho.preparar(progresso=self._progresso_volume)
            prog, args, env = self.trabalho.comando()
        except Exception as e:  # noqa: BLE001
            if self.fase == "ancora":                 # sem a âncora: segue com a principal
                log.warning("preparar a série âncora da coluna: %s", e)
                self._sem_ancora(f"não deu para montar a série com a C2 ({e})")
                return True
            if self.fase == "conferencia":            # a primeira já está gravada: segue com ela
                log.warning("preparar a segunda sagital: %s", e)
                self._primeira["notas"].append(f"Não deu para conferir na segunda sagital ({e}): as medidas "
                                               "são de uma sequência só.")
                return False
            if not isinstance(e, TS.Falhou):
                log.exception("preparar a segmentação")
            self._fim(None, str(e) if isinstance(e, TS.Falhou) else f"Não deu para preparar a segmentação: {e}")
            return False
        self.proc = QProcess(self)
        q = QProcessEnvironment()
        for k, v in env.items():
            q.insert(k, v)
        self.proc.setProcessEnvironment(q)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._ler_saida)
        self.proc.finished.connect(self._processo_terminou)
        self.proc.errorOccurred.connect(self._erro_processo)
        self.inicio = time.monotonic()
        self.etapa = "iniciando o TotalSegmentator"
        self._timer.start()
        self._atualizar()
        self._vigia = None
        self.proc.started.connect(self._limitar)           # 0.100.187: CPU e memória (Configurações ▸ Desempenho)
        self.proc.start(prog, args)
        from ipe.ai import tarefas as TA
        TA.REGISTRO.mudar(getattr(self, "tarefa", None), TA.RODANDO, etapa=self.etapa)
        return True

    def _limitar(self) -> None:
        from ipe.core import recursos as RC
        proc = self.proc if _valido(self.proc) else None
        if proc is None:
            return
        pid = int(proc.processId() or 0)
        RC.limitar_processo(pid)
        self._vigia = RC.Vigia(pid).comecar()

    def _parar_vigia(self) -> bool:
        """Para a vigia; True se ela parou a IA por memória."""
        v = getattr(self, "_vigia", None)
        self._vigia = None
        if v is None:
            return False
        v.parar()
        return v.estourou

    def _progresso_volume(self, feitos: int, total: int) -> bool:
        if self.dlg is not None:
            self._rotulo_dlg(f"Montando o volume da série… {feitos}/{total}")
            QApplication.processEvents()
        return not self.cancelado

    # ------------------------------------------------------------ andamento
    def _ler_saida(self) -> None:
        dados = bytes(self.proc.readAllStandardOutput()).decode("utf-8", errors="replace")
        for linha in dados.splitlines():
            linha = linha.strip()
            if linha.startswith("ETAPA "):
                self.etapa = linha[6:]
                from ipe.ai import tarefas as TA
                TA.REGISTRO.mudar(getattr(self, "tarefa", None), etapa=self.etapa)
            elif linha:
                log.debug("TotalSegmentator: %s", linha)
        self._atualizar()

    def _rotulo_dlg(self, texto: str) -> None:
        """0.100.186: o texto do andamento no idioma do programa (as etapas nascem em português)."""
        from ipe.ai.texto_tabela import M
        if self.dlg is not None:
            self.dlg.setLabelText("\n".join(M(x) for x in str(texto).split("\n")))

    def _atualizar(self) -> None:
        if self.dlg is None:
            return
        s = int(time.monotonic() - self.inicio) if self.inicio else 0
        fase = {"conferencia": "Conferindo na segunda sagital — ",
                "ancora": "Contando a partir de C2 na outra série — "}.get(self.fase, "Segmentando: ")
        from ipe.core.i18n import tr
        self._rotulo_dlg(f"{tr(fase.strip(' —:'))}{fase[len(fase.rstrip(' —:')):]}{tr(self.etapa)}\n"
                         f"{s // 60}:{s % 60:02d} — " + tr("em CPU leva alguns minutos; dá para continuar trabalhando."))

    def cancelar(self) -> None:
        self.cancelado = True
        self.trabalho.cancelado = True
        proc = self.proc if _valido(self.proc) else None
        if proc is not None and proc.state() != QProcess.NotRunning:
            proc.kill()                             # _processo_terminou fecha a tarefa como cancelada
        elif proc is None and self.inicio:
            # o processo já não existe e ninguém vai avisar o fim: fecha aqui
            self._fim(None, "Segmentação cancelada.")
        # (ainda montando o volume: o progresso devolve False e o _lancar fecha)

    def _erro_processo(self, err) -> None:
        if err == QProcess.FailedToStart and self.fase == "ancora":
            self._sem_ancora("não consegui iniciar a contagem na série com a C2")
            return
        if err == QProcess.FailedToStart and self.fase == "conferencia":
            self.fase = "principal"
            self._primeira["notas"].append("Não consegui iniciar a conferência na segunda sagital: as medidas "
                                           "são de uma sequência só.")
            self._fechar_coluna()
            return
        if err == QProcess.FailedToStart:
            self._fim(None, "Não consegui iniciar o Python da segmentação. Rode de novo o "
                            "instalar_segmentacao.bat.")

    # ------------------------------------------------------------ fim
    def _anotar_filhos(self) -> None:
        """0.100.85: guarda os processos que o trabalhador abriu (o TotalSegmentator abre um gerenciador do
        multiprocessing). Se o trabalhador cai — por falta de memória, por exemplo —, eles ficavam órfãos, presos
        segurando uns 2 GB cada, e a próxima IA caía também."""
        proc = getattr(self, "proc", None)
        if proc is None or proc.state() == QProcess.NotRunning:
            return
        try:
            import psutil
            pai = psutil.Process(int(proc.processId()))
            self._filhos.update(c.pid for c in pai.children(recursive=True))
        except Exception:  # noqa: BLE001 - sem psutil ou o processo já acabou: nada a anotar
            pass

    def _encerrar_filhos(self) -> int:
        """Encerra os filhos do trabalhador que sobraram depois que ele terminou."""
        from ipe.ai.totalseg import encerrar_processos
        n = encerrar_processos(self._filhos)
        self._filhos.clear()
        if n:
            log.warning("TotalSegmentator: %d processo(s) filho(s) do trabalhador encerrado(s) depois do fim", n)
        return n

    def _processo_terminou(self, *_a) -> None:
        self._encerrar_filhos()
        if self._parar_vigia():
            from ipe.core import recursos as RC
            self.fase = "principal"
            self._fim(None, RC.mensagem_estouro())
            return
        if self.fase == "ancora":
            self._fim_ancora()
            return
        if self.fase == "conferencia":
            self._fim_conferencia()
            return
        if self.cancelado:
            self._fim(None, "Segmentação cancelada.")
            return
        if self.dlg is not None:
            self._rotulo_dlg("Gravando as máscaras e a tabela no exame…")
            QApplication.processEvents()
        try:
            if self.tipo == "coluna":
                self._fim_coluna()
                return
            if self.tipo == "cefalometria":
                self._fim_cefalometria()
                return
            if self.tipo == "neuro":
                self._fim_neuro()
                return
            if self.tipo == "linfonodos":
                self._fim_linfonodos()
                return
            if self.tipo == "medsam2":
                rotulos, versao, segundos = self.trabalho.ler_rotulos()
                lab = rotulos.get("medsam2", (None, {}))[0]
                saida = {"medsam2": lab, "vol": self.trabalho.vol, "versao": versao, "series_uid":
                         self.trabalho.series_uid}
                n = int((lab > 0).sum()) if lab is not None else 0
                self._fim(saida, __import__('ipe.core.i18n', fromlist=['tr']).tr("MedSAM2 pronto em {:.0f} s: ").format(segundos) +
                          (__import__('ipe.core.i18n', fromlist=['tr']).tr("máscara com {} voxels.").format(n) if n else __import__('ipe.core.i18n', fromlist=['tr']).tr("nada achado dentro da caixa.")))
                return
            if self._generica is not None:
                self._fim_generica()
                return
            from ipe.ai import totalseg_saida as SAIDA
            res = self.trabalho.ler()
            saida = SAIDA.gravar(self.trabalho, res, self.repo.db, self.storage)
            minutos = (time.monotonic() - self.inicio) / 60
            saida["resultado"] = res
            msg = (f"Segmentação pronta em {minutos:.1f} min: {SAIDA.resumo(res)}. As máscaras e a tabela "
                   "estão no exame (séries “· TotalSegmentator”, só neste computador).")
            self._fim(saida, msg)
        except TS.Falhou as e:
            self._fim(None, str(e))
        except Exception as e:  # noqa: BLE001
            log.exception("ler/gravar a segmentação")
            self._fim(None, f"A segmentação terminou, mas não deu para gravar: {e}")

    def _fim_cefalometria(self) -> None:
        from ipe.ai import cefalometria as CF
        from ipe.ai import cefalometria_saida as CS
        rotulos, versao, _s = self.trabalho.ler_rotulos()
        res = CF.calcular(self.trabalho.vol, rotulos, self.trabalho.settings)
        saida = CS.gravar(self.trabalho, res, versao, self.repo.db, self.storage, repo=self.repo,
                          settings=self.trabalho.settings)
        saida["cefalometria"] = res
        saida["series_uid"] = self.trabalho.series_uid
        minutos = (time.monotonic() - self.inicio) / 60
        msg = (f"Cefalometria pronta em {minutos:.1f} min: {CF.resumo(res)}. As estruturas e a imagem de "
               f"conferência estão no exame (séries “{CF.DESC_SEG}” e “{CF.DESC_IMAGEM}”). Confira cada "
               "número na janela da cefalometria antes de mandar para o laudo.")
        if res.avisos:
            msg += "\n\nConfira: " + "; ".join(res.avisos) + "."
        self._fim(saida, msg)

    def _fim_neuro(self) -> None:
        from ipe.ai import neuro as N
        from ipe.ai import neuro_saida as NS
        res = N.calcular_do_trabalho(self.trabalho, self.trabalho.settings)
        versao = getattr(self.trabalho, "versao", "")
        saida = NS.gravar(self.trabalho, res, versao, self.repo.db, self.storage, repo=self.repo,
                          settings=self.trabalho.settings)
        saida["neuro"] = res
        minutos = (time.monotonic() - self.inicio) / 60
        msg = (f"Índices do crânio prontos em {minutos:.1f} min: {N.resumo(res)}. As estruturas e a imagem de "
               f"conferência estão no exame (séries “{N.DESC_SEG}” e “{N.DESC_IMAGEM}”). Confira cada número na "
               "janela dos índices antes de mandar para o laudo.")
        if res.avisos:
            msg += "\n\nConfira: " + "; ".join(res.avisos) + "."
        self._fim(saida, msg)

    def _fim_generica(self) -> None:
        from ipe.ai import ferramentas as FE
        mod = self._generica
        res, versao = FE.rodar_conta(self.trabalho, mod, self.trabalho.settings)
        saida = FE.gravar(self.trabalho, mod, res, versao, self.repo.db, self.storage, self.repo,
                          self.trabalho.settings)
        self._fim(saida, mod.mensagem(res, (time.monotonic() - self.inicio) / 60))

    def _fim_linfonodos(self) -> None:
        from ipe.ai import linfonodos as LN
        rotulos, versao, _s = self.trabalho.ler_rotulos()
        m = LN.marcos(self.trabalho.vol, rotulos)
        vols = LN.mapa(m, self.trabalho.vol)
        saida = LN.gravar(self.trabalho, m, rotulos, versao, self.repo.db, self.storage, repo=self.repo,
                          volumes=vols)
        saida["linfonodos"] = m
        saida["mapa"] = LN.objeto(m, self.trabalho.study_uid, volumes=vols)
        minutos = (time.monotonic() - self.inicio) / 60
        msg = (f"Mapa dos níveis linfonodais pronto em {minutos:.1f} min ({LN.resumo(m)}). Os rótulos dos "
               "níveis aparecem em qualquer plano; segmente um linfonodo com a ferramenta Segmentar e o nível "
               "vem junto.")
        if m.avisos:
            msg += "\n\nConfira: " + "; ".join(m.avisos) + "."
        self._fim(saida, msg)

    def _emendar_estacoes(self, repo, settings, storage_root, study_uid, series_uid, cache) -> str:
        """0.100.187: coluna em estações (cervical, torácica, lombar) → uma série emendada, e a IA roda nela."""
        from ipe.ai import coluna as COL
        try:
            uids = COL.estacoes(repo, study_uid, series_uid, settings)
            if len(uids) < 2:
                return series_uid
            descs = [(repo.series_meta(u) or {}).get("description", "") or "?" for u in uids]
            novo = COL.emendar_estacoes(repo, storage_root, study_uid, uids, cache)
            self.nota_estacoes = (f"A coluna estava em {len(uids)} estações ({', '.join(descs)}): emendei numa série "
                                  f"só (série 940, “Coluna emendada”) e contei nela.")
            return novo
        except Exception as e:  # noqa: BLE001
            log.exception("emendar as estações da coluna")
            self.nota_estacoes = f"Não deu para emendar as estações da coluna ({e}): contei só na série escolhida."
            return series_uid

    def _fim_coluna(self) -> None:
        from ipe.ai import coluna as COL
        rotulos, versao, _s = self.trabalho.ler_rotulos()
        niveis = COL.nomear(self.trabalho.vol, rotulos)
        if not niveis.itens:
            raise TS.Falhou("O TotalSegmentator não achou vértebras nesta série.")
        if niveis.numeracao.ancora == "modelo":
            # 0.99.23: sem C2 nem a última costela nesta série — outra do exame que pegue da C2 até aqui
            outra = COL.serie_ancora(self.repo, self.trabalho.study_uid, self.trabalho.series_uid,
                                     self.trabalho.settings)
            if outra:
                principal = self.trabalho
                self._pend_coluna = {"trabalho": principal, "rotulos": rotulos, "versao": versao,
                                     "niveis": niveis,
                                     "desc": (self.repo.series_meta(outra) or {}).get("description", "")}
                self.trabalho = TS.Trabalho(self.repo, principal.cache, principal.settings, principal.study_uid,
                                            outra, simular=principal.simular)
                self.trabalho.tarefas_proprias = COL.tarefas_ancora
                self.trabalho.min_cortes = COL.MIN_CORTES
                self.fase, self.etapa = "ancora", "montando o volume"
                if self.dlg is not None:
                    self._rotulo_dlg("Contando a partir de C2 na outra série: montando o volume…")
                    QApplication.processEvents()
                if self._lancar():
                    return
                self._restaurar_principal()
                niveis = self._pend_coluna["niveis"]
        self._seguir_coluna(niveis, versao)

    def _restaurar_principal(self) -> None:
        anc = self.trabalho
        if self._pend_coluna and anc is not self._pend_coluna["trabalho"]:
            anc.limpar()
            self.trabalho = self._pend_coluna["trabalho"]
        self.fase = "principal"

    def _sem_ancora(self, motivo: str) -> None:
        pend = self._pend_coluna
        self._restaurar_principal()
        pend["niveis"].numeracao.evidencias.append(f"não contei pela C2: {motivo}")
        self._seguir_coluna(pend["niveis"], pend["versao"])

    def _fim_ancora(self) -> None:
        from ipe.ai import coluna as COL
        pend = self._pend_coluna
        if self.cancelado:
            self.cancelado = False
            self._sem_ancora("a contagem na série com a C2 foi cancelada")
            return
        try:
            r2, _v2, _s2 = self.trabalho.ler_rotulos()
            anc = COL.nomear(self.trabalho.vol, r2)
            vol_principal = pend["trabalho"].vol
            niveis = COL.com_ancora(vol_principal, pend["rotulos"], pend["niveis"], anc, pend["desc"])
        except Exception as e:  # noqa: BLE001
            log.exception("contagem pela série âncora")
            self._sem_ancora(f"a contagem na outra série falhou ({e})")
            return
        self._restaurar_principal()
        self._seguir_coluna(niveis, pend["versao"])

    def _seguir_coluna(self, niveis, versao) -> None:
        try:
            self._seguir_coluna_(niveis, versao)
        except Exception as e:  # noqa: BLE001
            if not isinstance(e, TS.Falhou):
                log.exception("gravar a coluna")
            self._fim(None, str(e) if isinstance(e, TS.Falhou) else f"Não deu para gravar a coluna: {e}")

    def _seguir_coluna_(self, niveis, versao) -> None:
        from ipe.ai import coluna as COL
        COL.conferir_anteriores(self.repo, self.trabalho.study_uid, niveis)
        saida = COL.gravar(self.trabalho, niveis, versao, self.repo.db, self.storage, repo=self.repo)
        saida["niveis"] = niveis
        minutos = (time.monotonic() - self.inicio) / 60
        discos, vert = niveis.nomes("disco"), niveis.nomes("vertebra")
        msg = (f"Níveis identificados em {minutos:.1f} min: {vert[0]} a {vert[-1]}"
               + (f", {len(discos)} discos ({discos[0]} a {discos[-1]})" if discos else ", nenhum disco")
               + f". Numeração: {COL.ANCORAS.get(niveis.numeracao.ancora, '')}."
               + " Os nomes aparecem em qualquer série e plano do exame; para corrigir a contagem ou marcar "
                 "uma vértebra de transição, botão direito ▸ Numeração da coluna.")
        frase = COL.frase_do_laudo(niveis.numeracao)
        if niveis.numeracao.tipo_lombossacral or niveis.numeracao.toracolombar:
            msg += f"\n\n{frase}"
        self._primeira = {"saida": saida, "msg": msg, "notas": [getattr(self, "nota_estacoes", "")],
                          "avisos": ("Confira: " + "; ".join(niveis.avisos) + ".") if niveis.avisos else ""}
        medir = COL.config(self.trabalho.settings, COL.CHAVE_MEDIR) and saida.get("seg_path")
        modalidade = getattr(self.trabalho, "modalidade", "") or self._modalidade()
        if medir and COL.quer_conferencia(self.trabalho.settings, modalidade):
            outra = COL.segunda_serie(self.repo, self.trabalho.study_uid, self.trabalho.series_uid,
                                      self.trabalho.settings)
            if outra:
                # 0.99.5: a mesma conta na outra sagital; as tabelas só saem depois, com as duas
                anterior = self.trabalho
                anterior.limpar()
                self.trabalho = TS.Trabalho(self.repo, anterior.cache, anterior.settings, anterior.study_uid,
                                            outra, simular=anterior.simular)
                for k in ("tarefas_proprias", "min_cortes"):
                    setattr(self.trabalho, k, getattr(anterior, k))
                self.fase, self.etapa = "conferencia", "montando o volume"
                if self.dlg is not None:
                    self._rotulo_dlg("Conferindo na segunda sagital: montando o volume…")
                    QApplication.processEvents()
                if self._lancar():
                    return
                self.fase = "principal"
            else:
                self._primeira["notas"].append("Não há outra sagital neste exame: as medidas são de uma "
                                               "sequência só.")
        self._fechar_coluna()

    def _modalidade(self) -> str:
        try:
            return (self.repo.series_meta(self.trabalho.series_uid) or {}).get("modality", "") or ""
        except Exception:  # noqa: BLE001
            return ""

    def _fim_conferencia(self) -> None:
        """Acabou a segunda sagital: grava a SEG de conferência (se deu certo) e as tabelas com as duas."""
        from ipe.ai import coluna as COL
        nota = ""
        try:
            if self.cancelado:
                nota = "A conferência na segunda sagital foi cancelada: as medidas são de uma sequência só."
            else:
                rotulos, versao, _s = self.trabalho.ler_rotulos()
                niveis = COL.nomear(self.trabalho.vol, rotulos)
                if not niveis.itens:
                    raise TS.Falhou("o TotalSegmentator não achou vértebras na segunda sagital")
                conf = COL.gravar(self.trabalho, niveis, versao, self.repo.db, self.storage, conferencia=True,
                                  repo=self.repo)
                self._primeira["saida"]["series"] = list(self._primeira["saida"].get("series") or []) + \
                    list(conf.get("series") or [])
                desc = (self.repo.series_meta(self.trabalho.series_uid) or {}).get("description", "")
                nota = f"Conferido na segunda sagital ({desc})."
        except Exception as e:  # noqa: BLE001
            log.exception("conferência da coluna")
            nota = f"A conferência na segunda sagital falhou ({e}): as medidas são de uma sequência só."
        self.cancelado = False
        self._primeira["notas"].append(nota)
        self._fechar_coluna()

    def _fechar_coluna(self) -> None:
        from ipe.ai import coluna as COL
        saida, msg = self._primeira["saida"], self._primeira["msg"]
        if COL.config(self.trabalho.settings, COL.CHAVE_MEDIR) and saida.get("seg_path"):
            try:
                tab = COL.gravar_tabela(self.repo, self.repo.db, self.storage, self.trabalho.study_uid,
                                        saida["seg_path"])
                saida["series"] = list(saida.get("series") or []) + tab["series"]
                saida["medidas"], saida["vertebras"] = tab["medidas"], tab["vertebras"]
                txt = COL.resumo_tabelas(tab)
                if txt:
                    msg += (f"\n\nMedidas: {txt}. As tabelas estão no exame (séries “{COL.DESC_TABELA_VERT}” "
                            f"e “{COL.DESC_TABELA}”).")
            except Exception as e:  # noqa: BLE001
                log.exception("tabelas da coluna")
                msg += f"\n\nNão deu para gravar as tabelas: {e}"
        for n in self._primeira["notas"] + [self._primeira["avisos"]]:
            if n:
                msg += "\n\n" + n
        self._fim(saida, msg)

    def _fim(self, saida, msg: str) -> None:
        if getattr(self, "_terminado", False):
            return
        self._terminado = True
        try:
            self._timer.stop()
        except RuntimeError:
            pass
        self.trabalho.limpar()
        if self.dlg is not None:
            self.dlg.blockSignals(True)
            self.dlg.close()
            self.dlg = None
        if self in _rodando:
            _rodando.remove(self)
            TS.EM_CURSO.discard(self.trabalho.study_uid)
        from ipe.ai.texto_tabela import M                       # 0.100.185: no idioma do programa
        msg = M(msg)
        if saida is not None:                                   # 0.100.184: aviso pequeno nas não validadas
            from ipe.ai import validacao as VAL
            msg += VAL.nota(saida.get("ferramenta") or getattr(self, "tipo", ""))
        if saida is None and not self.cancelado and getattr(self, "recomendada", ""):
            msg = f"{msg}\n\nA série recomendada para esta IA é “{self.recomendada}”."   # 0.100.85
        from ipe.ai import tarefas as TA
        estado = TA.PRONTO if saida is not None else (TA.CANCELADO if self.cancelado else TA.ERRO)
        TA.REGISTRO.mudar(getattr(self, "tarefa", None), estado, etapa="", mensagem=msg)
        if saida is not None:
            # 0.100.100: no Ipê cliente, o que a IA gravou aqui (séries e achados) sobe sozinho ao servidor
            try:
                from ipe.central.client_repo import upload_if_client
                upload_if_client(self.repo, self.trabalho.study_uid)
            except Exception:  # noqa: BLE001
                log.warning("subir o resultado da IA ao servidor", exc_info=True)
        try:
            self.terminou.emit(saida, msg)
        except RuntimeError:                         # a aba que pediu já fechou: o resultado já está gravado
            log.info("segmentação terminou com a aba fechada: %s", msg)


def _liberar(seg) -> None:
    """Chamado pela janela Tarefas de IA quando a tarefa não responde ao Cancelar: solta o exame."""
    if seg in _rodando:
        _rodando.remove(seg)
    TS.EM_CURSO.discard(getattr(seg, "_study_uid", ""))
    try:
        seg.cancelado = True
        seg.trabalho.cancelado = True
        if _valido(seg.proc) and seg.proc.state() != QProcess.NotRunning:
            seg.proc.kill()
    except Exception:  # noqa: BLE001
        pass


def carregar_na_aba(tab, saida: dict) -> None:
    """Põe a SEG recém-gravada nas sobreposições de uma aba aberta (um item por órgão; a coluna,
    um objeto com os níveis)."""
    from ipe.imaging import overlays as O
    caminho = (saida or {}).get("seg_path")
    if not caminho or not hasattr(tab, "overlay_objects"):
        return
    if (saida or {}).get("niveis") is not None:
        from ipe.ai import coluna as COL
        obj = COL.objeto_do_seg(caminho)
        repo = getattr(tab, "repo", None)
        confs = tuple(COL.conferencias_do_exame(repo, obj.study_uid)) if repo is not None else ()
        COL.anexar_medidas(obj, confs)
        tab.overlay_objects[:] = [o for o in tab.overlay_objects if o.source != "Coluna"]   # a nova vale
        tab.overlay_objects.append(obj)
        if hasattr(tab, "_apply_overlays"):
            tab._apply_overlays()
        return
    obj = O.load_object(caminho)
    if obj is None:
        return
    from ipe.ui.viewer.onco import SO_NA_SERIE
    if obj.label in SO_NA_SERIE and obj.series_ref:
        obj.so_series = obj.series_ref                   # 0.99.65: só na série em que foi calculado
    mapa = (saida or {}).get("mapa")
    if mapa is not None and not getattr(mapa, "so_series", ""):
        mapa.so_series = obj.series_ref
    ja = {o.key for o in tab.overlay_objects}
    novos = [p for p in O.por_segmento(obj) if p.key not in ja]
    tab.overlay_objects.extend(novos)
    if novos and hasattr(tab, "_apply_overlays"):
        tab._apply_overlays()
