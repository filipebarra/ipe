"""0.100.192: o traçador do PET — cabeçalho, descrição, radionuclídeo, biodistribuição e a janela de confirmação."""
import numpy as np
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence

from ipe.imaging import tracador as TR


def _ds(rf="", meia=None, codigo="", estudo="", serie=""):
    d = Dataset()
    it = Dataset()
    if rf:
        it.Radiopharmaceutical = rf
    if meia is not None:
        it.RadionuclideHalfLife = meia
    if codigo:
        c = Dataset()
        c.CodeMeaning = codigo
        it.RadionuclideCodeSequence = Sequence([c])
    d.RadiopharmaceuticalInformationSequence = Sequence([it])
    d.StudyDescription, d.SeriesDescription = estudo, serie
    return d


class _Repo:
    def __init__(self, desc=""):
        self.bio, self.desc = {}, desc

    def biometria(self, uid):
        return self.bio.get(uid, {})

    def guardar_biometria(self, uid, d):
        self.bio[uid] = dict(d)

    def study_info(self, uid):
        return {"description": self.desc}


def test_fontes_e_radionuclideo():
    assert TR.do_cabecalho(_ds("Fluoroestradiol F18")) == "fes"
    assert TR.do_cabecalho(_ds("Florbetaben")) == "amiloide"
    assert TR.do_cabecalho(_ds("[18F]AlF-NOTA-octreotide")) == "sstr"
    assert TR.do_cabecalho(_ds("", estudo="PET COM PSMA")) == ""                 # descrição não é cabeçalho
    assert TR.da_descricao(_ds(estudo="PET COM PSMA")) == "psma"
    assert TR.radionuclideo(_ds(meia=6586.2)) == "F18" and TR.radionuclideo(_ds(meia=4062.6)) == "GA68"
    assert TR.radionuclideo(_ds(codigo="^68^Gallium")) == "GA68"
    assert TR.compativel("sstr", "F18") and not TR.compativel("fdg", "GA68") and TR.compativel("psma", "")
    r = _Repo("PET COM PSMA")
    e = TR.previa(r, "u", _ds())
    assert (e.tracador, e.fonte) == ("psma", "descricao")
    TR.confirmar(r, "u", "sstr", "filipe")
    assert TR.previa(r, "u", _ds("FDG")).fonte == "confirmado" and TR.confirmado(r, "u") == "sstr"
    TR.confirmar(r, "u", "")
    assert TR.confirmado(r, "u") == ""


def _org(shape=(10, 10, 10)):
    def m(sl):
        a = np.zeros(shape, bool)
        a[sl] = True
        return a
    return {"liver": m(np.s_[0:3, 0:5, 0:5]), "spleen": m(np.s_[0:3, 5:10, 5:10]),
            "brain": m(np.s_[7:10, 0:5, 0:5]), "parotid_gland_left": m(np.s_[7:10, 5:10, 5:10])}


def test_biodistribuicao():
    org = _org()

    def suv(fig, bac, cer, sal):
        s = np.ones((10, 10, 10), np.float32)
        s[org["liver"]], s[org["spleen"]], s[org["brain"]], s[org["parotid_gland_left"]] = fig, bac, cer, sal
        return s
    assert TR.da_biodistribuicao(suv(2, 2.5, 9, 3), org)[:2][0] == "fdg"
    t, txt, forte = TR.da_biodistribuicao(suv(6, 25, 0.3, 3), org)
    assert (t, forte) == ("sstr", True) and "baço" in txt
    t, txt, forte = TR.da_biodistribuicao(suv(5, 5, 0.3, 15), org)
    assert (t, forte) == ("psma", True)
    assert TR.da_biodistribuicao(suv(2, 4, 1, 1), org)[0] == "sstr"            # sem cérebro: baço 2×
    assert TR.da_biodistribuicao(suv(2, 4, 1, 1), org)[2] is False            # mas não forte (G-CSF no FDG?)
    assert TR.da_biodistribuicao(suv(3, 3, 1, 3), org)[0] == ""


