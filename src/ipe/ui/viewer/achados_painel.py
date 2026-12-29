"""Achados de IA (0.99.46): a lista revisável do que as IAs apontaram no exame.

Uma linha por achado: rótulo, tipo, local, números, estado e quem revisou. Clicar leva o quadro ativo
(ou o que mostra a série usada pela IA) até o achado, com o cursor 3D em cima. Botões:

- **Confirmar**, **Descartar**, **Voltar a sugerido**;
- **Corrigir…**: o médico troca os números (diâmetro, volume, consistência…); fica "corrigido" e
  o laudo leva os números dele;
- **Acompanhar como lesão**: o achado confirmado vira uma lesão do acompanhamento, com uma medida
  (círculo do diâmetro, e o volume) no corte do achado — e daí entra no seguimento e no tempo de
  duplicação;
- **Mandar ao laudo**: só os confirmados e corrigidos.

Não é modal. Uma por aba.
"""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from ipe.ai import achados as AC
from ipe.ai import ferramentas as FE
from ipe.core.i18n import tr

log = logging.getLogger(__name__)

COLUNAS = ["IA", "Achado", "Local", "Medidas", "Classificação", "Estado", "Revisão"]   # 0.100.195: + IA


def _usuario() -> str:
    from ipe.auth import session as S
    try:
        s = S.get()
        return s.full_name or s.username
    except Exception:  # noqa: BLE001
        return ""


def _modulo(ferramenta: str):
    try:
        return FE.modulo(ferramenta)
    except Exception:  # noqa: BLE001
        return None


def carregar_outros(tab, repo, exames) -> tuple[dict, list]:
    """(datas dos exames do paciente, achados de nódulo já revisados neles) — 0.99.62."""
    datas: dict[str, str] = {}
    outros: list[dict] = []
    for uid in exames:
        datas[uid] = ((getattr(tab, "study_infos", {}) or {}).get(uid) or {}).get("study_date", "") or ""
    try:
        rows = repo.other_studies_same_patient(tab.study_uid)
    except Exception:  # noqa: BLE001
        rows = []
    uids = set(exames)
    for r in rows:
        datas.setdefault(r.study_uid, r.study_date or "")
        if "CT" in (r.modalities or "").upper():
            uids.add(r.study_uid)
    for uid in uids:
        try:
            lista = repo.achados(uid, "nodulos")
        except Exception:  # noqa: BLE001
            lista = []
        outros += [a for a in lista if a["estado"] in AC.VALEM]
    return datas, outros


def correspondencia(repo, a: dict, outros: list, datas: dict) -> dict | None:
    if a is None or a.get("ferramenta") != "nodulos":
        return None
    from ipe.imaging import nodulo_clique as NC
    c = NC.correspondente(repo, a, [b for b in outros if b["id"] != a["id"]], datas)
    if c is not None:
        b = c["achado"]
        c["crescimento"] = NC.crescimento(b, a, datas.get(b["study_uid"], ""), datas.get(a["study_uid"], ""))
    return c


