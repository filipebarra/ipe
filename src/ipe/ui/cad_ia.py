"""Preferências ▸ CAD/IA (0.99): cada ferramenta de CAD/IA com as suas configurações —
se roda sozinha na chegada, como roda, e para onde vai o resultado depois de feito.

Hoje: **Segmentação abdominal**, **Níveis da coluna** e **Cefalometria do cavum** (TotalSegmentator) e
**Implante de silicone** (mamografia).
O que roda sozinho fica registrado em Tarefas automáticas, como o resto da automação.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QRadioButton, QSpinBox, QSplitter, QStackedWidget,
    QVBoxLayout, QWidget,
)

from ipe.ai import cefalometria as CF
from ipe.ai import coluna as COL
from ipe.ai import dce_alinhar as DCE
from ipe.ai import linfonodos as LN
from ipe.ai import neuro as NE
from ipe.ai import totalseg as TS
from ipe.automation import implante as IMP
from ipe.automation import mama_auto as MA


def _lista_de_nos(repo, marcados) -> QListWidget:
    """Nós DICOM ativos, com caixa de marcar — os mesmos do menu Enviar para."""
    lw = QListWidget()
    lw.setMaximumHeight(110)
    alvo = {int(i) for i in (marcados or []) if str(i).lstrip("-").isdigit()}
    nos = []
    try:
        nos = [n for n in (repo.nodes(only_active=True) if repo is not None else [])
               if n.get("kind") != "servidor"]          # 0.100.37: os do servidor só buscam e baixam
    except Exception:  # noqa: BLE001
        nos = []
    for n in nos:
        it = QListWidgetItem(f"{n.get('name', '')}  ({n.get('ae_title', '')})")
        it.setData(Qt.UserRole, n["id"])
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if n["id"] in alvo else Qt.Unchecked)
        lw.addItem(it)
    if not nos:
        it = QListWidgetItem("(nenhum nó DICOM cadastrado — Rede ▸ Nós DICOM)")
        it.setFlags(Qt.NoItemFlags)
        lw.addItem(it)
    return lw


def _marcados(lw: QListWidget) -> list[int]:
    out = []
    for k in range(lw.count()):
        it = lw.item(k)
        if it.data(Qt.UserRole) is not None and it.checkState() == Qt.Checked:
            out.append(int(it.data(Qt.UserRole)))
    return out


class CadIaTab(QWidget):
    #: (nome na lista, construtor do painel, chave do "automático")
    FERRAMENTAS = (("Segmentação abdominal", "_grupo_segmentacao", TS.CHAVE_AUTO),
                   ("Níveis da coluna", "_grupo_coluna", COL.CHAVE_AUTO),
                   ("Implante de silicone", "_grupo_implante", IMP.CHAVE),
                   ("Densidade e calcificações (mama)", "_grupo_mama", MA.CHAVE),
                   ("Dinâmica da mama: alinhar as fases", "_grupo_dce", DCE.CHAVE_AUTO),
                   ("Cefalometria do cavum", "_grupo_cefalometria", CF.CHAVE_AUTO),
                   ("Índices do crânio", "_grupo_neuro", NE.CHAVE_AUTO),
                   ("Níveis linfonodais", "_grupo_linfonodos", LN.CHAVE_AUTO))

    def __init__(self, settings, repo=None, parent=None):
        """Como a aba Mamografia (0.99.1): as ferramentas à esquerda, as configurações à direita."""
        super().__init__(parent)
        self.settings, self.repo = settings, repo
        lay = QVBoxLayout(self)
        nota = QLabel("Cada ferramenta de CAD/IA com as suas configurações: se roda sozinha quando o exame "
                      "chega (pela rede ou importado), como roda e para onde vai o resultado. O resultado fica "
                      "no próprio exame, só neste computador — a não ser que você escolha destinos. Não "
                      "destinado a uso diagnóstico.")
        nota.setWordWrap(True)
        nota.setStyleSheet("color:#9a9a9a")
        lay.addWidget(nota)
        # 0.99.43 (Sectra/Philips): ler primeiro, ver o CAD depois
        self.c_ler_antes = QCheckBox("Ler antes, ver o CAD depois: as marcas de CAD (mamografia e outros CAD SR) "
                                     "começam ocultas em cada exame")
        self.c_ler_antes.setToolTip("O CAD aparece quando você pede: botão CAD/IA ▸ Revelar o CAD, ou a tecla do "
                                    "atalho “Revelar o CAD”. A barra de status diz quanto tempo de leitura houve "
                                    "antes de revelar. As outras sobreposições (SEG, IA do Ipê) não mudam.")
        self.c_ler_antes.setChecked(bool(settings.get("cad.ler_antes", False)))
        lay.addWidget(self.c_ler_antes)
        # 0.100.100: no Ipê cliente, onde rodam as IAs pedidas à mão (e as do lote)
        from ipe.ai import onde as OND
        h = QHBoxLayout()
        h.addWidget(QLabel("No Ipê cliente, rodar as IAs:"))
        self.c_onde = QComboBox()
        self.c_onde.addItem("No servidor central (padrão)", OND.SERVIDOR)
        self.c_onde.addItem("Neste computador — o resultado sobe sozinho ao servidor", OND.LOCAL)
        self.c_onde.setCurrentIndex(max(0, self.c_onde.findData(OND.escolha(settings))))
        self.c_onde.setToolTip("Vale quando este Ipê é cliente de um servidor central. \"Neste computador\" precisa do "
                               "pacote de IA instalado aqui e da permissão do perfil (Rodar as IAs neste computador); "
                               "sem eles, a IA vai para o servidor.")
        h.addWidget(self.c_onde)
        h.addStretch(1)
        # 0.100.179: modelos de IA de terceiros (locais, Docker e remotos), desligados por padrão
        self.b_externos = QPushButton("Modelos externos…")
        self.b_externos.setToolTip("Modelos de IA de outros desenvolvedores: cadastrar, aceitar e ligar (locais, Docker "
                                   "ou num servidor)")
        self.b_externos.clicked.connect(self._modelos_externos)
        h.addWidget(self.b_externos)
        # 0.100.180: quanto se aceita e recusa de cada IA
        self.b_concord = QPushButton("Concordância…")
        self.b_concord.setToolTip("Quanto você aceita e recusa de cada IA (achados revisados e classificações)")
        self.b_concord.clicked.connect(self._concordancia)
        h.addWidget(self.b_concord)
        lay.addLayout(h)

        # 0.100.124: o que todas as IAs gravam e mandam (o PACS dele não mostra SEG)
        from ipe.ai import saidas_ia as SI
        gs = QGroupBox("O que as IAs gravam e enviam (todas as IAs)")
        gl = QVBoxLayout(gs)
        self.c_out_seg = QCheckBox("Séries SEG (as máscaras)")
        self.c_out_seg.setToolTip("Fica sempre no exame do Ipê (o botão CAD/overlay usa). Desmarcada, a SEG não é "
                                  "enviada aos destinos — para PACS que não mostram SEG.")
        self.c_out_tab = QCheckBox("Tabelas e imagens de conferência (volumes, medidas)")
        self.c_out_tab.setToolTip("Imagens com os números que a IA mediu. Qualquer PACS mostra.")
        self.c_out_ovl = QCheckBox("Série com overlay colorido (o exame com as máscaras pintadas, um corte por imagem)")
        self.c_out_ovl.setToolTip("Qualquer PACS mostra e rola. É gerada a partir da SEG, para toda IA que grave SEG; "
                                  "ocupa espaço (uma imagem colorida por corte).")
        self.c_out_seg.setChecked(bool(SI.config(settings, SI.CHAVE_SEG)))
        self.c_out_tab.setChecked(bool(SI.config(settings, SI.CHAVE_TABELAS)))
        self.c_out_ovl.setChecked(bool(SI.config(settings, SI.CHAVE_OVERLAY)))
        for c in (self.c_out_seg, self.c_out_tab, self.c_out_ovl):
            gl.addWidget(c)
        gl.addWidget(QLabel("Enviar também ao(s) destino(s) — vale para todas as IAs, além dos de cada ferramenta:"))
        self.l_out_dest = _lista_de_nos(self.repo, SI.destinos(settings))
        gl.addWidget(self.l_out_dest)
        # 0.100.198: rota de IAs — receber, processar, devolver ao PACS e não guardar o exame
        ha = QHBoxLayout()
        ha.addWidget(QLabel("Depois que o resultado chegou aos destinos (IAs automáticas):"))
        self.c_out_apagar = QComboBox()
        for rot, val in (("Manter o exame no banco", SI.MANTER), ("Mandar o exame para a lixeira", SI.LIXEIRA),
                         ("Apagar o exame definitivamente", SI.DEFINITIVO)):
            self.c_out_apagar.addItem(rot, val)
        self.c_out_apagar.setCurrentIndex(max(0, self.c_out_apagar.findData(SI.apagar_apos_envio(settings))))
        self.c_out_apagar.setToolTip(
            "Para usar o Ipê como rota de IAs: recebe o exame, roda as IAs automáticas, devolve o resultado ao PACS "
            "e não guarda o exame. Só apaga com a entrega confirmada por cada destino esperado (todos os arquivos "
            "aceitos), nenhuma IA rodando ou na fila para o exame, nenhuma imagem dele chegando há 2 minutos e o "
            "exame fechado. Exame com cadeado, com envio com erro ou incompleto, ou sem resultado enviado fica. A lixeira segue o prazo de Automação ▸ Limpeza; "
            "apagar definitivamente não tem volta. As IAs rodadas à mão não apagam nada.")
        ha.addWidget(self.c_out_apagar, 1)
        gl.addLayout(ha)
        lay.addWidget(gs)

        esq = QWidget()
        el = QVBoxLayout(esq)
        el.setContentsMargins(0, 0, 0, 0)
        el.addWidget(QLabel("<b>Ferramentas</b>"))
        self.l_ferramentas = QListWidget()
        el.addWidget(self.l_ferramentas, 1)
        self.painel = QStackedWidget()
        from ipe.ai import ferramentas as FE
        self._gen: dict = {}
        self._saidas: dict = {}
        self.FERRAMENTAS = tuple(self.FERRAMENTAS) + tuple(
            (FE.modulo(t).NOME_CADIA, t, FE.modulo(t).CHAVE_AUTO) for t in FE.tipos())
        for nome, construtor, _chave in self.FERRAMENTAS:
            grupo = getattr(self, construtor)() if construtor.startswith("_") else self._grupo_generico(construtor)
            self._acrescentar_saidas(grupo, self._ferramenta_de(construtor))
            caixa = QWidget()
            cl = QVBoxLayout(caixa)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.addWidget(grupo)
            cl.addStretch(1)
            self.painel.addWidget(caixa)
            self.l_ferramentas.addItem(nome)
        self.l_ferramentas.currentRowChanged.connect(self.painel.setCurrentIndex)
        for c in self._caixas_auto():
            c.toggled.connect(lambda _on: self._rotulos())
        self._rotulos()
        corpo = QSplitter(Qt.Horizontal)
        corpo.addWidget(esq)
        corpo.addWidget(self.painel)
        corpo.setStretchFactor(0, 1)
        corpo.setStretchFactor(1, 4)
        corpo.setSizes([230, 900])
        lay.addWidget(corpo, 1)
        self.l_ferramentas.setCurrentRow(0)

    def _modelos_externos(self) -> None:
        from ipe.ui.modelos_externos import abrir_lista
        abrir_lista(self, self.settings, self.repo)

    def _concordancia(self) -> None:
        from ipe.ui import concordancia_ia
        main = self.parent() if self.parent() is not None else self
        concordancia_ia.abrir(main, self.repo)

    _CHAVE_DA_FERRAMENTA = {"_grupo_segmentacao": "abdome", "_grupo_coluna": "coluna", "_grupo_implante": "implante",
                            "_grupo_mama": "mama", "_grupo_dce": "dce", "_grupo_cefalometria": "cefalometria",
                            "_grupo_neuro": "neuro", "_grupo_linfonodos": "linfonodos"}

    def _ferramenta_de(self, construtor: str) -> str:
        return self._CHAVE_DA_FERRAMENTA.get(construtor, construtor)

    def _acrescentar_saidas(self, grupo, ferramenta: str) -> None:
        """0.100.124: em cada IA, escolher o que ela grava e envia — vale por cima da escolha de todas as IAs."""
        from ipe.ai import saidas_ia as SI
        g = QGroupBox("O que esta IA grava e envia (sobrepõe a escolha de todas as IAs)")
        f = QFormLayout(g)
        combos = {}
        for campo, rotulo in (("seg", "Série SEG"), ("tabelas", "Tabelas e imagens de conferência"),
                              ("overlay", "Série com overlay colorido")):
            c = QComboBox()
            c.addItem("Como em todas as IAs", SI.GLOBAL)
            c.addItem("Sim", SI.SIM)
            c.addItem("Não", SI.NAO)
            c.setCurrentIndex(max(0, c.findData(SI.escolha(self.settings, ferramenta, campo))))
            f.addRow(rotulo + ":", c)
            combos[campo] = c
        d = QComboBox()
        d.addItem("Os de todas as IAs e os desta ferramenta", SI.SOMAR)
        d.addItem("Só os desta ferramenta", SI.SO_ESTA)
        d.setCurrentIndex(max(0, d.findData(SI.escolha(self.settings, ferramenta, "destinos"))))
        d.setToolTip("Os destinos desta ferramenta são os da lista dela, acima. \"Só os desta ferramenta\" ignora os "
                     "destinos escolhidos para todas as IAs (sem nenhum marcado, esta IA não envia a lugar nenhum).")
        f.addRow("Destinos:", d)
        combos["destinos"] = d
        self._saidas[ferramenta] = combos
        lay = grupo.layout()
        if isinstance(lay, QFormLayout):
            lay.addRow(g)
        else:
            lay.addWidget(g)

    def _rotulos(self) -> None:
        """Na lista, cada ferramenta diz se está no automático."""
        for k, ((nome, _c, _ch), caixa) in enumerate(zip(self.FERRAMENTAS, self._caixas_auto())):
            auto = caixa.isChecked()
            self.l_ferramentas.item(k).setText(f"{nome}\n   {'automático na chegada' if auto else 'só à mão'}")

    def _caixas_auto(self) -> list:
        return [self.c_seg_auto, self.c_col_auto, self.c_imp_auto, self.c_mama_auto, self.c_dce_auto, self.c_cef_auto, self.c_neu_auto,
                self.c_lin_auto,
                *[w["auto"] for w in self._gen.values()]]

    # ------------------------------------------------------------ IAs do contrato comum (0.99.46)
    def _grupo_generico(self, tipo: str) -> QGroupBox:
        """Mesmo desenho das outras: automático, descrição do exame, série preferida, filtros, destinos,
        mais as opções próprias da ferramenta (`OPCOES` do módulo)."""
        from ipe.ai import ferramentas as FE
        mod = FE.modulo(tipo)
        g = QGroupBox(mod.TITULO_CADIA)
        f = QFormLayout(g)

        def cfg(k):
            return mod.config(self.settings, k)
        expl = QLabel(mod.EXPLICACAO_CADIA)
        expl.setWordWrap(True)
        expl.setStyleSheet("color: gray")
        f.addRow(expl)
        w = {"mod": mod}
        w["auto"] = QCheckBox("Fazer automaticamente quando o exame chegar (só TC)")
        w["auto"].setChecked(bool(cfg(mod.CHAVE_AUTO)))
        f.addRow(w["auto"])
        w["exame"] = QLineEdit(str(cfg(mod.CHAVE_EXAME_CONTEM) or ""))
        w["exame"].setPlaceholderText("vazio = qualquer TC")
        w["exame"].setToolTip("Pedaços da descrição do exame, separados por |, sem diferença de acento ou "
                              "maiúscula. Vale para o automático.")
        f.addRow("Descrição do exame contém:", w["exame"])
        w["ct"] = QLineEdit(str(cfg(mod.CHAVE_PRIOR_CT) or ""))
        w["ct"].setToolTip("Séries em ordem de preferência, separadas por |: vale a primeira que aparecer na "
                           "descrição da série; entre iguais, a de mais cortes.")
        f.addRow("Série preferida na TC:", w["ct"])
        lf = QHBoxLayout()
        w["esp"] = QDoubleSpinBox()
        w["esp"].setRange(0, 20)
        w["esp"].setDecimals(2)
        w["esp"].setSuffix(" mm")
        w["esp"].setSpecialValueText("sem limite")
        w["esp"].setValue(float(cfg(mod.CHAVE_ESPESSURA) or 0))
        w["min"] = QSpinBox()
        w["min"].setRange(mod.MIN_CORTES, 2000)
        w["min"].setValue(int(cfg(mod.CHAVE_MIN_CORTES) or mod.MIN_CORTES))
        lf.addWidget(QLabel("espessura até"))
        lf.addWidget(w["esp"])
        lf.addWidget(QLabel("  mínimo de"))
        lf.addWidget(w["min"])
        lf.addWidget(QLabel("cortes"))
        lf.addStretch(1)
        f.addRow("Filtros da série:", lf)
        w["opcoes"] = {}
        for chave, rotulo, lo, hi, sufixo, dica in getattr(mod, "OPCOES", ()):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(1)
            sp.setSuffix(sufixo)
            sp.setValue(float(cfg(chave) or 0))
            sp.setToolTip(dica)
            w["opcoes"][chave] = sp
            f.addRow(rotulo, sp)
        w["caixas"] = {}                                # 0.100.33: opções de sim/não da ferramenta (`CAIXAS`)
        for chave, rotulo, dica in getattr(mod, "CAIXAS", ()):
            cx = QCheckBox(rotulo)
            cx.setChecked(bool(cfg(chave)))
            cx.setToolTip(dica)
            w["caixas"][chave] = cx
            f.addRow("", cx)
        w["dest"] = _lista_de_nos(self.repo, cfg(mod.CHAVE_DESTINOS))
        w["dest"].setToolTip("A série de resultado vai para os nós marcados depois de feita.")
        f.addRow("Depois de fazer, enviar para:", w["dest"])
        self._gen[tipo] = w
        return g

    def _salvar_genericos(self) -> None:
        s = self.settings
        for w in self._gen.values():
            mod = w["mod"]
            s.set(mod.CHAVE_AUTO, w["auto"].isChecked())
            s.set(mod.CHAVE_EXAME_CONTEM, w["exame"].text().strip())
            s.set(mod.CHAVE_PRIOR_CT, w["ct"].text().strip())
            s.set(mod.CHAVE_ESPESSURA, round(w["esp"].value(), 2))
            s.set(mod.CHAVE_MIN_CORTES, w["min"].value())
            s.set(mod.CHAVE_DESTINOS, _marcados(w["dest"]))
            for chave, cx in w.get("caixas", {}).items():
                s.set(chave, cx.isChecked())
            for chave, sp in w["opcoes"].items():
                s.set(chave, round(sp.value(), 2))

    def mostrar(self, nome: str) -> None:
        for k, (n, _c, _ch) in enumerate(self.FERRAMENTAS):
            if n == nome:
                self.l_ferramentas.setCurrentRow(k)

    # ------------------------------------------------------------ segmentação abdominal
    def _grupo_segmentacao(self) -> QGroupBox:
        g = QGroupBox("Segmentação abdominal (TotalSegmentator)")
        f = QFormLayout(g)
        cfg = lambda k: TS.config(self.settings, k)       # noqa: E731
        linha = QHBoxLayout()
        self.l_seg_estado = QLabel()
        b = QPushButton("Instalar / atualizar…")
        b.clicked.connect(self._instalar)
        linha.addWidget(self.l_seg_estado, 1)
        linha.addWidget(b)
        f.addRow("Situação:", linha)
        self._estado_seg()

        self.c_seg_auto = QCheckBox("Segmentar automaticamente quando o exame chegar")
        self.c_seg_auto.setChecked(bool(cfg(TS.CHAVE_AUTO)))
        f.addRow(self.c_seg_auto)
        self.e_seg_exame = QLineEdit(str(cfg(TS.CHAVE_EXAME_CONTEM) or ""))
        self.e_seg_exame.setPlaceholderText("vazio = qualquer TC/RM; ex.: ABDOME|FIGADO|RENAL")
        self.e_seg_exame.setToolTip("Pedaços da descrição do exame, separados por |, sem diferença de acento "
                                    "ou maiúscula. Vale para o automático.")
        f.addRow("Descrição do exame contém:", self.e_seg_exame)
        mods = {m.upper() for m in (cfg(TS.CHAVE_MODALIDADES) or [])}
        lm = QHBoxLayout()
        self.c_seg_ct, self.c_seg_mr = QCheckBox("TC"), QCheckBox("RM")
        self.c_seg_ct.setChecked("CT" in mods)
        self.c_seg_mr.setChecked("MR" in mods)
        lm.addWidget(self.c_seg_ct)
        lm.addWidget(self.c_seg_mr)
        lm.addStretch(1)
        f.addRow("Modalidades:", lm)
        self.e_seg_ct = QLineEdit(str(cfg(TS.CHAVE_PRIOR_CT) or ""))
        self.e_seg_mr = QLineEdit(str(cfg(TS.CHAVE_PRIOR_MR) or ""))
        dica = ("Séries em ordem de preferência, separadas por |: vale a primeira que aparecer na descrição da "
                "série; entre iguais, a de mais cortes. Localizador, MIP, difusão e mapas nunca são usados.")
        self.e_seg_ct.setToolTip(dica)
        self.e_seg_mr.setToolTip(dica)
        f.addRow("Série preferida na TC:", self.e_seg_ct)
        f.addRow("Série preferida na RM:", self.e_seg_mr)
        lf = QHBoxLayout()
        self.s_seg_esp = QDoubleSpinBox()
        self.s_seg_esp.setRange(0, 20)
        self.s_seg_esp.setDecimals(2)
        self.s_seg_esp.setSuffix(" mm")
        self.s_seg_esp.setSpecialValueText("sem limite")
        self.s_seg_esp.setValue(float(cfg(TS.CHAVE_ESPESSURA) or 0))
        self.s_seg_min = QSpinBox()
        self.s_seg_min.setRange(20, 2000)
        self.s_seg_min.setValue(int(cfg(TS.CHAVE_MIN_CORTES) or 40))
        lf.addWidget(QLabel("espessura até"))
        lf.addWidget(self.s_seg_esp)
        lf.addWidget(QLabel("  mínimo de"))
        lf.addWidget(self.s_seg_min)
        lf.addWidget(QLabel("cortes"))
        lf.addStretch(1)
        f.addRow("Filtros da série:", lf)

        self.l_seg_estr = QListWidget()
        self.l_seg_estr.setMaximumHeight(150)
        escolhidas = set(TS.estruturas(self.settings))
        for nome, pt, grupo, _p, _c in TS.ESTRUTURAS:
            it = QListWidgetItem(pt + ("" if grupo == "orgaos" else "  (outras estruturas)"))
            it.setData(Qt.UserRole, nome)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if nome in escolhidas else Qt.Unchecked)
            self.l_seg_estr.addItem(it)
        f.addRow("Estruturas:", self.l_seg_estr)
        self.c_seg_rapido = QCheckBox("Modo rápido na TC (3 mm; bem mais rápido em CPU)")
        self.c_seg_rapido.setChecked(bool(TS.config(self.settings, TS.CHAVE_RAPIDO)))
        self.c_seg_couinaud = QCheckBox("Segmentos do fígado (Couinaud) — outro modelo, menos robusto")
        self.c_seg_couinaud.setChecked(bool(TS.config(self.settings, TS.CHAVE_COUINAUD)))
        f.addRow(self.c_seg_rapido)
        f.addRow(self.c_seg_couinaud)
        self.l_seg_dest = _lista_de_nos(self.repo, cfg(TS.CHAVE_DESTINOS))
        self.l_seg_dest.setToolTip("A SEG e a tabela de volumes vão para os nós marcados depois de feitas — "
                                   "no automático e quando você pede pelo botão direito.")
        f.addRow("Depois de fazer, enviar para:", self.l_seg_dest)
        return g

    def _estado_seg(self) -> None:
        if TS.instalado(self.settings):
            self.l_seg_estado.setText(f"instalada ({TS.python_do_ambiente(self.settings).parent.parent})")
        else:
            self.l_seg_estado.setText("não instalada — baixe uma vez (uns 5 GB)")

    def _instalar(self) -> None:
        from ipe.ui.segmentacao import abrir_instalador
        abrir_instalador(self)

    # ------------------------------------------------------------ níveis da coluna (0.99.2)
    def _grupo_coluna(self) -> QGroupBox:
        g = QGroupBox("Níveis da coluna — vértebras e discos (TotalSegmentator)")
        f = QFormLayout(g)
        cfg = lambda k: COL.config(self.settings, k)      # noqa: E731
        expl = QLabel("Dá nome a cada vértebra e disco (C2-C3 … L5-S1). Os nomes aparecem em qualquer série e "
                      "plano do exame — num axial, o nível daquele corte. Usa a mesma instalação da "
                      "segmentação abdominal. Contagem que pede conferência (vértebra de transição, série só "
                      "torácica) gera aviso. A contagem parte da C2 ou da última costela; vértebra de transição e "
                      "Castellvi se conferem no botão direito ▸ Numeração da coluna.")
        expl.setWordWrap(True)
        expl.setStyleSheet("color: gray")
        f.addRow(expl)
        self.c_col_auto = QCheckBox("Identificar automaticamente quando o exame chegar")
        self.c_col_auto.setChecked(bool(cfg(COL.CHAVE_AUTO)))
        f.addRow(self.c_col_auto)
        self.e_col_exame = QLineEdit(str(cfg(COL.CHAVE_EXAME_CONTEM) or ""))
        self.e_col_exame.setPlaceholderText("vazio = qualquer TC/RM; ex.: COLUNA|LOMBAR|CERVICAL")
        f.addRow("Descrição do exame contém:", self.e_col_exame)
        mods = {m.upper() for m in (cfg(COL.CHAVE_MODALIDADES) or [])}
        lm = QHBoxLayout()
        self.c_col_ct, self.c_col_mr = QCheckBox("TC"), QCheckBox("RM")
        self.c_col_ct.setChecked("CT" in mods)
        self.c_col_mr.setChecked("MR" in mods)
        lm.addWidget(self.c_col_ct)
        lm.addWidget(self.c_col_mr)
        lm.addStretch(1)
        f.addRow("Modalidades:", lm)
        self.e_col_ct = QLineEdit(str(cfg(COL.CHAVE_PRIOR_CT) or ""))
        self.e_col_mr = QLineEdit(str(cfg(COL.CHAVE_PRIOR_MR) or ""))
        dica = ("Séries em ordem de preferência, separadas por |: vale a primeira que aparecer na descrição da "
                "série; entre iguais, a de mais cortes. Na RM, o sagital T2 costuma ser o melhor.")
        self.e_col_ct.setToolTip(dica)
        self.e_col_mr.setToolTip(dica)
        f.addRow("Série preferida na TC:", self.e_col_ct)
        f.addRow("Série preferida na RM:", self.e_col_mr)
        lf = QHBoxLayout()
        self.s_col_esp = QDoubleSpinBox()
        self.s_col_esp.setRange(0, 20)
        self.s_col_esp.setDecimals(2)
        self.s_col_esp.setSuffix(" mm")
        self.s_col_esp.setSpecialValueText("sem limite")
        self.s_col_esp.setValue(float(cfg(COL.CHAVE_ESPESSURA) or 0))
        self.s_col_min = QSpinBox()
        self.s_col_min.setRange(COL.MIN_CORTES, 2000)
        self.s_col_min.setValue(int(cfg(COL.CHAVE_MIN_CORTES) or COL.MIN_CORTES))
        lf.addWidget(QLabel("espessura até"))
        lf.addWidget(self.s_col_esp)
        lf.addWidget(QLabel("  mínimo de"))
        lf.addWidget(self.s_col_min)
        lf.addWidget(QLabel("cortes"))
        lf.addStretch(1)
        f.addRow("Filtros da série:", lf)
        self.c_col_estacoes = QCheckBox("Emendar as estações (cervical, torácica e lombar em sagitais separadas) e contar "
                                        "numa série só")
        self.c_col_estacoes.setChecked(bool(cfg(COL.CHAVE_ESTACOES)))
        f.addRow("", self.c_col_estacoes)
        self.c_col_medir = QCheckBox("Medir os discos (altura e volume) e os corpos vertebrais (altura e perda de altura) — tabelas no exame")
        self.c_col_medir.setToolTip("Na RM usa o modelo de discos de 1.5 mm (mais lento; o de 3 mm é grosso demais "
                                    "para uma altura de ~10 mm). A tabela é refeita quando você renumera.")
        self.c_col_medir.setChecked(bool(cfg(COL.CHAVE_MEDIR)))
        if COL.MEDIR_DISPONIVEL:                         # 0.99.7: só nomeia (medidas desligadas)
            f.addRow(self.c_col_medir)
        self.cb_col_seq = QComboBox()
        self.cb_col_seq.addItem("Uma sagital (mais rápido)", 1)
        self.cb_col_seq.addItem("Duas sagitais, conferindo uma com a outra", 2)
        self.cb_col_seq.setCurrentIndex(1 if int(cfg(COL.CHAVE_SEQUENCIAS) or 1) >= 2 else 0)
        self.cb_col_seq.setToolTip("Na RM, mede também numa segunda sagital do exame (T1, STIR…) e só gradua a "
                                   "perda de altura onde as duas concordam. Leva o dobro do tempo.")
        if COL.MEDIR_DISPONIVEL:
            f.addRow("Medir na RM em:", self.cb_col_seq)
        self.l_col_dest = _lista_de_nos(self.repo, cfg(COL.CHAVE_DESTINOS))
        self.l_col_dest.setToolTip("As séries “Níveis da coluna” e a tabela dos discos vão para os nós marcados "
                                   "depois de feitas.")
        f.addRow("Depois de fazer, enviar para:", self.l_col_dest)
        return g

    # ------------------------------------------------------------ cefalometria do cavum (0.99.16)
    def _grupo_cefalometria(self) -> QGroupBox:
        g = QGroupBox("Cefalometria do cavum — via aérea, palato, língua e hioide (TotalSegmentator)")
        f = QFormLayout(g)
        cfg = lambda k: CF.config(self.settings, k)      # noqa: E731
        expl = QLabel("Na TC: área de secção transversal mínima perpendicular ao eixo da via aérea, palato mole, "
                      "espaço aéreo posterior, hioide ao plano mandibular, língua e nível do hioide. No exame "
                      "ficam as estruturas e uma imagem de conferência com as linhas; o botão Cefalometria abre "
                      "os números para conferir e mandar para o laudo. Usa a mesma instalação da segmentação "
                      "abdominal; leva alguns minutos em CPU.")
        expl.setWordWrap(True)
        expl.setStyleSheet("color: gray")
        f.addRow(expl)
        self.c_cef_auto = QCheckBox("Fazer automaticamente quando o exame chegar (só TC)")
        self.c_cef_auto.setChecked(bool(cfg(CF.CHAVE_AUTO)))
        f.addRow(self.c_cef_auto)
        self.e_cef_exame = QLineEdit(str(cfg(CF.CHAVE_EXAME_CONTEM) or ""))
        self.e_cef_exame.setPlaceholderText("vazio = qualquer TC; ex.: CAVUM|RINOFARINGE|APNEIA")
        self.e_cef_exame.setToolTip("Pedaços da descrição do exame, separados por |, sem diferença de acento ou "
                                    "maiúscula. Vale para o automático.")
        f.addRow("Descrição do exame contém:", self.e_cef_exame)
        self.e_cef_ct = QLineEdit(str(cfg(CF.CHAVE_PRIOR_CT) or ""))
        self.e_cef_ct.setToolTip("Séries em ordem de preferência, separadas por |: vale a primeira que aparecer na "
                                 "descrição da série; entre iguais, a de mais cortes. A axial fina de partes moles "
                                 "costuma ser a melhor.")
        f.addRow("Série preferida na TC:", self.e_cef_ct)
        lf = QHBoxLayout()
        self.s_cef_esp = QDoubleSpinBox()
        self.s_cef_esp.setRange(0, 20)
        self.s_cef_esp.setDecimals(2)
        self.s_cef_esp.setSuffix(" mm")
        self.s_cef_esp.setSpecialValueText("sem limite")
        self.s_cef_esp.setValue(float(cfg(CF.CHAVE_ESPESSURA) or 0))
        self.s_cef_min = QSpinBox()
        self.s_cef_min.setRange(CF.MIN_CORTES, 2000)
        self.s_cef_min.setValue(int(cfg(CF.CHAVE_MIN_CORTES) or CF.MIN_CORTES))
        lf.addWidget(QLabel("espessura até"))
        lf.addWidget(self.s_cef_esp)
        lf.addWidget(QLabel("  mínimo de"))
        lf.addWidget(self.s_cef_min)
        lf.addWidget(QLabel("cortes"))
        lf.addStretch(1)
        f.addRow("Filtros da série:", lf)
        self.l_cef_dest = _lista_de_nos(self.repo, cfg(CF.CHAVE_DESTINOS))
        self.l_cef_dest.setToolTip("As séries “Cefalometria” (estruturas e imagem de conferência) vão para os nós "
                                   "marcados depois de feitas.")
        f.addRow("Depois de fazer, enviar para:", self.l_cef_dest)
        return g

    # ------------------------------------------------------------ índices do crânio (0.99.17, SynthSeg)
    def _grupo_neuro(self) -> QGroupBox:
        g = QGroupBox("Índices do crânio — Evans, 3º ventrículo, ângulo calosal e volumes (SynthSeg)")
        f = QFormLayout(g)
        cfg = lambda k: NE.config(self.settings, k)      # noqa: E731
        expl = QLabel("Na RM (qualquer sequência; melhor a 3D T1) ou na TC de crânio: índice de Evans, largura do "
                      "3º ventrículo, ângulo calosal e os volumes dos hipocampos, amígdalas, ventrículos e "
                      "intracraniano. No exame ficam as estruturas e uma imagem de conferência; o botão Índices "
                      "abre os números para conferir. O MRPI 2.0 já vem com o 3º ventrículo e os cornos frontais. "
                      "Usa a instalação da segmentação (com a DIPY); leva alguns minutos em CPU.")
        expl.setWordWrap(True)
        expl.setStyleSheet("color: gray")
        f.addRow(expl)
        self.c_neu_auto = QCheckBox("Fazer automaticamente quando o exame chegar")
        self.c_neu_auto.setChecked(bool(cfg(NE.CHAVE_AUTO)))
        f.addRow(self.c_neu_auto)
        self.e_neu_exame = QLineEdit(str(cfg(NE.CHAVE_EXAME_CONTEM) or ""))
        self.e_neu_exame.setPlaceholderText("vazio = qualquer RM/TC; ex.: CRANIO|ENCEFALO|PARKINSON")
        self.e_neu_exame.setToolTip("Pedaços da descrição do exame, separados por |, sem diferença de acento ou "
                                    "maiúscula. Vale para o automático.")
        f.addRow("Descrição do exame contém:", self.e_neu_exame)
        mods = {m.upper() for m in (cfg(NE.CHAVE_MODALIDADES) or [])}
        lm = QHBoxLayout()
        self.c_neu_mr, self.c_neu_ct = QCheckBox("RM"), QCheckBox("TC")
        self.c_neu_mr.setChecked("MR" in mods)
        self.c_neu_ct.setChecked("CT" in mods)
        lm.addWidget(self.c_neu_mr)
        lm.addWidget(self.c_neu_ct)
        lm.addStretch(1)
        f.addRow("Modalidades:", lm)
        self.e_neu_mr = QLineEdit(str(cfg(NE.CHAVE_PRIOR_MR) or ""))
        self.e_neu_ct = QLineEdit(str(cfg(NE.CHAVE_PRIOR_CT) or ""))
        dica = ("Séries em ordem de preferência, separadas por |: vale a primeira que aparecer na descrição da "
                "série; entre iguais, a de mais cortes. Na RM, a 3D T1 é a melhor.")
        self.e_neu_mr.setToolTip(dica)
        self.e_neu_ct.setToolTip(dica)
        f.addRow("Série preferida na RM:", self.e_neu_mr)
        f.addRow("Série preferida na TC:", self.e_neu_ct)
        lf = QHBoxLayout()
        self.s_neu_esp = QDoubleSpinBox()
        self.s_neu_esp.setRange(0, 20)
        self.s_neu_esp.setDecimals(2)
        self.s_neu_esp.setSuffix(" mm")
        self.s_neu_esp.setSpecialValueText("sem limite")
        self.s_neu_esp.setValue(float(cfg(NE.CHAVE_ESPESSURA) or 0))
        self.s_neu_min = QSpinBox()
        self.s_neu_min.setRange(NE.MIN_CORTES, 2000)
        self.s_neu_min.setValue(int(cfg(NE.CHAVE_MIN_CORTES) or NE.MIN_CORTES))
        lf.addWidget(QLabel("espessura até"))
        lf.addWidget(self.s_neu_esp)
        lf.addWidget(QLabel("  mínimo de"))
        lf.addWidget(self.s_neu_min)
        lf.addWidget(QLabel("cortes"))
        lf.addStretch(1)
        f.addRow("Filtros da série:", lf)
        self.l_neu_dest = _lista_de_nos(self.repo, cfg(NE.CHAVE_DESTINOS))
        self.l_neu_dest.setToolTip("As séries “Encéfalo” e “Índices do crânio” vão para os nós marcados depois de "
                                   "feitas.")
        f.addRow("Depois de fazer, enviar para:", self.l_neu_dest)
        return g

    # ------------------------------------------------------------ níveis linfonodais (0.99.20)
    def _grupo_linfonodos(self) -> QGroupBox:
        g = QGroupBox("Níveis linfonodais cervicais — mapa I a VII na TC (TotalSegmentator)")
        f = QFormLayout(g)
        cfg = lambda k: LN.config(self.settings, k)      # noqa: E731
        expl = QLabel("Na TC do pescoço: acha os marcos (base do crânio, hioide, cricoide, manúbrio, clavículas, "
                      "submandibulares, digástricos, carótidas, jugulares e esternocleidomastóideos) e monta o mapa "
                      "dos níveis I a VII, direito e esquerdo, com o rótulo em qualquer plano. Uma lesão segmentada "
                      "com a ferramenta Segmentar ganha o nível sozinha. Usa a mesma instalação da segmentação.")
        expl.setWordWrap(True)
        expl.setStyleSheet("color: gray")
        f.addRow(expl)
        self.c_lin_auto = QCheckBox("Fazer automaticamente quando o exame chegar (só TC)")
        self.c_lin_auto.setChecked(bool(cfg(LN.CHAVE_AUTO)))
        f.addRow(self.c_lin_auto)
        self.e_lin_exame = QLineEdit(str(cfg(LN.CHAVE_EXAME_CONTEM) or ""))
        self.e_lin_exame.setPlaceholderText("vazio = qualquer TC; ex.: PESCOCO|CERVICAL|LARINGE")
        self.e_lin_exame.setToolTip("Pedaços da descrição do exame, separados por |, sem diferença de acento ou "
                                    "maiúscula. Vale para o automático.")
        f.addRow("Descrição do exame contém:", self.e_lin_exame)
        self.e_lin_ct = QLineEdit(str(cfg(LN.CHAVE_PRIOR_CT) or ""))
        self.e_lin_ct.setToolTip("Séries em ordem de preferência, separadas por |: vale a primeira que aparecer na "
                                 "descrição da série; entre iguais, a de mais cortes.")
        f.addRow("Série preferida na TC:", self.e_lin_ct)
        lf = QHBoxLayout()
        self.s_lin_esp = QDoubleSpinBox()
        self.s_lin_esp.setRange(0, 20)
        self.s_lin_esp.setDecimals(2)
        self.s_lin_esp.setSuffix(" mm")
        self.s_lin_esp.setSpecialValueText("sem limite")
        self.s_lin_esp.setValue(float(cfg(LN.CHAVE_ESPESSURA) or 0))
        self.s_lin_min = QSpinBox()
        self.s_lin_min.setRange(LN.MIN_CORTES, 2000)
        self.s_lin_min.setValue(int(cfg(LN.CHAVE_MIN_CORTES) or LN.MIN_CORTES))
        lf.addWidget(QLabel("espessura até"))
        lf.addWidget(self.s_lin_esp)
        lf.addWidget(QLabel("  mínimo de"))
        lf.addWidget(self.s_lin_min)
        lf.addWidget(QLabel("cortes"))
        lf.addStretch(1)
        f.addRow("Filtros da série:", lf)
        self.l_lin_dest = _lista_de_nos(self.repo, cfg(LN.CHAVE_DESTINOS))
        self.l_lin_dest.setToolTip("A série “Níveis linfonodais” vai para os nós marcados depois de feita.")
        f.addRow("Depois de fazer, enviar para:", self.l_lin_dest)
        return g

    # ------------------------------------------------------------ 0.100.57: densidade e calcificações vasculares
    def _grupo_mama(self) -> QGroupBox:
        g = QGroupBox("Densidade mamária e calcificações vasculares (mamografia)")
        f = QFormLayout(g)
        self.c_mama_auto = QCheckBox("Medir automaticamente quando a mamografia chegar (rede, PACS, importação)")
        self.c_mama_auto.setChecked(MA.ligado(self.settings))
        self.c_mama_abrir = QCheckBox("Ao abrir a mamografia, pedir a confirmação do que foi medido")
        self.c_mama_abrir.setChecked(MA.confirmar_ao_abrir(self.settings))
        f.addRow(self.c_mama_auto)
        f.addRow(self.c_mama_abrir)
        # 0.100.78
        self.c_mama_sem = QCheckBox("Aceitar a medida sem conferência: gravar o SR logo depois de medir")
        self.c_mama_sem.setChecked(MA.sem_conferir(self.settings))
        self.c_mama_sem.setToolTip("Vale para a mamografia que chega. O SR, as imagens marcadas e o resumo saem como a "
                                   "rede sugeriu, marcados como não conferidos. Ao abrir o exame você ainda pode "
                                   "confirmar ou corrigir: o SR é refeito (e reenviado).")
        f.addRow(self.c_mama_sem)
        self.l_mama_dest = _lista_de_nos(self.repo, MA.destinos(self.settings))
        self.l_mama_dest.setToolTip("O SR, as imagens com as calcificações marcadas e o resumo vão para os nós marcados "
                                    "depois de gravados (sem conferência ou depois de confirmar).")
        f.addRow("Depois de gravar o SR, enviar para:", self.l_mama_dest)
        texto = QLabel("A densidade (rede da NYU) e as calcificações vasculares (SCU-Net) são medidas em segundo plano, "
                       "um exame por vez, e ficam esperando a sua confirmação. Ao abrir o exame, a janela da "
                       "densidade abre e, fechada ela, a das calcificações. Confirmadas as duas, o Ipê grava no "
                       "exame um SR com tudo, as imagens com as calcificações marcadas e um resumo.\n\n"
                       "As mamografias que já estavam no banco são conferidas uma vez, depois de abrir o programa "
                       "(acompanhe e cancele em Tarefas de IA). No computador ligado a um servidor central, quem "
                       "mede é o servidor.")
        texto.setWordWrap(True)
        texto.setStyleSheet("color:#9a9a9a")
        f.addRow(texto)
        b = QPushButton("Conferir o banco de novo na próxima abertura")
        b.setToolTip("Volta a procurar, no banco inteiro, as mamografias sem a densidade ou as calcificações medidas.")

        def de_novo():
            try:
                self.settings.set_do_computador(MA.CHAVE_VARREDURA, 0)
            except Exception:  # noqa: BLE001
                self.settings.set(MA.CHAVE_VARREDURA, 0)
            b.setText("Combinado: na próxima abertura")
            b.setEnabled(False)
        b.clicked.connect(de_novo)
        f.addRow(b)
        return g

    # ------------------------------------------------------------ implante
    def _grupo_implante(self) -> QGroupBox:
        g = QGroupBox("Implante de silicone (mamografia)")
        f = QFormLayout(g)
        cfg = lambda k: IMP.config(self.settings, k)      # noqa: E731
        self.c_imp_auto = QCheckBox("Corrigir automaticamente quando a mamografia chegar")
        self.c_imp_auto.setChecked(bool(cfg(IMP.CHAVE)))
        self.c_imp_ant = QCheckBox("Também nos exames anteriores baixados para comparação")
        self.c_imp_ant.setChecked(bool(cfg(IMP.CHAVE_ANTERIORES)))
        f.addRow(self.c_imp_auto)
        f.addRow(self.c_imp_ant)
        self.r_imp_qualquer = QRadioButton("quando o aparelho marca implante ou não diz nada (procura pela imagem)")
        self.r_imp_marca = QRadioButton("só quando o aparelho marca implante (BreastImplantPresent = YES)")
        self.r_imp_marca.setToolTip("Mais seguro com aparelhos que não gravam a marcação: sem ela, a busca só "
                                    "pela imagem pode confundir a pá da compressão localizada.")
        bg = QButtonGroup(g)
        bg.addButton(self.r_imp_qualquer)
        bg.addButton(self.r_imp_marca)
        (self.r_imp_marca if cfg(IMP.CHAVE_SO_COM_MARCA) else self.r_imp_qualquer).setChecked(True)
        caixa = QVBoxLayout()
        caixa.addWidget(self.r_imp_qualquer)
        caixa.addWidget(self.r_imp_marca)
        f.addRow("Procurar o implante:", caixa)
        nunca = QLabel("Nunca procura quando o aparelho diz que não há implante, nem na incidência com o "
                       "implante deslocado (Eklund), compressão localizada ou magnificação.")
        nunca.setWordWrap(True)
        nunca.setStyleSheet("color: gray")
        f.addRow(nunca)
        self.c_imp_botao = QCheckBox("Ao usar o botão Implante no visualizador, salvar a imagem sem o silicone "
                                     "no banco (se ainda não houver)")
        self.c_imp_botao.setChecked(bool(cfg(IMP.CHAVE_SALVAR_BOTAO)))
        f.addRow(self.c_imp_botao)
        self.l_imp_dest = _lista_de_nos(self.repo, cfg(IMP.CHAVE_DESTINOS))
        self.l_imp_dest.setToolTip("A série “· sem implante” vai para os nós marcados depois de gravada — na "
                                   "chegada, pelo banco (Apagar implante) e pelo botão Implante.")
        f.addRow("Depois de fazer, enviar para:", self.l_imp_dest)
        return g

    # ------------------------------------------------------------ dinâmica da mama alinhada (0.100.119)
    def _grupo_dce(self) -> QGroupBox:
        from ipe.ai import extras as EX
        g = QGroupBox("Dinâmica da mama: alinhar as fases (correção de movimento, RM)")
        f = QFormLayout(g)
        cfg = lambda k: DCE.config(self.settings, k)      # noqa: E731
        nota = QLabel("Alinha as fases da RM dinâmica entre si, em 3D (registro conjunto e deformável do elastix) e "
                      "grava no exame as fases alinhadas e as subtrações. A original não é tocada. Só grava quando "
                      "há movimento que valha corrigir.")
        nota.setWordWrap(True)
        nota.setStyleSheet("color: gray")
        f.addRow(nota)
        self.c_dce_auto = QCheckBox("Alinhar automaticamente quando a RM de mama dinâmica chegar")
        self.c_dce_auto.setChecked(bool(cfg(DCE.CHAVE_AUTO)))
        f.addRow(self.c_dce_auto)
        self.s_dce_min = QDoubleSpinBox()
        self.s_dce_min.setRange(0.0, 90.0)
        self.s_dce_min.setDecimals(1)
        self.s_dce_min.setSuffix(" %")
        self.s_dce_min.setValue(float(cfg(DCE.CHAVE_MIN_PCT)))
        self.s_dce_min.setToolTip("Quanto do resíduo |pós − pré| o registro precisa tirar para o exame valer a "
                                  "correção (o realce pelo contraste fica; só o desalinhamento sai). Abaixo disso "
                                  "nada é gravado. Pedida à mão, a IA grava sempre.")
        f.addRow("Só gravar se o movimento tirar pelo menos:", self.s_dce_min)
        self.c_dce_sub = QCheckBox("Gravar também as subtrações (pós − pré) alinhadas")
        self.c_dce_sub.setChecked(bool(cfg(DCE.CHAVE_SUBTRACOES)))
        f.addRow(self.c_dce_sub)
        self.s_dce_grade = QDoubleSpinBox()
        self.s_dce_grade.setRange(8.0, 80.0)
        self.s_dce_grade.setDecimals(0)
        self.s_dce_grade.setSuffix(" mm")
        self.s_dce_grade.setValue(float(cfg(DCE.CHAVE_GRADE)))
        self.s_dce_grade.setToolTip("Malha da deformação. 32 mm corrige respiração e movimento do corpo; menor corrige "
                                    "mais fino, mas demora mais e pede mais memória.")
        f.addRow("Malha da deformação:", self.s_dce_grade)
        self.l_dce_dest = _lista_de_nos(self.repo, cfg(DCE.CHAVE_DESTINOS))
        self.l_dce_dest.setToolTip("As séries alinhadas vão para os nós marcados depois de gravadas.")
        f.addRow("Depois de fazer, enviar para:", self.l_dce_dest)
        pr = EX.prontidao("dce", self.settings)
        estado = QLabel("Ambiente do elastix: " + ("instalado." if pr.pronto else
                                                    f"{pr.falta}. Instale em Configurações ▸ CAD/IA ▸ Instalar o "
                                                    f"alinhamento da dinâmica da mama…"))
        estado.setWordWrap(True)
        estado.setStyleSheet("color: gray" if pr.pronto else "color: #c08000")
        f.addRow(estado)
        return g

    # ------------------------------------------------------------ gravar
    def save(self) -> None:
        s = self.settings
        s.set("cad.ler_antes", self.c_ler_antes.isChecked())
        from ipe.ai import onde as OND
        s.set(OND.CHAVE, self.c_onde.currentData())
        self._salvar_genericos()
        from ipe.ai import saidas_ia as SI
        for ferr, combos in self._saidas.items():
            for campo, c in combos.items():
                s.set(SI.chave_ferramenta(ferr, campo), c.currentData())
        s.set(SI.CHAVE_SEG, self.c_out_seg.isChecked())
        s.set(SI.CHAVE_TABELAS, self.c_out_tab.isChecked())
        s.set(SI.CHAVE_OVERLAY, self.c_out_ovl.isChecked())
        s.set(SI.CHAVE_DESTINOS, _marcados(self.l_out_dest))
        s.set(SI.CHAVE_APAGAR, self.c_out_apagar.currentData() or SI.MANTER)
        s.set(TS.CHAVE_AUTO, self.c_seg_auto.isChecked())
        s.set(TS.CHAVE_EXAME_CONTEM, self.e_seg_exame.text().strip())
        s.set(TS.CHAVE_MODALIDADES, [m for m, c in (("CT", self.c_seg_ct), ("MR", self.c_seg_mr)) if c.isChecked()])
        s.set(TS.CHAVE_PRIOR_CT, self.e_seg_ct.text().strip())
        s.set(TS.CHAVE_PRIOR_MR, self.e_seg_mr.text().strip())
        s.set(TS.CHAVE_ESPESSURA, round(self.s_seg_esp.value(), 2))
        s.set(TS.CHAVE_MIN_CORTES, self.s_seg_min.value())
        s.set(TS.CHAVE_ESTRUTURAS, [self.l_seg_estr.item(k).data(Qt.UserRole) for k in range(self.l_seg_estr.count())
                                    if self.l_seg_estr.item(k).checkState() == Qt.Checked] or list(TS.PADRAO))
        s.set(TS.CHAVE_RAPIDO, self.c_seg_rapido.isChecked())
        s.set(TS.CHAVE_COUINAUD, self.c_seg_couinaud.isChecked())
        s.set(TS.CHAVE_DESTINOS, _marcados(self.l_seg_dest))
        s.set(COL.CHAVE_AUTO, self.c_col_auto.isChecked())
        s.set(COL.CHAVE_EXAME_CONTEM, self.e_col_exame.text().strip())
        s.set(COL.CHAVE_MODALIDADES, [m for m, c in (("CT", self.c_col_ct), ("MR", self.c_col_mr)) if c.isChecked()])
        s.set(COL.CHAVE_PRIOR_CT, self.e_col_ct.text().strip())
        s.set(COL.CHAVE_PRIOR_MR, self.e_col_mr.text().strip())
        s.set(COL.CHAVE_ESPESSURA, round(self.s_col_esp.value(), 2))
        s.set(COL.CHAVE_MIN_CORTES, self.s_col_min.value())
        s.set(COL.CHAVE_ESTACOES, self.c_col_estacoes.isChecked())
        s.set(COL.CHAVE_DESTINOS, _marcados(self.l_col_dest))
        if COL.MEDIR_DISPONIVEL:
            s.set(COL.CHAVE_MEDIR, self.c_col_medir.isChecked())
            s.set(COL.CHAVE_SEQUENCIAS, int(self.cb_col_seq.currentData() or 1))
        s.set(CF.CHAVE_AUTO, self.c_cef_auto.isChecked())
        s.set(CF.CHAVE_EXAME_CONTEM, self.e_cef_exame.text().strip())
        s.set(CF.CHAVE_PRIOR_CT, self.e_cef_ct.text().strip())
        s.set(CF.CHAVE_ESPESSURA, round(self.s_cef_esp.value(), 2))
        s.set(CF.CHAVE_MIN_CORTES, self.s_cef_min.value())
        s.set(CF.CHAVE_DESTINOS, _marcados(self.l_cef_dest))
        s.set(NE.CHAVE_AUTO, self.c_neu_auto.isChecked())
        s.set(NE.CHAVE_EXAME_CONTEM, self.e_neu_exame.text().strip())
        s.set(NE.CHAVE_MODALIDADES, [m for m, c in (("MR", self.c_neu_mr), ("CT", self.c_neu_ct)) if c.isChecked()])
        s.set(NE.CHAVE_PRIOR_MR, self.e_neu_mr.text().strip())
        s.set(NE.CHAVE_PRIOR_CT, self.e_neu_ct.text().strip())
        s.set(NE.CHAVE_ESPESSURA, round(self.s_neu_esp.value(), 2))
        s.set(NE.CHAVE_MIN_CORTES, self.s_neu_min.value())
        s.set(NE.CHAVE_DESTINOS, _marcados(self.l_neu_dest))
        s.set(LN.CHAVE_AUTO, self.c_lin_auto.isChecked())
        s.set(LN.CHAVE_EXAME_CONTEM, self.e_lin_exame.text().strip())
        s.set(LN.CHAVE_PRIOR_CT, self.e_lin_ct.text().strip())
        s.set(LN.CHAVE_ESPESSURA, round(self.s_lin_esp.value(), 2))
        s.set(LN.CHAVE_MIN_CORTES, self.s_lin_min.value())
        s.set(LN.CHAVE_DESTINOS, _marcados(self.l_lin_dest))
        s.set(IMP.CHAVE, self.c_imp_auto.isChecked())
        s.set(DCE.CHAVE_AUTO, self.c_dce_auto.isChecked())
        s.set(DCE.CHAVE_MIN_PCT, round(self.s_dce_min.value(), 1))
        s.set(DCE.CHAVE_SUBTRACOES, self.c_dce_sub.isChecked())
        s.set(DCE.CHAVE_GRADE, round(self.s_dce_grade.value(), 0))
        s.set(DCE.CHAVE_DESTINOS, _marcados(self.l_dce_dest))
        s.set(MA.CHAVE, self.c_mama_auto.isChecked())
        s.set(MA.CHAVE_ABRIR, self.c_mama_abrir.isChecked())
        s.set(MA.CHAVE_SEM_CONFERIR, self.c_mama_sem.isChecked())
        s.set(MA.CHAVE_DESTINOS, _marcados(self.l_mama_dest))
        s.set(IMP.CHAVE_ANTERIORES, self.c_imp_ant.isChecked())
        s.set(IMP.CHAVE_SO_COM_MARCA, self.r_imp_marca.isChecked())
        s.set(IMP.CHAVE_SALVAR_BOTAO, self.c_imp_botao.isChecked())
        s.set(IMP.CHAVE_DESTINOS, _marcados(self.l_imp_dest))
