"""Assinatura dos releases (0.100.177): SHA256SUMS.txt.sig (Ed25519) conferida pelo atualizador do Ipê."""
import base64
import hashlib
import io
import json
import urllib.error

import pytest
from cryptography.hazmat.primitives import serialization as S
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ipe.core import assinatura as A
from ipe.core import atualizar_github as GH


def test_chave_de_fabrica_e_formato():
    assert len(base64.b64decode(A.CHAVES_PUBLICAS[0])) == 32
    assert len(A.GPG_IMPRESSAO.replace(" ", "")) == 40


@pytest.fixture
def chave(monkeypatch):
    k = Ed25519PrivateKey.generate()
    priv = base64.b64encode(k.private_bytes(S.Encoding.Raw, S.PrivateFormat.Raw, S.NoEncryption())).decode()
    pub = base64.b64encode(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode()
    monkeypatch.setattr(A, "CHAVES_PUBLICAS", (pub,))
    return priv


def test_assinar_e_conferir(chave):
    sig = A.assinar(b"somas", chave)
    assert A.confere(b"somas", sig)
    assert not A.confere(b"somas adulteradas", sig)
    assert not A.confere(b"somas", "lixo")
    assert not A.confere(b"somas", sig, chaves=(base64.b64encode(b"x" * 32).decode(),))


def test_linha_de_comando(chave, tmp_path, monkeypatch):
    arq = tmp_path / "SHA256SUMS.txt"
    arq.write_text("a" * 64 + "  Ipe.deb\n")
    monkeypatch.setenv("IPE_ASSINATURA_ED25519", chave)
    assert A._principal([str(arq)]) == 0
    assert A._principal(["--conferir", str(arq)]) == 0
    arq.write_text("b" * 64 + "  Ipe.deb\n")
    assert A._principal(["--conferir", str(arq)]) == 1


class _Resp(io.BytesIO):
    def __init__(self, dados, headers=None):
        super().__init__(dados)
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


CONTEUDO = b"instalador" * 500


def _github(chave, *, sig_ok=True, com_sig=True, digest_ok=True):
    somas = f"{hashlib.sha256(CONTEUDO).hexdigest()}  Ipe-9.9.9-windows-installer.exe\n".encode()
    sig = A.assinar(somas if sig_ok else b"outra coisa", chave).encode()
    assets = [{"name": "Ipe-9.9.9-windows-installer.exe", "browser_download_url": "https://x/inst.exe",
               "size": len(CONTEUDO),
               "digest": "sha256:" + (hashlib.sha256(CONTEUDO).hexdigest() if digest_ok else "0" * 64)},
              {"name": "Ipe-9.9.9-linux-portable.tar.gz", "browser_download_url": "https://x/l.tgz", "size": 1,
               "digest": ""},
              {"name": "SHA256SUMS.txt", "browser_download_url": "", "size": 1, "digest": ""}]
    if com_sig:
        assets.append({"name": "SHA256SUMS.txt.sig", "browser_download_url": "", "size": 1, "digest": ""})
    rel = {"tag_name": "v9.9.9", "name": "v9.9.9", "body": "", "html_url": "https://x", "assets": assets}

    def abrir(req, timeout=0):
        url = req.full_url
        if "api.github.com" in url:
            return _Resp(json.dumps(rel).encode())
        if url.endswith("/SHA256SUMS.txt"):
            return _Resp(somas)
        if url.endswith("/SHA256SUMS.txt.sig"):
            if not com_sig:
                raise urllib.error.HTTPError(url, 404, "nf", {}, None)
            return _Resp(sig)
        return _Resp(CONTEUDO, {"Content-Length": str(len(CONTEUDO))})
    return abrir


def test_release_assinado_baixa(chave, tmp_path):
    abrir = _github(chave)
    info = GH.consultar(abrir=abrir)
    assert info["assinado"] and all(p["nome"].startswith("Ipe-") for p in info["pacotes"])
    p = GH.pacote_para(info, "instalado")
    assert p["assinado"] and p["sha256"] == hashlib.sha256(CONTEUDO).hexdigest()
    assert GH.baixar(p, tmp_path, abrir=abrir).read_bytes() == CONTEUDO
    # pacote que não está na lista assinada não é baixado
    with pytest.raises(GH.ErroAtualizacao, match="lista assinada"):
        GH.baixar(GH.pacote_para(info, "linux"), tmp_path / "l", abrir=abrir)


def test_assinatura_errada_recusa(chave):
    with pytest.raises(GH.ErroAtualizacao, match="não confere"):
        GH.consultar(abrir=_github(chave, sig_ok=False))


def test_digest_do_github_diferente_da_soma_assinada(chave):
    with pytest.raises(GH.ErroAtualizacao, match="difere"):
        GH.consultar(abrir=_github(chave, digest_ok=False))


def test_release_novo_sem_assinatura_nao_instala(chave, tmp_path):
    abrir = _github(chave, com_sig=False)
    info = GH.consultar(abrir=abrir)
    assert not info["assinado"]
    with pytest.raises(GH.ErroAtualizacao, match="sem a assinatura"):
        GH.baixar(GH.pacote_para(info, "instalado"), tmp_path, abrir=abrir)


def test_release_antigo_sem_assinatura_segue_como_antes(chave, tmp_path, monkeypatch):
    monkeypatch.setattr(GH, "PRIMEIRA_ASSINADA", "10.0.0")
    abrir = _github(chave, com_sig=False)
    info = GH.consultar(abrir=abrir)
    assert GH.baixar(GH.pacote_para(info, "instalado"), tmp_path, abrir=abrir).read_bytes() == CONTEUDO


def test_exige_assinatura_pela_versao():
    assert GH.exige_assinatura("0.100.177") and GH.exige_assinatura("0.101.0")
    assert not GH.exige_assinatura("0.100.176") and not GH.exige_assinatura("")
