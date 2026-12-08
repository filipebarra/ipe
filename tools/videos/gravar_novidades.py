r"""Clipes do site das novidades da 0.100.178–0.100.179, gravados do próprio Ipê sem janela (Qt offscreen) e, no
Ipê Web, por um navegador sem tela (Playwright).

- ortopedia   eixos do membro inferior por pontos guiados, numa panorâmica sintética (`fantoma_membro.py`)
- ia_dataset  Exportar ▸ Para treinar IA (nnU-Net e COCO) e a pasta que sai
- ia_modelos  um modelo de IA externo (local) rodando pelo botão IA e o resultado sobre a TC
- aovivo      Ipê Web: compartilhar ao vivo — quem apresenta à esquerda, o convidado à direita

Os exames são os de exemplo do Ipê (fantomas sintéticos), com o nome trocado para EXEMPLO^….

Uso:  python tools/videos/gravar_novidades.py en|pt|es [clipe ...]
Saída: site/media/clipes/<língua>/<clipe>.mp4 e o pôster .jpg (1280×768, 20 qps, H.264, sem som).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["IPE_SEM_GITHUB"] = "1"
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(Path(__file__).parent))

import numpy as np  # noqa: E402

from gravar_odonto import ALTURA, GRAV_A, GRAV_L, LARGURA, QPS, Gravador, esperar  # noqa: E402

TEXTOS = {
    "apresenta": {"pt": "Quem apresenta", "en": "Presenter", "es": "Quien presenta"},
    "convidado": {"pt": "Convidado (segue a tela)", "en": "Guest (follows the screen)",
                  "es": "Invitado (sigue la pantalla)"},
}


# ================================================================== exames de exemplo
def exames_de_exemplo(pasta: Path) -> Path:
    """Os exames de exemplo do Ipê, com o nome do paciente trocado para EXEMPLO^…, e a panorâmica sintética."""
    import pydicom

    from ipe.core.sample_data import make_sample_data
    import fantoma_membro as FM
    make_sample_data(pasta)
    for f in pasta.rglob("*.dcm"):
        ds = pydicom.dcmread(f)
        nome = str(ds.PatientName).split("^")
        ds.PatientName = "EXEMPLO^" + (nome[1] if len(nome) > 1 else "Paciente")
        ds.save_as(f, enforce_file_format=True)
    FM.gravar(pasta / "membro")
    return pasta


class Sessao:
    def __init__(self, lingua: str, exames: Path):
        home = Path(tempfile.mkdtemp(prefix="ipe_videos_"))
        os.environ["DICOMVIEWER_HOME"] = str(home)
        from ipe.core import i18n
        i18n.load({"pt": "pt-BR"}.get(lingua, lingua))
        from ipe.ui import qt_i18n
        qt_i18n.install()
        from PySide6.QtWidgets import QApplication, QMessageBox
        self.app = QApplication.instance() or QApplication(sys.argv)
        self.avisos: list[str] = []
        QMessageBox.information = staticmethod(lambda *a, **k: self.avisos.append(a[2] if len(a) > 2 else "")
                                               or QMessageBox.Ok)
        QMessageBox.warning = staticmethod(lambda *a, **k: self.avisos.append(a[2] if len(a) > 2 else "")
                                           or QMessageBox.Ok)
        from ipe.auth import session as S
        S.set_current(S.UserSession())
        from ipe.core.config import Settings, get_paths
        from ipe.db.repository import Repository
        from ipe.db.session import Database
        from ipe.importer.scanner import Importer
        from ipe.importer.thumbnails import generate_thumbnails
        self.paths = get_paths()
        self.db = Database(self.paths.database)
        self.repo = Repository(self.db)
        self.settings = Settings(self.paths.settings_file)
        self.settings.set("ui.confirmar_sair", False)
        r = Importer(self.db, self.paths.storage).import_paths([exames])
        generate_thumbnails(self.repo, r.new_series)
        from ipe.ui.main_window import MainWindow
        self.w = MainWindow(self.paths, self.settings, repo=self.repo, db=self.db)
        self.w.resize(GRAV_L, GRAV_A)
        self.w.show()
        esperar(self.app, 1.0)

    def abrir(self, accession: str):
        while self.w.tabs.count() > 1:
            self.w._close_tab(self.w.tabs.count() - 1)
            esperar(self.app, 0.2)
        uid = next(r.study_uid for r in self.repo.search_studies(limit=200) if r.accession == accession)
        self.w.open_study(uid)
        esperar(self.app, 1.5)
        tab = self.w.tabs.currentWidget()
        tab.set_layout(1, 1)
        esperar(self.app, 0.3)
        a = tab.viewports[0]
        tab._activate(a)
        esperar(self.app, 0.3)
        return tab, a


# ================================================================== pintar menus e janelas no quadro
class Gravador2(Gravador):
    """O gravador da odontologia, mais: janelas soltas (diálogos) pintadas sobre a tela e menus quaisquer."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.janelas: list = []

    def quadro(self) -> None:
        if not self.janelas:
            return super().quadro()
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QPainter
        img = self.w.grab().toImage()
        p = QPainter(img)
        for jan in self.janelas:
            pm = jan.grab()
            x = (img.width() - pm.width()) // 2
            y = max(40, (img.height() - pm.height()) // 2)
            p.fillRect(x + 6, y + 6, pm.width(), pm.height(), self._sombra())
            p.drawPixmap(QPoint(x, y), pm)
        p.end()
        img.save(str(self.pasta / f"{self.n:05d}.png"))
        self.n += 1

    @staticmethod
    def _sombra():
        from PySide6.QtGui import QColor
        return QColor(0, 0, 0, 110)

    def menu_com(self, menu, ancora, acoes: list, s: float = 1.4) -> None:
        """Mostra `menu` aberto em `ancora` (ponto da janela) com o caminho `acoes` em destaque; o último pode estar
        num submenu (o penúltimo é a ação do submenu)."""
        from PySide6.QtGui import QPainter, QPixmap
        menu.popup(self.w.mapToGlobal(ancora))
        esperar(self.app, 0.15)
        if callable(acoes):                    # menus que se refazem ao abrir: as ações só existem agora
            acoes = acoes()
        if len(acoes) == 1:
            menu.setActiveAction(acoes[0])
            esperar(self.app, 0.05)
            self.menu = (menu, ancora)
        else:
            a_sub, a_fim = acoes
            menu.setActiveAction(a_sub)
            self.menu = (menu, ancora)
            self.segurar(0.5)
            sub = a_sub.menu()
            geo = menu.actionGeometry(a_sub)
            sub.popup(menu.mapToGlobal(geo.topRight()))
            esperar(self.app, 0.15)
            sub.setActiveAction(a_fim)
            esperar(self.app, 0.05)
            pm1, pm2 = menu.grab(), sub.grab()
            junto = QPixmap(pm1.width() + pm2.width(), max(pm1.height(), geo.top() + pm2.height()))
            from PySide6.QtCore import Qt
            junto.fill(Qt.transparent)
            pa = QPainter(junto)
            pa.drawPixmap(0, 0, pm1)
            pa.drawPixmap(pm1.width(), geo.top(), pm2)
            pa.end()

            class _M:
                def grab(self_):
                    return junto
            self.menu = (_M(), ancora)
        self.segurar(s)
        self.menu = None
        if len(acoes) > 1:
            acoes[0].menu().hide()
        menu.hide()
        esperar(self.app, 0.1)

    def clique_px(self, vp, x: float, y: float, s: float = 0.6, real: bool = True) -> None:
        """Marca de clique no pixel (x, y) da imagem e, com `real`, o clique de verdade no quadro."""
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtTest import QTest
        q = vp.image_to_widget(QPointF(x, y)).toPoint()
        c = vp.mapTo(self.w, q)
        k = max(1, int(s * QPS))
        for i in range(k):
            self.marca = (c, i / k)
            esperar(self.app, 0.01)
            self.quadro()
            if real and i == k // 3:
                QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, q)
                QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, q)
        self.marca = None


