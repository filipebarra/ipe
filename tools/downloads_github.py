"""Downloads dos releases do Ipê no GitHub, para a planilha semanal "Ipê — downloads" (Drive ▸ IPE).

Uso:  python tools/downloads_github.py            → JSON com {"linha": [...], "por_versao": [[...], ...]}
      python tools/downloads_github.py --tabela   → o mesmo, legível

O GitHub guarda só o total acumulado de cada arquivo; a planilha guarda uma foto por semana para ver a evolução.
Releases de teste (tags que não começam com "v") ficam de fora. Os arquivos de verificação (SHA256SUMS*) são
contados à parte: quase todos vêm do próprio Ipê conferindo atualizações, não de pessoas.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys

COLUNAS = ["Windows instalador", "Windows portátil", "macOS Apple Silicon", "macOS Intel", "Linux .deb",
           "Linux portátil"]


def tipo(nome: str) -> str:
    n = nome.lower()
    if n.startswith("sha256sums"):
        return "Verificação"
    if n.endswith(".exe"):
        return "Windows instalador"
    if n.endswith(".zip") and "windows" in n:
        return "Windows portátil"
    if n.endswith(".dmg") and "arm64" in n:
        return "macOS Apple Silicon"
    if n.endswith(".dmg"):
        return "macOS Intel"
    if n.endswith(".deb"):
        return "Linux .deb"
    if n.endswith(".tar.gz") and "linux" in n:
        return "Linux portátil"
    return "Outros"


def releases() -> list[dict]:
    out = subprocess.run(["gh", "api", "--paginate", "repos/filipebarra/ipe/releases?per_page=100"],
                         capture_output=True, text=True, check=True).stdout
    # --paginate concatena as páginas como arrays JSON seguidos
    dec, i, todos = json.JSONDecoder(), 0, []
    while i < len(out):
        while i < len(out) and out[i].isspace():
            i += 1
        if i >= len(out):
            break
        obj, i = dec.raw_decode(out, i)
        todos.extend(obj)
    return [r for r in todos if r.get("tag_name", "").startswith("v") and not r.get("draft")]


def main() -> None:
    rs = releases()
    soma = {c: 0 for c in COLUNAS + ["Verificação", "Outros"]}
    por_versao = []
    for r in rs:
        v = {c: 0 for c in soma}
        for a in r.get("assets", []):
            v[tipo(a["name"])] += a.get("download_count", 0)
        for c in soma:
            soma[c] += v[c]
        por_versao.append([r["tag_name"], (r.get("published_at") or "")[:10]] + [v[c] for c in COLUNAS]
                          + [sum(v[c] for c in COLUNAS), v["Verificação"]])
    por_versao.sort(key=lambda x: x[1], reverse=True)
    hoje = dt.date.today().isoformat()
    nova = por_versao[0] if por_versao else ["", "", *[0] * 8]
    linha = [hoje] + [soma[c] for c in COLUNAS] + [soma["Verificação"], soma["Outros"], len(rs), nova[0], nova[8]]
    res = {"linha": linha, "por_versao": por_versao}
    if "--tabela" in sys.argv:
        print("\t".join(["Data"] + COLUNAS + ["Verificação", "Outros", "Versões", "Mais nova", "Pacotes dela"]))
        print("\t".join(map(str, linha)))
        for p in por_versao[:10]:
            print("\t".join(map(str, p)))
    else:
        print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
