r"""Figuras do guia para as novidades da 0.100.178–0.100.179 (exportar para IA, modelos externos, ortopedia e
compartilhar ao vivo), com os exames de exemplo do Ipê (fantomas sintéticos, nome EXEMPLO^…).

- exportar.png e exportar_ia.png: a janela de exportação (DICOM e "Para treinar IA");
- modelos_externos.png: Configurações ▸ CAD/IA ▸ Modelos externos;
- ortopedia.png, modelo_externo_resultado.png e aovivo.png: um quadro dos clipes do site (rode antes
  `tools/videos/gravar_novidades.py pt`).

Uso:  python tools/guia/capturas_novidades.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["IPE_SEM_GITHUB"] = "1"
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(RAIZ / "tools" / "videos"))

import capturas as C  # noqa: E402

#: (clipe, segundo, figura) — um quadro de cada clipe do site em português
QUADROS = [("ortopedia", -0.4, "ortopedia"), ("ia_modelos", -0.4, "modelo_externo_resultado"), ("aovivo", 12.0, "aovivo")]


def quadros_dos_clipes() -> None:
    for clipe, t, nome in QUADROS:
        mp4 = RAIZ / "site" / "media" / "clipes" / "pt" / f"{clipe}.mp4"
        if not mp4.exists():
            print("  falta o clipe", mp4.name)
            continue
        args = ["-sseof", str(t)] if t < 0 else ["-ss", str(t)]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-i", str(mp4), "-frames:v", "1",
                        str(C.SAIDA / f"{nome}.png")], check=True)
        print("  ", f"{nome}.png")


def main() -> None:
    import gravar_novidades as GN
    exames = GN.exames_de_exemplo(Path(tempfile.mkdtemp(prefix="exemplos_")))
    s = C.Sessao(exames)
    from ipe.ai import externos as X
    from ipe.exporter.core import ExportItem
    from ipe.ui.export_dialog import ExportDialog
    from ipe.ui.modelos_externos import ModelosExternosDialog
    uid = next(r.study_uid for r in s.repo.search_studies(limit=200) if r.accession == "ACC1001")
    for modo, nome in (("dicom", "exportar"), ("ia", "exportar_ia")):
        d = ExportDialog(s.repo, s.settings, [("1 exame", [ExportItem(uid)])], s.w)
        (d.r_ia if modo == "ia" else d.r_dicom).setChecked(True)
        d.show()
        C._caminho_amigavel(d)
        d.dest.setText("C:\\Users\\voce\\Documents")
        d.adjustSize()
        C.foto(d, nome, s.app, 0.8)
        d.close()
    p = X.criar_exemplo(Path(tempfile.mkdtemp()) / "modelo_exemplo_ipe")
    m = X.ler_manifesto(p)
    X.adicionar(s.settings, m)
    s.settings.set(X.CHAVE_LIGADO, True)
    X.confiar(s.settings, m)
    r = X.de_dict({"id": "servidor-demo", "nome": "Servidor de IA (demonstração)", "tipo": "remoto",
                   "url": "https://ia.exemplo.org/rodar", "modalidades": ["CT", "MR"]})
    X.adicionar(s.settings, r)
    d = ModelosExternosDialog(s.settings, s.repo, s.w)
    d.resize(900, 420)
    d.show()
    d.tabela.selectRow(0)
    C.foto(d, "modelos_externos", s.app, 0.8)
    d.close()
    quadros_dos_clipes()
    s.w.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--so-quadros"]:
        quadros_dos_clipes()
    else:
        main()
    print(json.dumps("ok"))