def rotulo_web(pt: str, lingua: str) -> str:
    """O texto do Ipê Web no idioma (o dicionário de web/src/i18n.ts)."""
    if lingua == "pt":
        return pt
    import re
    src = (RAIZ / "web" / "src" / "i18n.ts").read_text(encoding="utf-8")
    m = re.search(r'^\s*' + re.escape(json.dumps(pt, ensure_ascii=False)) + r':\s*\[("(?:[^"\\]|\\.)*"),\s*("(?:[^"\\]|\\.)*")\]',
                  src, re.M)
    if not m:
        return pt
    return json.loads(m.group(1 if lingua == "en" else 2))


def _botao_de(tab, acao):
    from PySide6.QtWidgets import QToolButton
    return next(b for b in tab.findChildren(QToolButton) if b.menu() is not None and b.isVisible()
                and acao in b.menu().actions())


def _ancora(g, botao):
    from PySide6.QtCore import QPoint
    return botao.mapTo(g.w, QPoint(0, botao.height()))


# ================================================================== clipes do Ipê de mesa
def clipe_ortopedia(S, lingua):
    """Medidas ▸ Ortopedia ▸ Eixos do membro inferior, os 7 pontos guiados e os ângulos."""
    import fantoma_membro as FM
    tab, a = S.abrir("EXORTO1")
    a.fit()
    esperar(S.app, 0.3)
    g = Gravador2(S.w, S.app, "ortopedia", lingua)
    g.segurar(0.8)
    acao = tab.tool_actions["membro"]
    sub = next(x for x in tab.measure_menu.actions() if x.menu() is not None and acao in x.menu().actions())
    g.menu_com(tab.measure_menu, _ancora(g, tab.measure_button), [sub, acao])
    tab.set_left_tool("membro")
    esperar(S.app, 0.2)
    p = FM.PERNAS["D"]
    j = p["joelho"]
    pontos = [p["quadril"], j, (p["tornozelo"][0], p["tornozelo"][1] - 6),
              (j[0] + 26, 790), (j[0] - 26, 790),            # côndilos: medial (para dentro) e lateral
              (j[0] + 56, 808), (j[0] - 56, 808)]           # platô: borda medial e lateral
    for x, y in pontos:
        g.clique_px(a, x, y, 0.55)
        g.segurar(0.25)
    g.poster = g.n
    g.segurar(1.2)
    # o rótulo de perto: zoom no joelho
    from PySide6.QtCore import QPointF
    c0 = a.image_to_widget(QPointF(*j))
    centro = QPointF(a.width() / 2, a.height() / 2)
    for t in np.linspace(0, 1, int(0.8 * QPS)):
        t = float(t)
        z = 1.0 + 1.2 * t
        a.set_zoom_pan(z, (centro - c0) * z * t)
        esperar(S.app, 0.01)
        g.quadro()
    g.segurar(2.2)
    return g.salvar(poster=g.poster)


