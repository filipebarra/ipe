"""Bateria de compatibilidade do Ipê como tabela (0.100.198).

    python tools/compat/rodar.py                     # arquivos do pydicom (+ pydicom-data, se instalado)
    python tools/compat/rodar.py /pasta/com/exames   # acrescenta uma pasta sua (exames anonimizados)

Para cada arquivo com imagem: abre como o Ipê abre, desenha o primeiro, o do meio e o último quadro, e monta o volume
quando o multiframe tem geometria. Mostra sintaxe, fabricante, modalidade, quadros e o resultado; no fim, o resumo por
sintaxe de transferência. Os testes (tests/test_compatibilidade.py) usam a mesma conferência.
"""
from __future__ import annotations

import collections
import os
import sys
import warnings
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "tests")]


def main(argv: list[str]) -> int:
    if argv:
        os.environ["IPE_COMPAT_PASTA"] = argv[0]
    warnings.simplefilter("ignore")
    import test_compatibilidade as T
    por_sintaxe: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    falhas = 0
    print(f"{'arquivo':48} {'sintaxe':38} {'fabricante':18} {'mod':4} {'qd':>4}  resultado")
    for p in T.arquivos():
        if T.tem_imagem(p) is None and p.name not in T.DEFEITUOSOS:
            continue
        try:
            info = T.conferir(p)
            res = "ok" + (f"  volume {info['volume']}" if info["volume"] else "")
            if p.name in T.DEFEITUOSOS:
                res += "  (esperava recusa)"
            chave = info["sintaxe"]
        except Exception as e:  # noqa: BLE001
            esperado = T.DEFEITUOSOS.get(p.name)
            res = f"recusado (esperado: {esperado})" if esperado else f"FALHOU: {str(e)[:70]}"
            falhas += 0 if esperado else 1
            info = {"sintaxe": "?", "fabricante": "", "modalidade": "", "quadros": ""}
            chave = "defeituoso" if esperado else "falhou"
        por_sintaxe[chave]["ok" if res.startswith("ok") else "não"] += 1
        print(f"{p.name[:48]:48} {info['sintaxe'][:38]:38} {info['fabricante'][:18]:18} {info['modalidade'][:4]:4} "
              f"{info['quadros']!s:>4}  {res}")
    print("\nResumo por sintaxe:")
    for k, c in sorted(por_sintaxe.items()):
        print(f"  {k:55} ok {c['ok']:3d}   não {c['não']:3d}")
    print(f"\nFalhas inesperadas: {falhas}")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
