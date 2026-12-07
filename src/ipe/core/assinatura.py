"""Assinatura dos releases (próxima versão depois da 0.100.176).

Pedido dele (07/12/2026): "o que preciso para registrar o ipe para mac, linux e windows, para instalar com segurança?"
→ ordem: Linux, depois o certificado do Windows (Certum), por último a Apple.

Cada release publica, além dos pacotes:

- ``SHA256SUMS.txt`` — a soma SHA-256 de cada arquivo (desde a 0.100.54);
- ``SHA256SUMS.txt.sig`` — a assinatura **Ed25519** do ``SHA256SUMS.txt``, em base64. É a que o próprio Ipê confere
  antes de instalar uma versão nova (em todos os sistemas), com a chave pública abaixo, que vai dentro do programa;
- ``SHA256SUMS.txt.asc`` — a mesma conferência para pessoas, em **OpenPGP** (``gpg --verify``), com a chave
  ``ipe-releases.asc`` publicada no site e no repositório.

As chaves privadas ficam só nos *secrets* do GitHub (``IPE_ASSINATURA_ED25519`` e ``IPE_ASSINATURA_GPG``) e na cópia
guardada pelo Filipe. Trocar de chave: acrescentar a nova em ``CHAVES_PUBLICAS`` numa versão assinada pela antiga e só
depois tirar a antiga.
"""
from __future__ import annotations

import base64
import binascii

#: chaves públicas Ed25519 (32 bytes, base64) que assinam os releases. Uma delas basta.
CHAVES_PUBLICAS: tuple[str, ...] = (
    "fYyO3HP2eLlVwINcA7ywOBgGj70UD5PTK/kxiIYnhI0=",       # 07/12/2026
)

#: impressão digital da chave OpenPGP (para quem confere com o gpg)
GPG_IMPRESSAO = "F98B 4E86 92FD 4F57 DA15  3254 B05B C967 C214 D3B1"


def confere(dados: bytes, assinatura_b64: str | bytes, chaves: tuple[str, ...] | None = None) -> bool:
    """Se `assinatura_b64` (Ed25519, base64) é de uma das chaves para `dados`."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        sig = base64.b64decode(assinatura_b64.strip() if isinstance(assinatura_b64, (bytes, str)) else b"",
                               validate=True)
    except (binascii.Error, ValueError):
        return False
    if len(sig) != 64:
        return False
    for c in chaves if chaves is not None else CHAVES_PUBLICAS:
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(c)).verify(sig, dados)
            return True
        except (InvalidSignature, ValueError):
            continue
    return False


def assinar(dados: bytes, privada_b64: str) -> str:
    """Assina com a chave privada Ed25519 (32 bytes, base64). Usado pelo release.yml (``python -m ipe.core.assinatura``)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.from_private_bytes(base64.b64decode(privada_b64.strip()))
    return base64.b64encode(k.sign(dados)).decode("ascii")


def ler_somas(texto: str) -> dict[str, str]:
    """``SHA256SUMS.txt`` → {nome: soma}."""
    somas: dict[str, str] = {}
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) == 2 and len(partes[0]) == 64:
            somas[partes[1].lstrip("*")] = partes[0].lower()
    return somas


def _principal(argv: list[str] | None = None) -> int:
    """``python -m ipe.core.assinatura ARQUIVO`` assina ARQUIVO com a chave da variável IPE_ASSINATURA_ED25519 e grava
    ARQUIVO.sig; com ``--conferir`` confere ARQUIVO contra ARQUIVO.sig."""
    import os
    import sys
    from pathlib import Path
    args = list(sys.argv[1:] if argv is None else argv)
    conferir = "--conferir" in args
    args = [a for a in args if a != "--conferir"]
    if len(args) != 1:
        print("uso: python -m ipe.core.assinatura [--conferir] ARQUIVO", file=sys.stderr)
        return 2
    arq = Path(args[0])
    sig = arq.with_name(arq.name + ".sig")
    if conferir:
        ok = confere(arq.read_bytes(), sig.read_text())
        print("assinatura confere" if ok else "ASSINATURA NÃO CONFERE")
        return 0 if ok else 1
    chave = os.environ.get("IPE_ASSINATURA_ED25519", "")
    if not chave:
        print("falta a variável IPE_ASSINATURA_ED25519", file=sys.stderr)
        return 2
    sig.write_text(assinar(arq.read_bytes(), chave) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(_principal())