def _marcar_ct(S, uid_estudo):
    """Uma ROI nomeada no nódulo e uma régua, para o dataset ter máscara e coordenada."""
    repo = S.repo
    se = next(s for s in repo.series_for_study(uid_estudo) if s.modality == "CT")
    insts = sorted(repo.instances_for_series(se.series_uid), key=lambda i: i.get("instance_number") or 0)
    import pydicom
    zs = [(abs(float(pydicom.dcmread(i["path"], stop_before_pixels=True).ImagePositionPatient[2])), i) for i in insts]
    alvo = min(zs, key=lambda t: abs(t[0] - 0.0))[1]               # o nódulo fica no meio (z ≈ 0)
    sop = alvo["sop_uid"]
    nome = {"pt": "nódulo", "en": "nodule", "es": "nódulo"}[S.lingua]
    repo.save_annotation(db_id=None, study_uid=uid_estudo, series_uid=se.series_uid, sop_uid=sop, frame_index=0,
                         kind="ellipse", data=json.dumps({"points": [[171, 104], [189, 122]], "text": nome}))
    repo.save_annotation(db_id=None, study_uid=uid_estudo, series_uid=se.series_uid, sop_uid=sop, frame_index=0,
                         kind="line", data=json.dumps({"points": [[60, 128], [196, 128]]}))
    return se, sop