class CorrigirDialog(QDialog):
    """Os números do achado, editáveis. Volta {chave: valor} só do que mudou."""

    def __init__(self, achado: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Corrigir {achado.get('rotulo', '')}")
        self.achado = achado
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.campos = {}
        nums = AC.numeros_validos(achado)
        for k, d in (achado.get("numeros") or {}).items():
            if isinstance(d.get("v"), (list, tuple)):
                continue
            e = QLineEdit("" if nums[k].get("v") is None else str(nums[k]["v"]))
            form.addRow(f"{tr(d.get('n', k))} ({d.get('u', '')}):" if d.get("u") else f"{tr(d.get('n', k))}:", e)
            self.campos[k] = e
        self.nota = QLineEdit(achado.get("nota", ""))
        form.addRow("Observação:", self.nota)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def valores(self) -> dict:
        out = dict(self.achado.get("corrigidos") or {})
        for k, e in self.campos.items():
            orig = (self.achado.get("numeros") or {}).get(k, {}).get("v")
            txt = e.text().strip()
            if isinstance(orig, (int, float)) and not isinstance(orig, bool):
                try:
                    v = float(txt.replace(",", "."))
                except ValueError:
                    continue
                if orig is None or abs(v - float(orig)) > 1e-9:
                    out[k] = v
                else:
                    out.pop(k, None)
            elif txt != (orig or ""):
                out[k] = txt
            else:
                out.pop(k, None)
        return out


class AchadosPainel(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent or tab, Qt.Window)
        self.tab = tab
        self.repo = tab.repo
        self.setWindowTitle("Achados de IA")
        self.resize(820, 460)
        self.achados: list[dict] = []
        lay = QVBoxLayout(self)
        topo = QHBoxLayout()
        topo.addWidget(QLabel("Mostrar:"))
        self.c_filtro = QComboBox()
        self.c_filtro.addItem("Todos", "")
        for e, nome in AC.ESTADOS.items():
            self.c_filtro.addItem(nome, e)
        self.c_filtro.currentIndexChanged.connect(self.recarregar)
        topo.addWidget(self.c_filtro)
        topo.addWidget(QLabel("IA:"))                     # 0.100.195: filtrar pela IA de onde veio o achado
        self.c_ia = QComboBox()
        self.c_ia.addItem("Todas", "")
        self.c_ia.currentIndexChanged.connect(self.recarregar)
        topo.addWidget(self.c_ia)
        b_atu = QPushButton("Atualizar")
        b_atu.clicked.connect(self.recarregar)
        topo.addWidget(b_atu)
        topo.addStretch(1)
        self.l_conta = QLabel("")
        topo.addWidget(self.l_conta)
        lay.addLayout(topo)
        self.t = QTableWidget(0, len(COLUNAS))
        self.t.setHorizontalHeaderLabels(COLUNAS)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.setSelectionMode(QAbstractItemView.SingleSelection)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.itemSelectionChanged.connect(self._escolheu)
        self.t.cellDoubleClicked.connect(self._duplo_clique)
        from ipe.ui.tabelas import colunas_ajustaveis
        colunas_ajustaveis(self.t)
        lay.addWidget(self.t, 1)
        self.l_origem = QLabel("")
        self.l_origem.setWordWrap(True)
        self.l_origem.setStyleSheet("color:#8b949e")
        lay.addWidget(self.l_origem)
        self.l_escalas = QLabel("")                    # 0.100.87: a classificação sugerida, em tabela
        self.l_escalas.setTextFormat(Qt.RichText)
        self.l_escalas.hide()
        lay.addWidget(self.l_escalas)
        bt = QHBoxLayout()
        self.b_ir = QPushButton("Ir até")
        self.b_ir.clicked.connect(self.ir_ate)
        self.b_conf = QPushButton("Confirmar")
        self.b_conf.clicked.connect(self.confirmar)
        self.b_corr = QPushButton("Corrigir…")
        self.b_corr.clicked.connect(self.corrigir)
        self.b_desc = QPushButton("Descartar")
        self.b_desc.clicked.connect(self.descartar)
        self.b_volta = QPushButton("Voltar a sugerido")
        self.b_volta.clicked.connect(self.voltar_a_sugerido)
        self.b_les = QPushButton("Acompanhar como lesão")
        self.b_les.setToolTip("O achado confirmado vira uma lesão do acompanhamento, com a medida no corte dele")
        self.b_les.clicked.connect(self.acompanhar)
        self.b_bio = QPushButton("Altura e peso…")                    # 0.99.80
        self.b_bio.setToolTip("Altura, peso e sexo do paciente: refazem o índice muscular, o IMC e as referências "
                              "da composição corporal, sem rodar a IA de novo")
        self.b_bio.clicked.connect(self.altura_e_peso)
        self.b_laudo = QPushButton("Mandar ao laudo")
        self.b_laudo.setToolTip("Só os confirmados e os corrigidos: nada vai sozinho ao laudo")
        self.b_laudo.clicked.connect(self.mandar_ao_laudo)
        for b in (self.b_ir, self.b_conf, self.b_corr, self.b_desc, self.b_volta, self.b_les, self.b_bio):
            bt.addWidget(b)
        bt.addStretch(1)
        bt.addWidget(self.b_laudo)
        lay.addLayout(bt)
        self.recarregar()

    # ------------------------------------------------------------ dados
    def exames(self) -> list[str]:
        return list(getattr(self.tab, "study_order", None) or [self.tab.study_uid])

    def recarregar(self) -> None:
        todos = []
        for uid in self.exames():
            try:
                todos += self.repo.achados(uid)
            except Exception:  # noqa: BLE001
                log.exception("ler os achados de IA")
        self.todos = todos
        self._carregar_outros()
        filtro = self.c_filtro.currentData()
        self._encher_ias(todos)
        ia = self.c_ia.currentData()
        self.achados = [a for a in todos if (not filtro or a["estado"] == filtro)
                        and (not ia or a.get("ferramenta") == ia)]
        sel = self.atual()
        self.t.setRowCount(len(self.achados))
        for r, a in enumerate(self.achados):
            mod = _modulo(a["ferramenta"])
            chaves = getattr(mod, "CHAVES", None)
            nums = AC.numeros_validos(a)
            medidas = " · ".join(AC._fmt(nums[k]) for k in [k for k in (chaves or list(nums))
                                                             if k in nums and k != "classificacao"][:3])
            classe = ""
            fn = getattr(mod, "resultado_do_achado", None)       # 0.100.87: a classificação sugerida
            if fn is not None:
                try:
                    classe = fn(a) or ""
                except Exception:  # noqa: BLE001
                    log.debug("classificação do achado", exc_info=True)
            from ipe.ai.texto_tabela import numeros            # 0.100.185: decimal do idioma ("10.4 %" em inglês)
            cels = [self.nome_da_ia(a.get("ferramenta", "")), f"{a['rotulo']} {tr(a['tipo'])}".strip(),
                    tr(a.get("local", "")), numeros(medidas), tr(classe),
                    tr(AC.ESTADOS.get(a["estado"], a["estado"])), tr(AC.quem_e_quando(a))]
            for c, txt in enumerate(cels):
                it = QTableWidgetItem(txt)
                if c == 5:
                    it.setForeground(QBrush(QColor(AC.CORES.get(a["estado"], "#ccc"))))
                if c == 3:
                    it.setToolTip(tr(AC.texto_dos_numeros(a)))
                if c == 0:
                    it.setToolTip(tr(self.nome_da_ia(a.get("ferramenta", ""), longo=True)))
                self.t.setItem(r, c, it)
        self.t.resizeColumnsToContents()
        n = AC.contagem(todos)
        self.l_conta.setText(tr(f"{len(todos)} achado(s): {n['sugerido']} sugerido(s), {n['confirmado']} "
                                f"confirmado(s), {n['corrigido']} corrigido(s), {n['descartado']} descartado(s)"))
        if sel is not None:
            for r, a in enumerate(self.achados):
                if a["id"] == sel["id"]:
                    self.t.selectRow(r)
        self._escolheu()

    _TITULOS: dict | None = None

    def nome_da_ia(self, ferramenta: str, longo: bool = False) -> str:
        """O nome da IA de onde veio o achado: curto na coluna (até o primeiro parêntese ou travessão), inteiro na dica."""
        if AchadosPainel._TITULOS is None:
            try:
                from ipe.ai.linha_do_tempo import titulos_de_fabrica
                AchadosPainel._TITULOS = titulos_de_fabrica()
            except Exception:  # noqa: BLE001
                AchadosPainel._TITULOS = {}
        t = AchadosPainel._TITULOS.get(ferramenta) or ferramenta or "IA"
        if longo:
            return t
        import re as _re
        return tr(_re.split(r" \(| — |: ", tr(t))[0])

    def _encher_ias(self, todos: list) -> None:
        atual = self.c_ia.currentData()
        tipos = sorted({a.get("ferramenta", "") for a in todos if a.get("ferramenta")}, key=self.nome_da_ia)
        if [self.c_ia.itemData(i) for i in range(1, self.c_ia.count())] == tipos:
            return
        self.c_ia.blockSignals(True)
        self.c_ia.clear()
        self.c_ia.addItem(tr("Todas"), "")
        for f in tipos:
            self.c_ia.addItem(self.nome_da_ia(f), f)
        i = self.c_ia.findData(atual)
        self.c_ia.setCurrentIndex(max(i, 0))
        self.c_ia.blockSignals(False)

    # ------------------------------------------------------------ o mesmo nódulo em outro exame (0.99.62)
    def _carregar_outros(self) -> None:
        self.datas, self.outros = carregar_outros(self.tab, self.repo, self.exames())
        self._corr: dict[int, dict | None] = {}

    def correspondencia(self, a: dict) -> dict | None:
        """{achado, distancia, como, crescimento} do mesmo nódulo num exame anterior, ou None."""
        if a is None:
            return None
        cache = getattr(self, "_corr", None)
        if cache is None:
            cache = self._corr = {}
        if a["id"] not in cache:
            cache[a["id"]] = correspondencia(self.repo, a, self.outros, self.datas)
        return cache[a["id"]]

    def atual(self) -> dict | None:
        r = self.t.currentRow() if hasattr(self, "t") else -1
        return self.achados[r] if 0 <= r < len(getattr(self, "achados", [])) else None

    def escolher(self, achado_id: int) -> bool:
        for r, a in enumerate(self.achados):
            if a["id"] == achado_id:
                self.t.selectRow(r)
                return True
        return False

    def _escolheu(self) -> None:
        a = self.atual()
        tem = a is not None
        for b in (self.b_ir, self.b_conf, self.b_corr, self.b_desc, self.b_volta):
            b.setEnabled(tem)
        self.b_les.setEnabled(tem and a["estado"] in AC.VALEM and not a.get("lesao_id"))
        self.b_bio.setVisible(any(x.get("ferramenta") == "composicao" for x in getattr(self, "todos", [])))
        self.b_bio.setEnabled(any(x.get("ferramenta") == "composicao" for x in getattr(self, "todos", [])))
        self.b_laudo.setEnabled(any(x["estado"] in AC.VALEM for x in getattr(self, "todos", [])))
        if a is None:
            self.l_origem.setText("")
            self.l_escalas.hide()
            return
        txt = f"{a.get('modelo', '')} {a.get('versao', '')}".strip()
        linhas = []
        mod = _modulo(a.get("ferramenta", ""))
        res_fn = getattr(mod, "resultado_do_achado", None)
        resultado = res_fn(a) if res_fn is not None else None
        if resultado:                                  # 0.99.80: o resultado da esteatose, em destaque
            linhas.append(tr("Resultado") + ": " + tr(resultado))
        linhas.append(tr(f"{txt} — {a.get('elegibilidade', '')}" if txt else a.get("elegibilidade", "")))
        esc_fn = getattr(mod, "escalas_do_achado", None)       # 0.100.87: a tabela das escalas (como na BAC)
        escalas = esc_fn(a) if esc_fn is not None else []
        if escalas:
            import html
            linhas_t = "".join(f"<tr><td><b>{html.escape(tr(n))}</b>&nbsp;&nbsp;</td><td>{html.escape(tr(v))}</td></tr>"
                               for n, v, _d in escalas)
            self.l_escalas.setText("<b>" + html.escape(tr("Classificação sugerida")) + "</b> <span style='color:gray'>("
                                   + html.escape(tr("pelos números — confira; passe o mouse para ver de onde vem cada "
                                                    "uma")) + ")</span>" + f"<table>{linhas_t}</table>")
            self.l_escalas.setToolTip("\n\n".join(f"{tr(n)}: {tr(d)}" for n, _v, d in escalas))
            self.l_escalas.show()
        else:
            self.l_escalas.hide()
        c = self.correspondencia(a)
        if c is not None:
            b, cr = c["achado"], c["crescimento"]
            partes = "; ".join(tr(x) for x in cr.get("lista") or []) or tr(cr["partes"])
            linhas.append(tr(f"Mesmo nódulo que {b['rotulo']} de {cr['quando']} ({tr(c['como'])}, "
                             f"{c['distancia']:.0f} mm): {partes}."))
        self.l_origem.setText("\n".join(x for x in linhas if x))

    # ------------------------------------------------------------ ações
    def _quadro(self, a: dict):
        vps = [v for v in self.tab._shown() if v.frames]
        da_serie = [v for v in vps if v.series_uid == a.get("series_uid")]
        if da_serie:
            return da_serie[0]
        ativo = getattr(self.tab, "active", None)
        if ativo is not None and ativo.frames:
            return ativo
        return vps[0] if vps else None

    def ir_ate(self) -> bool:
        a = self.atual()
        if a is None or not a.get("posicao"):
            return False
        p = np.asarray(a["posicao"], float)
        vp = self._quadro(a)
        if vp is None:
            return False
        ok = vp.go_to_point(p)
        vp.cursor_point = p
        vp.update()
        try:
            self.tab._on_cursor_moved(vp, p)
        except Exception:  # noqa: BLE001
            pass
        if not ok:
            self.tab.status_message.emit(tr("O quadro ativo não passa por este achado: abra a série que a IA usou."))
        return ok

    def _duplo_clique(self, *_a) -> None:
        self.ir_ate()

    def confirmar(self) -> dict | None:
        return self.marcar("confirmado")

    def descartar(self) -> dict | None:
        return self.marcar("descartado")

    def voltar_a_sugerido(self) -> dict | None:
        return self.marcar("sugerido")

    def marcar(self, estado: str) -> dict | None:
        a = self.atual()
        if a is None:
            return None
        novo = self.repo.revisar_achado(a["id"], estado, _usuario())
        self._resumo_do_figado(novo)
        self.recarregar()
        return novo

    def _resumo_do_figado(self, achado: dict | None) -> None:
        """0.100.102: revisar um achado do fígado refaz o resumo (OT) no exame."""
        if not achado or achado.get("ferramenta") != "figado_rm":
            return
        from ipe.ai import figado_resumo as FR
        if FR.depois_de_revisar(self.repo, getattr(self.repo, "db", None), getattr(self.tab, "storage_root", None),
                                achado):
            try:
                self.tab.recarregar_series()
            except Exception:  # noqa: BLE001
                pass

    def corrigir(self) -> dict | None:
        a = self.atual()
        if a is None:
            return None
        d = CorrigirDialog(a, self)
        if d.exec() != QDialog.Accepted:
            return None
        return self.aplicar_correcao(a, d.valores(), d.nota.text())

    def aplicar_correcao(self, a: dict, valores: dict, nota: str = "") -> dict | None:
        novo = self.repo.revisar_achado(a["id"], "corrigido" if valores else "confirmado", _usuario(),
                                        corrigidos=valores, nota=nota)
        self._resumo_do_figado(novo)
        self.recarregar()
        return novo

    def altura_e_peso(self) -> bool:
        """0.99.80: altura, peso e sexo do exame; refaz os números de L3 (índice, IMC, referências)."""
        from ipe.ai import biometria as B
        from ipe.ai import composicao as CP
        from ipe.ui.biometria_dialog import BiometriaDialog
        a = self.atual()
        if a is None or a.get("ferramenta") != "composicao":
            a = next((x for x in self.todos if x.get("ferramenta") == "composicao"), None)
        if a is None:
            return False
        uid = a["study_uid"]
        path = None
        try:
            vp = self._quadro(a)
            f = vp.current_frame() if vp is not None else None
            path = getattr(f, "path", None)
        except Exception:  # noqa: BLE001
            path = None
        settings = getattr(self.tab, "settings", None)
        d = BiometriaDialog(B.ler(self.repo, uid, path), self,
                            perguntar=bool(CP.config(settings, CP.CHAVE_PERGUNTAR)))
        if d.exec() != QDialog.Accepted:
            return False
        return self.aplicar_biometria(uid, d.valores(), d.perguntar())

    def aplicar_biometria(self, study_uid: str, v: dict, perguntar: bool | None = None) -> bool:
        from ipe.ai import biometria as B
        from ipe.ai import composicao as CP
        B.guardar(self.repo, study_uid, v.get("altura_m"), v.get("peso_kg"), v.get("sexo"))
        settings = getattr(self.tab, "settings", None)
        if perguntar is not None and settings is not None and bool(CP.config(settings, CP.CHAVE_PERGUNTAR)) != perguntar:
            settings.set(CP.CHAVE_PERGUNTAR, perguntar)
            settings.save()
        mudou = False
        for x in self.repo.achados(study_uid, "composicao"):
            if x.get("tipo") != CP.TIPO_L3:
                continue
            nums, eleg = CP.atualizar_biometria(x, v.get("altura_m"), v.get("peso_kg"), v.get("sexo"))
            self.repo.atualizar_numeros_achado(x["id"], nums, eleg)
            mudou = True
        self.recarregar()
        return mudou

    def acompanhar(self) -> int | None:
        """O achado confirmado vira lesão do acompanhamento, com um círculo do diâmetro no corte dele."""
        a = self.atual()
        if a is None or a["estado"] not in AC.VALEM:
            return None
        from ipe.imaging import measure as M
        from ipe.ui.viewer.lesion_panel import patient_key
        vp = self._quadro(a)
        pid = patient_key(self.tab.study_infos.get(a["study_uid"]) or self.tab.study_info)
        if vp is None or not pid or not a.get("posicao"):
            QMessageBox.information(self, "Achados de IA", "Sem quadro com a série do achado ou sem identificação "
                                                           "do paciente.")
            return None
        p = np.asarray(a["posicao"], float)
        if not vp.go_to_point(p, tolerance_mm=5.0):
            QMessageBox.information(self, "Achados de IA", "O quadro não passa por este achado: abra a série que "
                                                           "a IA usou e tente de novo.")
            return None
        uvd = vp.patient_to_pixel(p)
        nums = AC.numeros_validos(a)
        diam = nums.get("diametro_mm", {}).get("v") or nums.get("medio_mm", {}).get("v") or 5.0
        rs, cs = vp._spacing()
        rx, ry = float(diam) / 2 / cs, float(diam) / 2 / rs
        u, v = uvd[0], uvd[1]
        nome = f"{a.get('rotulo', '')} (IA)".strip()
        c = self.correspondencia(a)
        anterior = c["achado"] if c is not None and c["achado"].get("lesao_id") else None
        existente = None
        if anterior is not None:            # 0.99.62: o mesmo nódulo já acompanhado: a medida entra na mesma lesão
            existente = next((le for le in self.repo.lesions(pid) if le["id"] == anterior["lesao_id"]), None)
        if existente is not None:
            lid, nome = existente["id"], existente["name"]
        else:
            lid = self.repo.save_lesion({"patient_id": pid, "name": nome, "location": a.get("local", ""),
                                         "kind": "target", "data": {"achado_ia": a["id"]}})
        f = vp.current_frame()
        ann = M.Annotation("ellipse", vp.frame_key(), [(u - rx, v - ry), (u + rx, v + ry)],
                           study_uid=vp.study_uid, series_uid=(f.series_uid if f is not None else vp.series_uid),
                           meta={"achado_ia": a["id"]})
        vp.annotations.append(ann)
        vp.link_lesion(ann, lid, nome)
        vol = nums.get("volume_mm3", {}).get("v")
        if vol is not None:
            ann.meta["ml"] = round(float(vol) / 1000.0, 4)
            vp._store("save", ann)
        self.repo.revisar_achado(a["id"], a["estado"], a.get("revisor") or _usuario(), lesao_id=lid)
        try:
            self.tab.refresh_lesions()
        except Exception:  # noqa: BLE001
            pass
        self.recarregar()
        if existente is not None:
            partes = "; ".join(tr(x) for x in c["crescimento"].get("lista") or []) or tr(c["crescimento"]["partes"])
            self.tab.status_message.emit(tr(f"O nódulo {a.get('rotulo', '')} entrou na lesão “{nome}”, que já vinha sendo "
                                            f"acompanhada: {partes}."))
        else:
            self.tab.status_message.emit(tr(f"{nome} entrou no acompanhamento de lesões."))
        return lid

    def texto_do_laudo(self) -> str:
        partes = []
        por_ferramenta: dict[str, list] = {}
        for a in self.todos:
            por_ferramenta.setdefault(a["ferramenta"], []).append(a)
        for ferr, lista in por_ferramenta.items():
            if ferr in AC.NAO_VAO_AO_LAUDO:             # 0.100.198: controle de qualidade (posicionamento)
                continue
            mod = _modulo(ferr)
            fr = getattr(mod, "frase", None)
            if ferr == "nodulos" and fr is not None:
                fr = self._frase_com_crescimento(fr)
            proprio = getattr(mod, "laudo", None)          # 0.99.88: a ferramenta monta o texto (totais refeitos)
            txt = proprio(lista) if callable(proprio) else AC.texto_do_laudo(lista, fr)
            if txt:
                partes.append(txt)
        return "\n".join(partes)

    def _frase_com_crescimento(self, fr):
        def f(a: dict) -> str:
            base = fr(a)
            c = self.correspondencia(a)
            if c is None:
                return base
            cr = c["crescimento"]
            extra = f"Em relação ao exame de {cr['quando']} ({c['achado']['rotulo']}): {cr['partes']}."
            return (base.rstrip() + " " + extra).strip()
        return f

    def mandar_ao_laudo(self) -> bool:
        txt = self.texto_do_laudo()
        if not txt:
            QMessageBox.information(self, "Achados de IA", "Nenhum achado confirmado ou corrigido: nada vai ao "
                                                           "laudo sem revisão.")
            return False
        ok = False
        try:
            ok = bool(self.tab.append_to_report(txt))
        except Exception:  # noqa: BLE001
            log.exception("mandar os achados ao laudo")
        if not ok:
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(txt)
            self.tab.status_message.emit(tr("Sem laudo aberto: o texto foi copiado."))
        return ok


def abrir(tab, achado_id: int | None = None) -> AchadosPainel:
    p = getattr(tab, "achados_painel", None)
    try:
        vivo = p is not None and p.isVisible() is not None
    except RuntimeError:
        vivo = False
    if not vivo:
        p = AchadosPainel(tab)
        tab.achados_painel = p
    else:
        p.recarregar()
    p.show()
    p.raise_()
    if achado_id is not None:
        p.escolher(achado_id)
    return p