def test_resolver_discordancia():
    org = _org()
    s = np.ones((10, 10, 10), np.float32)
    s[org["liver"]], s[org["spleen"]], s[org["brain"]], s[org["parotid_gland_left"]] = 5, 5, 0.3, 15
    e = TR.resolver(_Repo(), "u", _ds("Ga68 DOTATOC"), s, org)              # o caso do 5959
    assert e.tracador == "psma" and e.fonte == "imagem" and e.conferir
    s2 = s.copy()
    s2[org["spleen"]], s2[org["parotid_gland_left"]] = 9, 2               # baço 1,8×: fraco — fica o cabeçalho
    e = TR.resolver(_Repo(), "u", _ds("FDG"), s2, org)
    assert e.tracador == "fdg" and e.conferir and "lembra" in e.avisos[0]
    e = TR.resolver(_Repo(), "u", _ds("FDG", meia=4062.6))                 # FDG com Ga-68: não combina
    assert e.conferir and "radionuclídeo" in e.avisos[0]


def test_janela_de_confirmacao(monkeypatch):
    from PySide6.QtWidgets import QApplication, QDialog

    from ipe.ui import tracador_dialog as TD
    QApplication.instance() or QApplication([])
    r = _Repo("PET COM PSMA")
    monkeypatch.setattr(TD, "cabecalho_pet", lambda repo, uid: _ds(meia=6586.2))
    vistos = []

    def exec_(self):
        vistos.append((self.tracador(), self.findChildren(type(self.combo))[0].count()))
        self.combo.setCurrentIndex(self.combo.findData("psma"))
        return QDialog.Accepted
    monkeypatch.setattr(TD.TracadorDialog, "exec", exec_)

    class _Cfg(dict):
        def set(self, k, v):
            self[k] = v

        def save(self):
            pass
    cfg = _Cfg()
    assert TD.pedir(None, r, "u", cfg) is True
    assert vistos[0][0] == "psma" and TR.confirmado(r, "u") == "psma"
    assert TD.pedir(None, r, "u", cfg) is True and len(vistos) == 1           # confirmado: não pergunta de novo
    assert "F-18" in TD.texto_da_previa(TR.previa(r, "x", _ds(meia=6586.2)))
    monkeypatch.setattr(TD.TracadorDialog, "exec", lambda self: QDialog.Rejected)
    assert TD.pedir(None, _Repo(), "v", cfg) is False


def test_psma_1007():
    e = TR.previa(_Repo(), "u", _ds("[18F]PSMA-1007"))
    assert (e.tracador, e.ligante, e.nome) == ("psma", "1007", TR.NOMES["psma1007"])
    org = _org()
    s = np.ones((10, 10, 10), np.float32)
    s[org["liver"]], s[org["spleen"]], s[org["brain"]], s[org["parotid_gland_left"]] = 19, 9, 0.3, 17
    e = TR.resolver(_Repo("PET COM PSMA"), "u", _ds(meia=6586.2), s, org)   # o 5959 de março
    assert e.tracador == "psma" and e.ligante == "1007" and any("PSMA-1007" in a for a in e.avisos)
    s[org["liver"]], s[org["parotid_gland_left"]] = 3, 7                      # o de outubro
    e = TR.resolver(_Repo("PET COM PSMA"), "u", _ds(meia=6586.2), s, org)
    assert e.tracador == "psma" and e.ligante == ""
    r = _Repo()
    TR.confirmar(r, "u", "psma1007")
    e = TR.previa(r, "u", _ds())
    assert e.fonte == "confirmado" and e.ligante == "1007"


def test_autopet_nao_roda_fora_do_fdg():
    from ipe.ai import autopet as AP

    class _R(_Repo):
        def series_for_study(self, uid):
            from types import SimpleNamespace
            return [SimpleNamespace(series_uid="s", modality="PT", description="PET AC", num_images=300)]

        def instances_for_series(self, uid):
            return []
    r = _R("PET COM PSMA")
    serie, motivo = AP.escolher_serie(r, "u")
    assert serie is None and "treinado em FDG" in motivo and "PSMA" in motivo
    assert AP.escolher_serie(_R("PET CT ONCO"), "u")[0] == "s"                # não se sabe: roda