def clipe_ia_dataset(S, lingua):
    """Exportar ▸ Para treinar IA: a janela, o resumo e a pasta do dataset."""
    from PySide6.QtWidgets import QMessageBox, QTreeView, QFileSystemModel
    from ipe.exporter.core import ExportItem
    from ipe.ui.export_dialog import ExportDialog, mensagem_ia
    uid = next(r.study_uid for r in S.repo.search_studies(limit=200) if r.accession == "ACC1001")
    _marcar_ct(S, uid)
    mg = next(r.study_uid for r in S.repo.search_studies(limit=200)
              if any(x.modality == "MG" for x in S.repo.series_for_study(r.study_uid)))
    smg = next(x for x in S.repo.series_for_study(mg) if x.modality == "MG")
    im0 = S.repo.instances_for_series(smg.series_uid)[0]
    massa = {"pt": "massa", "en": "mass", "es": "masa"}[lingua]
    S.repo.save_annotation(db_id=None, study_uid=mg, series_uid=smg.series_uid, sop_uid=im0["sop_uid"], frame_index=0,
                           kind="polygon", data=json.dumps({"points": [[300, 380], [380, 360], [400, 440], [320, 460]],
                                                            "text": massa}))
    tab, a = S.abrir("ACC1001")
    a.go_to(len(a.frames) // 2)
    esperar(S.app, 0.4)
    g = Gravador2(S.w, S.app, "ia_dataset", lingua)
    g.segurar(1.0)
    destino = Path(tempfile.mkdtemp(prefix="dataset_")) / {"pt": "Documentos", "en": "Documents", "es": "Documentos"}[lingua]
    destino.mkdir()
    rot = {"pt": "2 exames selecionados", "en": "2 selected studies", "es": "2 estudios seleccionados"}[lingua]
    d = ExportDialog(S.repo, S.settings, [(rot, [ExportItem(uid), ExportItem(mg)])], S.w)
    d.show()
    esperar(S.app, 0.3)
    g.janelas = [d]
    g.segurar(0.9)
    d.r_ia.setChecked(True)
    esperar(S.app, 0.3)
    d.adjustSize()
    d.dest.setText(str(destino))
    esperar(S.app, 0.2)
    g.segurar(2.2)
    g.poster = g.n
    res = d.job()
    d.hide()
    caixa = QMessageBox(QMessageBox.Information, "Exportar", f"{mensagem_ia(res)}\n{res.dest}", QMessageBox.Ok, S.w)
    from ipe.ui import qt_i18n  # noqa: F401 — o título e o botão saem no idioma
    caixa.show()
    esperar(S.app, 0.2)
    g.janelas = [caixa]
    g.segurar(2.0)
    caixa.hide()
    modelo = QFileSystemModel()
    modelo.setRootPath(str(res.dest))
    arv = QTreeView()
    arv.setModel(modelo)
    arv.setRootIndex(modelo.index(str(res.dest)))
    arv.setHeaderHidden(True)
    for c in (1, 2, 3):
        arv.hideColumn(c)
    arv.resize(520, 430)
    arv.show()
    for _ in range(6):
        esperar(S.app, 0.5)
        for sub in res.dest.rglob("*"):
            if sub.is_dir():
                modelo.index(str(sub))
                arv.expand(modelo.index(str(sub)))
    esperar(S.app, 0.5)
    g.janelas = [arv]
    g.segurar(3.0)
    arv.hide()
    g.janelas = []
    return g.salvar(poster=g.poster)


MODELO_PULMAO = r"""
# Modelo de exemplo para o vídeo: pulmões por limiar e o nódulo (o que é denso dentro do pulmão).
import json, sys
from pathlib import Path
import numpy as np
import nibabel as nib
ent, sai = Path(sys.argv[1]), Path(sys.argv[2])
info = json.loads((ent / "info.json").read_text())
man = json.loads(Path("ipe-modelo.json").read_text())
nomes = info.get("rotulos_esperados") or {"1": "lungs", "2": "nodule"}
img = nib.load(str(ent / "imagem_0000.nii.gz"))
v = np.asarray(img.dataobj).astype(np.float32)          # (i, j, k)
print("IPE_PROGRESSO 20 ...", flush=True)
corpo = v > -300
dentro = np.zeros_like(corpo)
for k in range(v.shape[2]):
    for i in range(v.shape[0]):
        js = np.flatnonzero(corpo[i, :, k])
        if len(js):
            dentro[i, js[0]:js[-1] + 1, k] = True
pulmao = (v < -500) & dentro
print("IPE_PROGRESSO 60 ...", flush=True)
nod = np.zeros_like(pulmao)
meio = v.shape[0] // 2
for k in range(v.shape[2]):
    for j in range(v.shape[1]):
        for a, b in ((0, meio), (meio, v.shape[0])):
            iz = np.flatnonzero(pulmao[a:b, j, k])
            if len(iz) > 1:
                seg = slice(a + iz[0], a + iz[-1] + 1)
                nod[seg, j, k] = v[seg, j, k] > -300
lab = np.zeros(v.shape, np.uint8)
lab[pulmao] = 1
lab[nod] = 2
nib.save(nib.Nifti1Image(lab, img.affine), str(sai / "mascara.nii.gz"))
achados, medidas = [], []
if nod.any():
    i, j, k = np.argwhere(nod).T
    achados.append({"rotulo": nomes["2"], "probabilidade": 0.91,
                    "caixa": [int(i.min()) - 4, int(j.min()) - 4, int(k.min()), int(i.max()) + 4, int(j.max()) + 4,
                              int(k.max())]})
    ml = float(nod.sum()) * float(np.prod(img.header.get_zooms()[:3])) / 1000
    medidas.append({"nome": nomes["2"], "valor": round(ml, 2), "unidade": "mL"})
(sai / "achados.json").write_text(json.dumps({"achados": achados, "medidas": medidas,
                                              "resumo": man.get("descricao", "")}))
print("IPE_PROGRESSO 100 ...", flush=True)
"""


def clipe_ia_modelos(S, lingua):
    """Configurações ▸ CAD/IA ▸ Modelos externos (aceito e ligado) e o modelo rodando pelo botão IA."""
    from ipe.ai import externos as X
    from ipe.ui import modelos_externos as MX
    pasta = Path(tempfile.mkdtemp(prefix="modelo_video_"))
    (pasta / "modelo.py").write_text(MODELO_PULMAO, encoding="utf-8")
    nome = {"pt": "Pulmões e nódulos (exemplo)", "en": "Lungs and nodules (example)",
            "es": "Pulmones y nódulos (ejemplo)"}[lingua]
    (pasta / X.ARQ_MANIFESTO).write_text(json.dumps({
        "id": "pulmao-exemplo", "nome": nome, "versao": "0.1", "autor": "Ipê",
        "descricao": {"pt": "Exemplo para o vídeo: não é um modelo de verdade.",
                      "en": "Example for the video, not an actual model.",
                      "es": "Ejemplo para el video: no es un modelo real."}[lingua],
        "modalidades": ["CT"], "formato": "nifti",
        "comando": [sys.executable, "modelo.py", "{entrada}", "{saida}"],
        "rotulos": {"1": {"pt": "pulmões", "en": "lungs", "es": "pulmones"}[lingua],
                    "2": {"pt": "nódulo", "en": "nodule", "es": "nódulo"}[lingua]},
        "cores": {"1": [80, 170, 255], "2": [255, 90, 60]}}),
        encoding="utf-8")
    m = X.ler_manifesto(pasta)
    X.adicionar(S.settings, m)
    S.settings.set(X.CHAVE_LIGADO, True)
    X.confiar(S.settings, m)
    tab, a = S.abrir("ACC1001")
    a.go_to(len(a.frames) // 2)
    esperar(S.app, 0.4)
    g = Gravador2(S.w, S.app, "ia_modelos", lingua)
    g.segurar(0.8)
    dlg = MX.ModelosExternosDialog(S.settings, S.repo, S.w)
    dlg.show()
    dlg.tabela.selectRow(0)
    esperar(S.app, 0.3)
    g.janelas = [dlg]
    g.segurar(2.4)
    dlg.hide()
    g.janelas = []
    # o botão IA com a seção "Modelos externos"
    from PySide6.QtWidgets import QToolButton
    botao = next((b for b in tab.findChildren(QToolButton) if b.menu() is tab.ia_menu), None)
    if botao is None:
        botao = next(b for b in tab.findChildren(QToolButton) if b.defaultAction() is getattr(tab, "_acao_ia", None))
    g.menu_com(tab.ia_menu, _ancora(g, botao), lambda: [next(x for x in tab.ia_menu.actions() if x.text() == nome)],
               s=1.8)
    MX.rodar_modelo(tab, m)
    t0 = time.monotonic()
    while MX._rodando and time.monotonic() - t0 < 120:
        r = MX._rodando[0]
        g.janelas = [r.dlg] if r.dlg is not None else []
        g.quadro()
        esperar(S.app, 1.0 / QPS)
    g.janelas = []
    esperar(S.app, 0.5)
    # o resultado: a SEG (pulmões e nódulo) e o achado do SR sobre a TC, no corte do nódulo
    from PySide6.QtWidgets import QMessageBox
    texto = next((x for x in reversed(S.avisos) if "estrutura" in x or "structure" in x or "estructura" in x), "")
    a.go_to(len(a.frames) // 2)
    esperar(S.app, 0.6)
    caixa = QMessageBox(QMessageBox.Information, nome, texto, QMessageBox.Ok, S.w)
    caixa.show()
    esperar(S.app, 0.2)
    g.janelas = [caixa]
    g.segurar(2.2)
    caixa.hide()
    g.janelas = []
    g.poster = g.n
    i0 = a.index
    for k in list(range(i0, max(0, i0 - 8), -1)) + list(range(max(0, i0 - 8), min(len(a.frames) - 1, i0 + 8))) \
            + list(range(min(len(a.frames) - 1, i0 + 8), i0 - 1, -1)):
        a.go_to(k)
        esperar(S.app, 0.01)
        g.quadro()
        g.quadro()
    g.segurar(1.5)
    return g.salvar(poster=g.poster)


# ================================================================== Ipê Web: compartilhar ao vivo
def clipe_aovivo(S, lingua):
    """Duas telas do navegador lado a lado: quem apresenta abre a sessão pelo botão direito; o convidado entra e
    segue o corte, o zoom, a janela, o laser e a medida."""
    from PIL import Image, ImageDraw, ImageFont
    from playwright.sync_api import sync_playwright

    from ipe.auth.backend import LocalAuth
    from ipe.central.server import CentralServer
    LocalAuth(S.repo).create_first_admin("medico", "Dra. Exemplo", "exemplo123")
    S.repo.save_user({"username": "colega", "full_name": "Dr. Colega", "role": "medico", "password": "colega123"})
    srv = CentralServer(S.db, S.repo, S.paths.storage, port=0, host="127.0.0.1")
    srv.start()
    locale = {"pt": "pt-BR", "en": "en-US", "es": "es-ES"}[lingua]
    pasta = Path(tempfile.mkdtemp(prefix="clipe_aovivo_"))
    LW, LA = 800, 960
    n = [0]
    fonte = None
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
        if Path(f).exists():
            fonte = ImageFont.truetype(f, 26)

    def quadro(ap, co, repetir=1):
        a = Image.open(__import__("io").BytesIO(ap.screenshot())).convert("RGB")
        b = Image.open(__import__("io").BytesIO(co.screenshot())).convert("RGB")
        img = Image.new("RGB", (2 * LW + 8, LA), (20, 20, 20))
        img.paste(a, (0, 0))
        img.paste(b, (LW + 8, 0))
        d = ImageDraw.Draw(img)
        for x, txt, cor in ((0, TEXTOS["apresenta"][lingua], (255, 170, 40)),
                            (LW + 8, TEXTOS["convidado"][lingua], (90, 200, 255))):
            w_ = d.textlength(txt, font=fonte) if fonte else 8 * len(txt)
            d.rectangle([x + LW // 2 - w_ / 2 - 14, LA - 58, x + LW // 2 + w_ / 2 + 14, LA - 16], fill=(0, 0, 0))
            d.text((x + LW // 2 - w_ / 2, LA - 52), txt, fill=cor, font=fonte)
        for _ in range(repetir):
            img.save(pasta / f"{n[0]:05d}.png")
            n[0] += 1

    def segurar(ap, co, s):
        for _ in range(max(1, int(s * 12))):           # 12 qps no vídeo, seja qual for o tempo de cada captura
            quadro(ap, co)
        # o ritmo do vídeo é o dos quadros, não o do relógio (cada captura leva ~0,1 s)

    def entrar(pg, u, p):
        pg.goto(f"http://127.0.0.1:{srv.port}/web/")
        pg.fill("#usuario", u)
        pg.fill("#senha", p)
        pg.click("button[type=submit]")
        pg.wait_for_selector("table.lista tbody tr")

    def pronto(pg):
        for _ in range(200):
            ok = pg.evaluate("""() => { const g = window.__ipeGrade; if (!g || !g.quadros.length) return false;
                const vp = g.viewport(0); const im = vp && vp.getCornerstoneImage && vp.getCornerstoneImage();
                return !!(im && im.imageQualityStatus >= 8); }""")
            if ok:
                return True
            time.sleep(0.1)
        return False

    def ir(pg, k):
        pg.evaluate(f"""async () => {{ const vp = window.__ipeGrade.viewport(0); const n = vp.getImageIds().length;
            await vp.setImageIdIndex(Math.max(0, Math.min(n - 1, {k}))); vp.render(); }}""")

    args = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=args)
            ap = b.new_context(viewport={"width": LW, "height": LA}, locale=locale).new_page()
            co = b.new_context(viewport={"width": LW, "height": LA}, locale=locale).new_page()
            for pg in (ap, co):
                pg.add_init_script("localStorage.setItem('ipe.web.painelDir', 'false'); localStorage.setItem('ipe.web.painelEsq', 'false');")
            entrar(ap, "medico", "exemplo123")
            entrar(co, "colega", "colega123")
            uid_ct = next(r.study_uid for r in S.repo.search_studies(limit=200) if r.accession == "ACC1001")
            ap.goto(f"http://127.0.0.1:{srv.port}/web/#/exame/{uid_ct}")
            print("pronto:", pronto(ap), ap.evaluate("() => [window.__ipeGrade.quadros.length, window.__ipeGrade.viewport(0).getImageIds().length, window.__ipeGrade.viewport(0).getCurrentImageIdIndex()]"))
            time.sleep(1.0)
            ir(ap, 28)
            time.sleep(0.5)
            segurar(ap, co, 1.0)
            # botão direito ▸ Compartilhar ao vivo
            caixa = ap.locator(".quadro canvas").first.bounding_box()
            cx, cy = caixa["x"] + caixa["width"] * 0.5, caixa["y"] + caixa["height"] * 0.45
            ap.mouse.click(cx, cy, button="right")
            time.sleep(0.4)
            segurar(ap, co, 1.6)
            rot = rotulo_web("Compartilhar ao vivo (os convidados seguem a sua tela)", lingua)
            try:
                ap.get_by_text(rot, exact=True).first.click(timeout=3000)
            except Exception:  # noqa: BLE001 — o texto pode ter mudado: abre pelo mesmo caminho do menu
                ap.keyboard.press("Escape")
                ap.evaluate("() => window.__ipeCompartilhar()")
            for _ in range(100):
                if ap.evaluate("() => !!(window.__ipeAoVivo && window.__ipeAoVivo.sala)"):
                    break
                time.sleep(0.1)
            segurar(ap, co, 1.5)
            # o colega abre o mesmo exame: o aviso da sessão; entra pelo convite
            convite = ap.evaluate("() => window.__ipeAoVivo.conviteInterno()")
            co.goto(convite)
            pronto(co)
            time.sleep(1.0)
            segurar(ap, co, 2.0)
            # quem apresenta rola, dá zoom e muda a janela; o convidado segue
            for k in list(range(28, 40)) + list(range(40, 31, -1)):
                ir(ap, k)
                time.sleep(0.05)
                quadro(ap, co, 2)
            for z in np.linspace(1.0, 1.8, 10):
                ap.evaluate(f"() => {{ const vp = window.__ipeGrade.viewport(0); vp.setZoom({z:.3f}); vp.render(); }}")
                time.sleep(0.05)
                quadro(ap, co, 2)
            ap.evaluate("() => { const vp = window.__ipeGrade.viewport(0); vp.setProperties({ voiRange: { lower: -160, upper: 240 } }); vp.render(); }")
            time.sleep(0.3)
            segurar(ap, co, 1.5)
            # o laser
            ap.evaluate("() => window.__ipeEscolher('laser', 'esq')")
            caixa = ap.locator(".quadro canvas").first.bounding_box()
            x0, y0 = caixa["x"] + caixa["width"] * 0.62, caixa["y"] + caixa["height"] * 0.38
            ap.mouse.move(x0, y0)
            ap.mouse.down()
            for t in np.linspace(0, 2 * np.pi, 22):
                ap.mouse.move(x0 + 40 * np.cos(t), y0 + 30 * np.sin(t))
                time.sleep(0.06)
                quadro(ap, co, 2)
            ap.mouse.up()
            segurar(ap, co, 1.0)
            # uma régua: aparece no convidado (vem do banco)
            ap.evaluate("() => window.__ipeEscolher('regua', 'esq')")
            a0 = (caixa["x"] + caixa["width"] * 0.30, caixa["y"] + caixa["height"] * 0.55)
            a1 = (caixa["x"] + caixa["width"] * 0.70, caixa["y"] + caixa["height"] * 0.55)
            ap.mouse.move(*a0)
            ap.mouse.down()
            for t in np.linspace(0.1, 1.0, 10):
                ap.mouse.move(a0[0] * (1 - t) + a1[0] * t, a0[1])
                time.sleep(0.05)
                quadro(ap, co)
            ap.mouse.up()
            segurar(ap, co, 3.0)
            poster = n[0] - 10
            b.close()
    finally:
        srv.stop()
    dest = RAIZ / "site" / "media" / "clipes" / lingua
    dest.mkdir(parents=True, exist_ok=True)
    mp4 = dest / "aovivo.mp4"
    QPS_WEB = 12
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(QPS_WEB), "-i", str(pasta / "%05d.png"),
                    "-vf", f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=decrease:flags=lanczos,"
                           f"pad={LARGURA}:{ALTURA}:(ow-iw)/2:(oh-ih)/2:color=0x141414,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-movflags", "+faststart", "-an", str(mp4)],
                   check=True)
    im = Image.open(pasta / f"{poster:05d}.png").convert("RGB")
    im.thumbnail((LARGURA, ALTURA), Image.LANCZOS)
    fundo = Image.new("RGB", (LARGURA, ALTURA), (20, 20, 20))
    fundo.paste(im, ((LARGURA - im.width) // 2, (ALTURA - im.height) // 2))
    fundo.save(dest / "aovivo.jpg", quality=82)
    shutil.rmtree(pasta, ignore_errors=True)
    print(f"  {mp4.relative_to(RAIZ)}  {n[0] / QPS_WEB:.1f} s  {mp4.stat().st_size / 1e6:.2f} MB")
    return mp4


CLIPES = {"ortopedia": clipe_ortopedia, "ia_dataset": clipe_ia_dataset, "ia_modelos": clipe_ia_modelos,
          "aovivo": clipe_aovivo}


def main() -> None:
    lingua = sys.argv[1]
    nomes = sys.argv[2:] or list(CLIPES)
    if len(nomes) > 1:                 # cada clipe num processo: as marcas de um não aparecem no outro
        for n in nomes:
            subprocess.run([sys.executable, __file__, lingua, n], check=True)
        return
    exames = exames_de_exemplo(Path(tempfile.mkdtemp(prefix="exemplos_")))
    S = Sessao(lingua, exames)
    S.lingua = lingua
    for n in nomes:
        CLIPES[n](S, lingua)
    S.w.close()


if __name__ == "__main__":
    main()
