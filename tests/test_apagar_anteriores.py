"""0.100.197: "Apagar versões anteriores" no aviso de versão nova."""
from pathlib import Path

from PySide6.QtWidgets import QApplication, QCheckBox, QMessageBox

from ipe.core import apagar_anteriores as AA


class _S(dict):
    def set(self, k, v):
        self[k] = v

    def save(self):
        pass


def _programa(p: Path, exe="Ipe.exe"):
    (p / "_internal" / "ipe").mkdir(parents=True)
    (p / "_internal" / "ipe" / "x.pyd").write_bytes(b"0" * 1000)
    (p / exe).write_bytes(b"MZ")
    (p / "unins000.exe").write_bytes(b"MZ")
    return p


def test_so_programa_e_copias_no_windows(tmp_path):
    atual = _programa(tmp_path / "Programs" / "Ipe")
    velha = _programa(tmp_path / "Programs" / "DicomViewer", "DicomViewer.exe")
    com_dados = _programa(tmp_path / "Outra")
    (com_dados / "banco.sqlite").write_text("x")
    assert AA.so_programa(atual) and AA.so_programa(velha) and not AA.so_programa(com_dados)
    locais = [atual, velha, com_dados, tmp_path / "nao_existe"]
    achadas = AA.copias_antigas(atual / "Ipe.exe", "win32", registrada=atual, locais=locais)
    assert achadas == [velha, com_dados]
    dados = tmp_path / "dados"
    (dados / "Atualizacoes").mkdir(parents=True)
    (dados / "Atualizacoes" / "Ipe-0.100.196-windows-installer.exe").write_bytes(b"0" * 2048)
    (dados / "Atualizacoes" / "outra_coisa.txt").write_text("fica")
    r = AA.limpar(dados, atual / "Ipe.exe", "win32", registrada=atual, locais=locais)
    assert not velha.exists() and com_dados.exists() and atual.exists()
    assert not (dados / "Atualizacoes" / "Ipe-0.100.196-windows-installer.exe").exists()
    assert (dados / "Atualizacoes" / "outra_coisa.txt").exists()
    assert [p for p, _m in r["ficaram"]] == [str(com_dados)] and len(r["apagados"]) == 2


def test_mac_sobras_e_outra_copia(tmp_path):
    app = tmp_path / "Applications" / "Ipe.app"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    (app / "Contents" / "MacOS" / "Ipe").write_bytes(b"x")
    antigo = app.with_name("Ipe.app.antigo")
    (antigo / "Contents").mkdir(parents=True)
    estranho = tmp_path / "Applications" / "DicomViewer.app"
    (estranho / "Contents").mkdir(parents=True)
    (estranho / "meus_exames").mkdir()
    r = AA.limpar(tmp_path / "d", app / "Contents" / "MacOS" / "Ipe", "darwin", locais=[app, antigo, estranho])
    assert app.exists() and not antigo.exists() and estranho.exists()
    assert len(r["ficaram"]) == 1


def test_pendente_so_na_versao_nova(tmp_path):
    s = _S()
    assert not AA.tirar_pendente(s, "0.100.197")
    AA.marcar_pendente(s, "0.100.197")
    assert not AA.tirar_pendente(s, "0.100.196")          # o instalador ainda não trocou: espera
    assert s[AA.PENDENTE] == "0.100.197"
    assert AA.tirar_pendente(s, "0.100.197") and s[AA.PENDENTE] == ""


def test_instalador_recebe_limpar(tmp_path):
    from ipe.central import atualizacoes as AT
    pac = tmp_path / "Ipe-9.9.9-windows-installer.exe"
    pac.write_bytes(b"MZ")
    chamado = []
    assert AT.rodar_instalador(pac, popen=lambda args, **k: chamado.append(args), limpar=True)
    assert "/LIMPAR=1" in chamado[0]
    AT.rodar_instalador(pac, popen=lambda args, **k: chamado.append(args))
    assert "/LIMPAR=1" not in chamado[1]
    iss = (Path(__file__).resolve().parents[1] / "installer" / "ipe.iss").read_text(encoding="utf-8-sig")
    assert "{param:LIMPAR|0}" in iss and "_modelos_guardados" in iss


def test_checkbox_no_aviso(env, monkeypatch):
    from ipe.core import atualizar_github as GH
    from ipe.core.config import Settings
    from ipe.ui import atualizar_github_ui as G
    from ipe.ui.main_window import MainWindow
    QApplication.instance() or QApplication([])
    paths, db, repo = env
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    vistos = {}

    def fake(self):
        cb = self.findChild(QCheckBox, "ipe_apagar_anteriores")
        vistos["cb"] = cb is not None and cb.isVisibleTo(self)
        vistos["notificar"] = "notificar" in self.checkBox().text().lower()
        vistos["marcado_antes"] = cb.isChecked()
        cb.setChecked(True)
        next(b for b in self.buttons() if "baixar" in b.text().lower()).click()
        return 0
    try:
        monkeypatch.setattr(QMessageBox, "exec", fake)
        monkeypatch.setattr(GH, "modo_desta_instalacao", lambda *a, **k: "instalado")
        info = {"versao": "99.0.0", "notas": "", "pagina": "https://x",
                "pacotes": [{"nome": "Ipe-99.0.0-windows-installer.exe", "url": "u", "tamanho": 10, "sha256": ""}]}
        chamadas = []
        monkeypatch.setattr(G, "baixar_e_instalar", lambda win, pac, modo, **kw: chamadas.append(kw) or "instalando")
        assert G.responder(w, info, None, False) == "instalando"
        assert vistos == {"cb": True, "notificar": True, "marcado_antes": False}
        assert chamadas[0]["apagar_anteriores"] is True and chamadas[0]["versao"] == "99.0.0"
        assert w.settings.get(AA.CHAVE) is True                 # lembrado para a próxima vez
    finally:
        w.close()


def test_baixar_marca_pendente(env, tmp_path, monkeypatch):
    from ipe.core.config import Settings
    from ipe.ui import atualizar_github_ui as G
    from ipe.ui.main_window import MainWindow
    QApplication.instance() or QApplication([])
    paths, db, repo = env
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    try:
        monkeypatch.setattr(w, "quit_app", lambda: None)
        arq = tmp_path / "Ipe-99.0.0-windows-installer.exe"
        arq.write_bytes(b"MZ")
        r = G.baixar_e_instalar(w, {"nome": arq.name}, "instalado", baixar=lambda p, d, andou: arq,
                                rodar=lambda a: None, apagar_anteriores=True, versao="99.0.0")
        assert r == "instalando" and w.settings.get(AA.PENDENTE) == "99.0.0"
    finally:
        w.close()
