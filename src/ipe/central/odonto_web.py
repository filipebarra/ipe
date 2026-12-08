"""0.100.178: a odontologia do Ipê no Ipê Web — o servidor calcula, o navegador mostra.

As contas são as do Ipê de mesa (`imaging/dental*.py`, sem Qt): a arcada traçada no axial vira a panorâmica e os
cortes transversais; canal mandibular (à mão ou em 1 clique), implante virtual com a biblioteca, numeração FDI,
plano oclusal automático, estruturas de risco, altura óssea residual, via aérea, seio maxilar, cisto do seio, ATM
(cortes perpendiculares ao côndilo e os espaços articulares) e a redução do artefato metálico (gera uma série nova,
como no Ipê). A arcada fica gravada no mesmo lugar do Ipê de mesa (`arcada.<série>`): o que se faz num aparece no
outro.

As imagens vão como int16 (zlib + base64) com o espaçamento; a janela é aplicada no navegador. Coordenadas de
imagem trocadas com o navegador: o canto do pixel 0 em 0,0 (o centro do pixel i em i + 0,5).
"""
from __future__ import annotations

import base64
import dataclasses
import logging
import threading
import time
import zlib
from collections import OrderedDict

import numpy as np

log = logging.getLogger(__name__)

_LOCK = threading.RLock()
_VOLUMES: "OrderedDict[str, dict]" = OrderedDict()     # série -> {vol, grade, t}
_MAX_VOLUMES = 2
_SESSOES: dict[tuple, dict] = {}                      # (usuário, série) -> estado da tela (relatório, marcas)
_MAR: dict[str, dict] = {}                            # série -> {feitos, total, fim, erro, serie_nova}
DESC_MAR = "MAR do Ipê (NMAR)"
COR_CANAL = (255, 230, 60)
COR_RISCO = (255, 120, 255)
COR_ESTADO = {"ok": (70, 220, 100), "alerta": (255, 170, 40), "invade": (255, 70, 70)}
COR_ATM = (90, 230, 255)


# ------------------------------------------------------------------ acesso e volume
def _um(q: dict, k: str, padrao: str = "") -> str:
    return str((q.get(k) or [padrao])[0])


def _serie(c, s, study: str, series: str) -> tuple[str, str]:
    if not s.can("view"):
        raise PermissionError("sem permissão")
    if not study or not c.pode_ver(s, study):
        raise PermissionError("exame não visível")
    linhas = [x for x in c.repo.series_for_study(study) if getattr(x, "series_uid", None) == series]
    if not linhas:
        raise LookupError("série desconhecida")
    return study, series


def _volume(c, series: str) -> dict:
    with _LOCK:
        v = _VOLUMES.get(series)
        if v is not None:
            _VOLUMES.move_to_end(series)
            return v
    from ipe.imaging.estruturas import Grade
    from ipe.imaging.series import FrameCache, build_frames
    from ipe.imaging.volume import VolumeError, build_volume
    try:
        vol = build_volume(build_frames(c.repo.instances_for_series(series), series), FrameCache(max_mb=256))
    except VolumeError as e:
        raise ValueError(str(e)) from e
    n = np.cross(vol.row_dir, vol.col_dir)
    if abs(float(n[2])) < 0.8:
        raise ValueError("A odontologia precisa de uma série de cortes axiais (TC ou CBCT).")
    v = {"vol": vol, "grade": Grade.do_volume(vol), "t": time.time()}
    with _LOCK:
        _VOLUMES[series] = v
        while len(_VOLUMES) > _MAX_VOLUMES:
            _VOLUMES.popitem(last=False)
    return v


def _sessao(s, series: str) -> dict:
    with _LOCK:
        return _SESSOES.setdefault((s.username, series), {"relatorio": [], "marcas": {}, "atm": None, "atm_medidas": {},
                                                          "arco": None})


def _imagem(px: np.ndarray, esp: tuple[float, float]) -> dict:
    a = np.nan_to_num(np.asarray(px, np.float32), nan=float(np.nanmin(px)) if np.isfinite(px).any() else 0.0)
    a = np.clip(np.round(a), -32768, 32767).astype("<i2")
    return {"w": int(a.shape[1]), "h": int(a.shape[0]), "esp": [float(esp[0]), float(esp[1])],
            "dados": base64.b64encode(zlib.compress(a.tobytes(), 3)).decode("ascii")}


def _janela(vol) -> list:
    if vol.window:
        return [float(vol.window[0]), float(vol.window[1])]
    amostra = vol.data[::4, ::4, ::4]
    lo, hi = (float(x) for x in np.percentile(amostra, [1, 99.5]))
    return [hi - lo, (hi + lo) / 2]


# ------------------------------------------------------------------ arcada
def _chave(series: str) -> str:
    return f"arcada.{series}"


def _salva(c, series: str) -> dict | None:
    try:
        d = c.repo.get_app_setting(_chave(series), None)
    except Exception:  # noqa: BLE001
        return None
    return d if isinstance(d, dict) and d.get("pts") else None


def _gravar(c, series: str, arco, pts) -> None:
    dados = {"pts": np.asarray(pts, float).round(3).tolist(), "pitch": arco.pitch, "roll": arco.roll,
             **arco.extras_dict()}
    try:
        c.repo.set_app_setting(_chave(series), dados)
    except Exception:  # noqa: BLE001
        log.exception("odonto web: gravar a arcada")


def _montar(c, s, series: str, pts_mm, pitch=0.0, roll=0.0, extras=None, altura=None, alcance=None) -> dict:
    from ipe.imaging.dental import Arcada, CortesTransversais, PanoramicaArcada
    from ipe.imaging.volume import VolumeError
    v = _volume(c, series)
    vol = v["vol"]
    up = np.cross(vol.row_dir, vol.col_dir)
    try:
        arco = Arcada(vol, pts_mm, up=up, pitch=pitch, roll=roll)
    except VolumeError as e:
        raise ValueError(str(e)) from e
    ses = _sessao(s, series)
    anterior = ses.get("arco")
    if extras is not None:
        arco.aplicar_extras(extras)
    elif anterior is not None and anterior["arco"].vol is vol:
        arco.herdar(anterior["arco"])
    if altura:
        arco.pan_altura_mm = float(max(30, min(140, float(altura))))
    if alcance:
        arco.pan_alcance_mm = int(max(5, min(40, int(alcance))))
    ses["arco"] = {"arco": arco, "pan": PanoramicaArcada(arco), "cts": CortesTransversais(arco),
                   "pts": np.asarray(pts_mm, float)}
    return ses["arco"]


def _arco(c, s, series: str) -> dict:
    ses = _sessao(s, series)
    if ses.get("arco") is not None and ses["arco"]["arco"].vol is _volume(c, series)["vol"]:
        return ses["arco"]
    d = _salva(c, series)
    if not d:
        raise ValueError("Trace a arcada primeiro (ferramenta Arcada, no axial).")
    return _montar(c, s, series, d["pts"], d.get("pitch", 0.0), d.get("roll", 0.0), extras=d)


def _vox(vol, i, j, k) -> np.ndarray:
    """Ponto do navegador (canto do pixel em 0,0) no axial k -> mm do paciente."""
    return vol.voxel_to_patient(float(i) - 0.5, float(j) - 0.5, float(k))


def _no_axial(vol, P) -> list:
    i, j, k = vol.patient_to_voxel(np.asarray(P, float))
    return [float(i) + 0.5, float(j) + 0.5, float(k)]


def _info(c, s, series: str) -> dict:
    a = _arco(c, s, series)
    arco, pan, cts = a["arco"], a["pan"], a["cts"]
    vol = arco.vol
    caminho = [_no_axial(vol, P) for P in arco.path[::max(1, len(arco.path) // 200)]]
    return {"tem": True, "comprimento_mm": arco.length_mm, "pitch": arco.pitch, "roll": arco.roll,
            "pan": {"n": pan.n, "idx0": pan.idx0, "w": pan.cols, "h": pan.rows, "passo": arco.step},
            "cortes": {"n": cts.n, "idx0": cts.idx0, "w": cts.cols, "h": cts.rows, "passo": arco.step},
            "pontos": [_no_axial(vol, P) for P in a["pts"]], "caminho": caminho,
            "pan_altura": arco.pan_altura_mm, "pan_alcance": arco.pan_alcance_mm,
            "canais": {k: {"raio": arco.raio_do_canal(k), "visivel": arco.canais_visiveis.get(k, True)} for k in arco.canais},
            "implantes": [{"i": n, "diametro": im.diametro, "comprimento": im.comprimento, "modelo": im.modelo}
                          for n, im in enumerate(arco.implantes)],
            "dentes": sorted(arco.dentes), "riscos": [r["nome"] for r in arco.riscos]}


# ------------------------------------------------------------------ marcas (as do Ipê de mesa: _marcas_da_arcada)
def _distancia_canal(arco, imp):
    lado = arco.lado_do_ponto(imp.topo)
    cam = arco.canais.get(lado)
    if cam is None:
        return None, lado
    return imp.distancia_ao_caminho(cam, arco.raio_do_canal(lado)), lado


def _risco_do_implante(arco, imp):
    from ipe.imaging import dental_regioes as R
    melhor = None
    for nome in {r["nome"] for r in arco.riscos}:
        pts = [r["pt"] for r in arco.riscos if r["nome"] == nome]
        raio = max(r["raio"] for r in arco.riscos if r["nome"] == nome)
        d = R.distancia_ao_risco(imp, pts, raio)
        margem = R.RISCOS.get(nome, 2.0)
        if melhor is None or d - margem < melhor[1] - melhor[2]:
            melhor = (nome, d, margem)
    return melhor


def _estado_implante(arco, imp) -> tuple[str, float | None, tuple | None]:
    from ipe.imaging.dental_canal import estado_da_distancia
    d, _lado = _distancia_canal(arco, imp)
    est = estado_da_distancia(d) if d is not None else "ok"
    risco = _risco_do_implante(arco, imp)
    if risco is not None:
        est = max((est, estado_da_distancia(risco[1], risco[2])), key=("ok", "alerta", "invade").index)
    return est, d, risco


def _p(x, y):
    return [float(x) + 0.5, float(y) + 0.5]


def marcas(a: dict, k: int, extras: dict | None = None) -> dict:
    """{"pan": [...], "corte": [...]} para o corte transversal k (índice), em coordenadas de imagem."""
    arco, pan, cts = a["arco"], a["pan"], a["cts"]
    mp, mc = [], []
    col = arco.indice_no_caminho(cts.numero(k))
    mp.append({"tipo": "linha", "pts": [_p(col, -0.5), _p(col, pan.rows - 0.5)], "cor": (255, 160, 40), "larg": 1})
    for lado, caminho in arco.canais.items():
        if not arco.canais_visiveis.get(lado, True):
            continue
        raio = arco.raio_do_canal(lado)
        q = [pan.projetar(P) for P in caminho]
        mp.append({"tipo": "tubo", "pts": [_p(cc, rr) for cc, rr, _d in q], "larg_img": 2 * raio / arco.step, "cor": COR_CANAL})
        onde = cts.no_corte(k, caminho)
        if onde is not None:
            mc.append({"tipo": "circulo", "c": _p(*onde), "r": raio / arco.step, "cor": COR_CANAL, "texto": f"Canal {lado}"})
    for r in arco.riscos:
        cc, cl, _pr = pan.projetar(r["pt"])
        mp.append({"tipo": "circulo", "c": _p(cc, cl), "r": max(r["raio"], 1.0) / arco.step, "cor": COR_RISCO, "texto": r["nome"]})
        xc, yc, dist = cts.projetar(k, r["pt"])
        if abs(dist) <= max(r["raio"], 1.0) + 1.5:
            mc.append({"tipo": "circulo", "c": _p(xc, yc), "r": max(r["raio"], 1.0) / arco.step, "cor": COR_RISCO, "texto": r["nome"]})
    for n, imp in enumerate(arco.implantes):
        est, d, risco = _estado_implante(arco, imp)
        cor = COR_ESTADO[est]
        topo, ponta = pan.projetar(imp.topo), pan.projetar(imp.ponta)
        mp.append({"tipo": "tubo", "pts": [_p(topo[0], topo[1]), _p(ponta[0], ponta[1])], "larg_img": imp.diametro / arco.step,
                   "cor": cor, "alpha": 150, "implante": n})
        t, f = cts.projetar(k, imp.topo), cts.projetar(k, imp.ponta)
        if abs(t[2]) <= imp.diametro / 2 + 0.5 and abs(f[2]) <= imp.diametro / 2 + 0.5:
            vv = np.array([f[0] - t[0], f[1] - t[1]])
            nn = float(np.linalg.norm(vv))
            if nn > 1e-6:
                u = vv / nn
                nr = np.array([-u[1], u[0]]) * (imp.diametro / 2 / arco.step)
                A, B = np.array(t[:2]), np.array(f[:2])
                texto = (f"{imp.modelo} " if imp.modelo else "") + f"Ø{imp.diametro:g}×{imp.comprimento:g}"
                if d is not None:
                    texto += f" · canal {d:.1f} mm" if d >= 0 else " · INVADE O CANAL"
                if risco is not None:
                    texto += (f" · {risco[0].lower()} {risco[1]:.1f} mm" if risco[1] >= 0 else f" · INVADE: {risco[0].lower()}")
                mc.append({"tipo": "poligono", "pts": [_p(*(A + nr)), _p(*(B + nr)), _p(*(B - nr)), _p(*(A - nr))],
                           "cor": cor, "texto": texto, "ancora": _p(*(B + nr * 1.2)), "implante": n})
    for num, dd in (arco.dentes or {}).items():
        c_ = int(np.clip(np.searchsorted(arco.s, float(dd["s"])), 0, len(arco.s) - 1))
        sup = num[0] in "12"
        mp.append({"tipo": "texto", "c": _p(c_, pan.rows * (0.06 if sup else 0.94)), "texto": num, "cor": (120, 220, 255)})
    for m in (extras or {}).values():                    # altura óssea residual (na pan e no corte)
        if m.get("tipo") == "altura":
            P0, P1 = np.asarray(m["a"], float), np.asarray(m["b"], float)
            ap, bp = pan.projetar(P0), pan.projetar(P1)
            mp.append({"tipo": "linha", "pts": [_p(ap[0], ap[1]), _p(bp[0], bp[1])], "cor": (255, 90, 255), "larg": 2,
                       "texto": f"{m['h']:.1f} mm"})
            ac, bc = cts.projetar(k, P0), cts.projetar(k, P1)
            if abs(ac[2]) <= 1.5:
                mc.append({"tipo": "linha", "pts": [_p(ac[0], ac[1]), _p(bc[0], bc[1])], "cor": (255, 90, 255), "larg": 2,
                           "texto": f"{m['h']:.1f} mm"})
    return {"pan": mp, "corte": mc}


def _relatorio(ses: dict, texto: str) -> None:
    rel = ses["relatorio"]
    chave = texto.split(":", 1)[0]
    rel[:] = [t for t in rel if t.split(":", 1)[0] != chave] + [texto]


# ------------------------------------------------------------------ rotas
def estado(c, s, q: dict) -> dict:
    from ipe.imaging import dental_regioes as R
    from ipe.imaging import implantes_catalogo as IC
    study, series = _serie(c, s, _um(q, "study"), _um(q, "series"))
    v = _volume(c, series)
    vol = v["vol"]
    dz, dy, dx = float(vol.dz), float(vol.dy), float(vol.dx)
    nz, ny, nx = vol.data.shape
    linha = next((x for x in c.repo.series_for_study(study) if x.series_uid == series), None)
    cbct = R.parece_cbct((dz, dy, dx), (nz * dz, ny * dy, nx * dx), getattr(linha, "description", "") or "",
                         getattr(linha, "modality", "CT") or "CT")
    try:
        cad = c.repo.get_app_setting(IC.CHAVE_CADASTRO, None)
    except Exception:  # noqa: BLE001
        cad = None
    out = {"forma": [nz, ny, nx], "esp": [dx, dy, dz], "janela": _janela(vol), "cbct": bool(cbct),
           "aviso_hu": R.AVISO_HU if cbct else "", "riscos": list(R.RISCOS), "catalogo": IC.todas(cad if isinstance(cad, list) else None),
           "arcada": None, "relatorio": _sessao(s, series)["relatorio"], "mar": _estado_mar(series)}
    try:
        out["arcada"] = _info(c, s, series)
    except ValueError:
        pass
    return out


def axial(c, s, q: dict) -> dict:
    _study, series = _serie(c, s, _um(q, "study"), _um(q, "series"))
    vol = _volume(c, series)["vol"]
    k = int(max(0, min(vol.data.shape[0] - 1, int(_um(q, "k", "0")))))
    out = _imagem(vol.data[k], (vol.dy, vol.dx))
    out["k"] = k
    return out


def pan(c, s, q: dict) -> dict:
    _study, series = _serie(c, s, _um(q, "study"), _um(q, "series"))
    a = _arco(c, s, series)
    p = a["pan"]
    idx = int(max(0, min(p.n - 1, int(_um(q, "idx", str(p.idx0))))))
    p.set_slab(float(_um(q, "slab", "0") or 0), "avg")
    img = p.image(idx)
    out = _imagem(img.pixels, (a["arco"].step, a["arco"].step))
    k = int(_um(q, "k", str(a["cts"].idx0)))
    out.update(idx=idx, prof_mm=p.profundidade(idx), marcas=marcas(a, k, _sessao(s, series)["marcas"])["pan"])
    return out


def corte(c, s, q: dict) -> dict:
    _study, series = _serie(c, s, _um(q, "study"), _um(q, "series"))
    a = _arco(c, s, series)
    t = a["cts"]
    k = int(max(0, min(t.n - 1, int(_um(q, "k", str(t.idx0))))))
    t.set_slab(float(_um(q, "slab", "0") or 0), "avg")
    img = t.image(k)
    out = _imagem(img.pixels, (a["arco"].step, a["arco"].step))
    seg = t.segmento(k)
    out.update(k=k, numero=t.numero(k), marcas=marcas(a, k, _sessao(s, series)["marcas"])["corte"],
               no_axial=[_no_axial(a["arco"].vol, P) for P in seg])
    return out


def _ponto(a: dict, d: dict) -> np.ndarray:
    """O ponto (mm) que o navegador clicou: {"plano": "axial"|"pan"|"corte"|"atm", "idx", "u", "v"}."""
    plano = str(d.get("plano") or "")
    u, v = float(d["u"]) - 0.5, float(d["v"]) - 0.5
    if plano == "pan":
        return a["pan"].ponto3d(int(d["idx"]), u, v)
    if plano == "corte":
        return a["cts"].ponto3d(int(d["idx"]), u, v)
    raise ValueError("plano")


def _ponto_qualquer(c, s, series: str, d: dict) -> np.ndarray:
    plano = str(d.get("plano") or "")
    if plano == "axial":
        vol = _volume(c, series)["vol"]
        return _vox(vol, d["u"], d["v"], d["idx"])
    if plano == "atm":
        ses = _sessao(s, series)
        if not ses.get("atm"):
            raise ValueError("Desenhe a linha da ATM primeiro.")
        return _atm_ponto(ses["atm"], int(d["idx"]), float(d["u"]) - 0.5, float(d["v"]) - 0.5)
    return _ponto(_arco(c, s, series), d)


def _resposta(c, s, series: str, msg: str = "", **extra) -> dict:
    out = {"mensagem": msg, "arcada": None, "relatorio": _sessao(s, series)["relatorio"]}
    try:
        out["arcada"] = _info(c, s, series)
    except ValueError:
        pass
    out.update(extra)
    return out


def arcada(c, s, d: dict) -> dict:
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    vol = _volume(c, series)["vol"]
    pts = [_vox(vol, *p[:3]) for p in d.get("pontos") or []]
    if len(pts) < 3:
        raise ValueError("Marque pelo menos 3 pontos para a arcada (do último molar de um lado ao do outro).")
    ses = _sessao(s, series)
    anterior = ses.get("arco")
    pitch = float(d.get("pitch", anterior["arco"].pitch if anterior else 0.0) or 0.0)
    roll = float(d.get("roll", anterior["arco"].roll if anterior else 0.0) or 0.0)
    extras = None
    if anterior is None:
        salvo = _salva(c, series)
        if salvo:
            extras = salvo                                  # canais e implantes de antes continuam (são 3D)
    a = _montar(c, s, series, pts, pitch, roll, extras=extras, altura=d.get("pan_altura"), alcance=d.get("pan_alcance"))
    _gravar(c, series, a["arco"], a["pts"])
    return _resposta(c, s, series, f"Arcada: {a['arco'].length_mm:.0f} mm.")


def detectar(c, s, d: dict) -> dict:
    from ipe.imaging.dental_canal import detectar_arcada
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    vol = _volume(c, series)["vol"]
    k = int(d.get("k", vol.data.shape[0] // 2))
    k0, k1 = max(0, k - 3), min(vol.data.shape[0], k + 4)
    img = vol.data[k0:k1].max(axis=0)
    pts = detectar_arcada(img, float(min(vol.dx, vol.dy)))
    if not pts:
        raise ValueError("Não achei a arcada neste corte. Vá a um corte que passe pelos dentes e marque à mão.")
    return {"pontos": [[float(x) + 0.5, float(y) + 0.5, k] for x, y in pts]}


def orientar(c, s, d: dict) -> dict:
    """Inclinação (pitch, roll), altura e alcance da panorâmica — ou o plano oclusal automático."""
    from ipe.imaging import dental_oclusal as DO
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    a = _arco(c, s, series)
    arco = a["arco"]
    msg = ""
    if d.get("automatico"):
        out = DO.plano_oclusal(arco)
        pitch, roll = out["pitch"], out["roll"]
        msg = (f"Plano oclusal automático: inclinação {pitch:+.1f}°, rolagem {roll:+.1f}° ({out['n_pontos']} pontos, "
               f"desvio {out['residuo_mm']:.1f} mm).")
    else:
        pitch, roll = float(d.get("pitch", arco.pitch)), float(d.get("roll", arco.roll))
    a = _montar(c, s, series, a["pts"], pitch, roll, altura=d.get("pan_altura"), alcance=d.get("pan_alcance"))
    _gravar(c, series, a["arco"], a["pts"])
    return _resposta(c, s, series, msg)


def canal(c, s, d: dict) -> dict:
    from ipe.imaging.curved import smooth_path
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    a = _arco(c, s, series)
    arco = a["arco"]
    acao = str(d.get("acao") or "")
    if acao in ("apagar", "alternar"):
        lado = str(d.get("lado") or "")
        if acao == "apagar":
            arco.canais.pop(lado, None)
        else:
            arco.canais_visiveis[lado] = not arco.canais_visiveis.get(lado, True)
        _gravar(c, series, arco, a["pts"])
        return _resposta(c, s, series)
    if acao == "diametro":
        dm = float(d.get("diametro") or 3.0)
        for lado in ("D", "E"):
            arco.canal_raio[lado] = max(0.5, min(4.0, dm / 2))
        _gravar(c, series, arco, a["pts"])
        return _resposta(c, s, series, f"Diâmetro do canal: {dm:g} mm.")
    if d.get("semente"):
        from ipe.imaging.dental_canal import tracar_canal
        P = _ponto(a, d["semente"])
        try:
            cam = tracar_canal(arco, P)
        except ValueError:
            raise
        except Exception as e:  # noqa: BLE001
            log.exception("odonto web: rastrear o canal")
            raise ValueError("Não consegui rastrear o canal aqui. Use o canal manual.") from e
        lado = arco.lado_do_ponto(P)
        arco.canais[lado] = cam
        msg = (f"Canal {'direito' if lado == 'D' else 'esquerdo'} rastreado ({len(cam)} pontos, "
               f"{float(np.linalg.norm(np.diff(cam, axis=0), axis=1).sum()):.0f} mm). Confira nos cortes.")
    else:
        pts = np.asarray([_ponto(a, p) for p in d.get("pontos") or []], float)
        if len(pts) < 2:
            raise ValueError("Marque pelo menos 2 pontos do canal na panorâmica.")
        lado = arco.lado_do_ponto(pts.mean(axis=0))
        arco.canais[lado] = smooth_path(pts, 0.5)
        msg = f"Canal {'direito' if lado == 'D' else 'esquerdo'} marcado ({len(pts)} pontos)."
    arco.canais_visiveis[lado] = True
    _gravar(c, series, arco, a["pts"])
    return _resposta(c, s, series, msg)


def implante(c, s, d: dict) -> dict:
    from ipe.imaging.dental_canal import Implante, estado_da_distancia
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    a = _arco(c, s, series)
    arco = a["arco"]
    if str(d.get("acao") or "") == "apagar":
        i = int(d.get("i", -1))
        if 0 <= i < len(arco.implantes):
            arco.implantes.pop(i)
        _gravar(c, series, arco, a["pts"])
        return _resposta(c, s, series, "Implante apagado.")
    topo = _ponto(a, d["topo"])
    fim = _ponto(a, d["fim"]) if d.get("fim") else None
    i = arco.coluna_mais_proxima(topo)
    if fim is not None and float(np.linalg.norm(fim - topo)) > 1.0:
        eixo = fim - topo
    else:          # clique sem arrastar: vertical, para dentro do osso (abaixo do plano oclusal = mandíbula)
        eixo = -arco.up if float((topo - arco.path[i]) @ arco.up) <= 0 else arco.up.copy()
    eixo = eixo - float(eixo @ arco.tang[i]) * arco.tang[i]              # fica no plano do corte
    if float(np.linalg.norm(eixo)) < 1e-6:
        eixo = -arco.up
    diam = float(d.get("diametro") or 4.0)
    comp = float(d.get("comprimento") or 10.0)
    arco.implantes = [x for x in arco.implantes if float(np.linalg.norm(x.topo - topo)) > 3.0]
    imp = Implante(topo, eixo, diam, comp, str(d.get("modelo") or ""))
    arco.implantes.append(imp)
    _gravar(c, series, arco, a["pts"])
    dist, lado = _distancia_canal(arco, imp)
    if dist is None:
        msg = f"Implante Ø{diam:g}×{comp:g} mm colocado (sem canal marcado desse lado)."
    elif estado_da_distancia(dist) == "invade":
        msg = f"ATENÇÃO: o implante invade o canal {lado} ({-dist:.1f} mm dentro)."
    elif estado_da_distancia(dist) == "alerta":
        msg = f"Cuidado: o implante está a {dist:.1f} mm do canal {lado} (margem de segurança: 2 mm)."
    else:
        msg = f"Implante Ø{diam:g}×{comp:g} mm: {dist:.1f} mm do canal {lado}."
    risco = _risco_do_implante(arco, imp)
    if risco is not None:
        er = estado_da_distancia(risco[1], risco[2])
        if er == "invade":
            msg += f" ATENÇÃO: invade {risco[0].lower()} ({-risco[1]:.1f} mm dentro)."
        elif er == "alerta":
            msg += f" Cuidado: {risco[1]:.1f} mm de {risco[0].lower()} (margem {risco[2]:g} mm)."
        else:
            msg += f" {risco[0]}: {risco[1]:.1f} mm."
    return _resposta(c, s, series, msg, estado_implante=_estado_implante(arco, imp)[0])


def dente(c, s, d: dict) -> dict:
    from ipe.imaging import dental_oclusal as DO
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    a = _arco(c, s, series)
    arco = a["arco"]
    ses = _sessao(s, series)
    if str(d.get("acao") or "") == "limpar":
        arco.dentes = {}
        _gravar(c, series, arco, a["pts"])
        return _resposta(c, s, series)
    numero = str(d.get("numero") or "").strip()
    out = DO.numerar_pela_arcada(arco, _ponto(a, d["ponto"]), numero)
    sup = numero[0] in "12"
    arco.dentes = {k: v for k, v in (arco.dentes or {}).items() if (k[0] in "12") != sup}
    arco.dentes.update({k: {"s": v["s"]} for k, v in out.items()})
    _gravar(c, series, arco, a["pts"])
    nums = sorted(out, key=lambda k: out[k]["s"])
    _relatorio(ses, f"Dentes numerados ({'superior' if sup else 'inferior'}): {', '.join(nums)}. "
                    "Sugestão pela forma das coroas: confira na panorâmica.")
    return _resposta(c, s, series, f"{len(nums)} dentes numerados.")


def risco(c, s, d: dict) -> dict:
    from ipe.imaging import dental_regioes as R
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    a = _arco(c, s, series)
    arco = a["arco"]
    if str(d.get("acao") or "") == "limpar":
        arco.riscos = []
    else:
        nome = str(d.get("nome") or "")
        if nome not in R.RISCOS:
            raise ValueError("estrutura de risco desconhecida")
        P = _ponto_qualquer(c, s, series, d["ponto"])
        arco.riscos = [r for r in arco.riscos if not (r["nome"] == nome and float(np.linalg.norm(r["pt"] - P)) < 1.5)]
        arco.riscos.append({"nome": nome, "pt": P, "raio": R.RISCO_RAIO.get(nome, 1.0)})
    _gravar(c, series, arco, a["pts"])
    return _resposta(c, s, series)


def regiao(c, s, d: dict) -> dict:
    """altura (óssea residual), via aérea, seio maxilar, cisto do seio: o clique vira medida e texto do laudo."""
    from ipe.imaging import dental_medidas as DM
    from ipe.imaging import dental_regioes as R
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    v = _volume(c, series)
    vol, grade = v["vol"], v["grade"]
    ses = _sessao(s, series)
    tipo = str(d.get("tipo") or "")
    P = _ponto_qualquer(c, s, series, d["ponto"])
    dx, dy, dz = grade.espacamento
    ijk = tuple(float(x) for x in grade.para_ijk(P)[0])
    if tipo == "altura":
        out = R.altura_ossea_residual(vol.data, grade, P)
        ses["marcas"]["altura"] = {"tipo": "altura", "a": P.tolist(), "b": out["ponto_fim"], "h": out["altura_mm"]}
        txt = (f"Altura óssea residual: {out['altura_mm']:.1f} mm da crista até o ar do seio (na vertical). "
               "Em CBCT use como medida de distância, não de densidade.")
    elif tipo == "via_aerea":
        comp = float(d.get("comprimento_mm") or 80.0)
        seg = R.segmentar_cavidade(vol.data, (dz, dy, dx), ijk, (35.0, 35.0, comp / 2))
        res = R.resumo_via_aerea(seg["mascara"], (dz, dy, dx), seg["offset"])
        z_min = float(grade.para_mm([[0, 0, res["k_min"]]])[0][2])
        txt = (f"Via aérea: volume {res['volume_ml']:.1f} mL; área mínima {res['area_min_mm2']:.0f} mm² "
               f"(corte {res['k_min'] + 1}, z = {z_min:.1f} mm); área média {res['area_media_mm2']:.0f} mm²; "
               f"{res['extensao_mm']:.0f} mm analisados.")
        if seg["vazou"]:
            txt += " CUIDADO: a segmentação vazou para fora da via aérea; reduza o comprimento."
    elif tipo == "seio":
        out = R.analisar_seio(vol.data, (dz, dy, dx), ijk)
        txt = (f"Seio maxilar: ar {out['volume_ar_ml']:.1f} mL; espessamento mucoso/velamento "
               f"{out['volume_mucosa_ml']:.1f} mL ({out['velamento_pct']:.0f} % do seio); espessura máxima "
               f"estimada {out['espessamento_max_mm']:.0f} mm.")
        if out["vazou"]:
            txt += " CUIDADO: a delimitação pode ter vazado pelo óstio ou pela parede; confira."
        txt += " Estimativa: confira nos cortes."
    elif tipo == "cisto":
        out = DM.cisto_do_seio(vol.data, (dz, dy, dx), ijk)
        a_, b_, c_ = out["diametros_mm"]
        txt = (f"Lesão no seio maxilar (aspecto de cisto de retenção/pseudocisto): {out['volume_ml']:.2f} mL, "
               f"{a_:.0f} × {b_:.0f} × {c_:.0f} mm.")
        if out["vazou"]:
            txt += " CUIDADO: a delimitação encostou na borda da caixa; confira."
        txt += " Estimativa: confira nos cortes."
    else:
        raise ValueError("tipo")
    _relatorio(ses, txt)
    return _resposta(c, s, series, txt)


# ------------------------------------------------------------------ ATM
ATM_LARGURA_MM, ATM_ALTURA_MM = 40.0, 40.0


def _atm_ponto(atm: dict, n: int, u: float, v: float) -> np.ndarray:
    passo = atm["passo"]
    return (atm["centro"] + (n - atm["n"] // 2) * 1.0 * atm["normal"]
            + (u - atm["w"] // 2) * passo * atm["h"] - (v - atm["hh"] // 2) * passo * np.array([0, 0, 1.0]))


def atm(c, s, d: dict) -> dict:
    from ipe.imaging import dental_regioes as R
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    vol = _volume(c, series)["vol"]
    ses = _sessao(s, series)
    p0 = _vox(vol, *d["p0"][:3])
    p1 = _vox(vol, *d["p1"][:3])
    info = R.plano_da_atm(p0, p1)
    passo = max(min(vol.dx, vol.dy, vol.dz), 0.2)
    L = max(info["comprimento_mm"], 20.0)
    meio = vol.origin + vol.matrix() @ (np.array(vol.data.shape[::-1], float) / 2)
    lado = "esquerda" if float(info["centro"][0]) > float(meio[0]) else "direita"
    ses["atm"] = {"centro": np.asarray(info["centro"], float), "h": np.asarray(info["h"], float),
                  "normal": np.asarray(info["normal"], float), "n": int(L) | 1, "passo": float(passo),
                  "w": int(ATM_LARGURA_MM / passo) | 1, "hh": int(ATM_ALTURA_MM / passo) | 1, "lado": lado}
    a = ses["atm"]
    return {"n": a["n"], "w": a["w"], "h": a["hh"], "passo": passo, "lado": lado,
            "mensagem": f"ATM {lado}: cortes perpendiculares ao côndilo ({info['comprimento_mm']:.0f} mm de eixo). "
                        "Role para percorrer o côndilo; clique no meio da cabeça do côndilo para medir."}


def atm_imagem(c, s, q: dict) -> dict:
    from ipe.imaging.volume import sample_trilinear
    _study, series = _serie(c, s, _um(q, "study"), _um(q, "series"))
    vol = _volume(c, series)["vol"]
    a = _sessao(s, series).get("atm")
    if not a:
        raise ValueError("Desenhe a linha da ATM primeiro.")
    n = int(max(0, min(a["n"] - 1, int(_um(q, "n", str(a["n"] // 2))))))
    us, vs = np.arange(a["w"]), np.arange(a["hh"])
    base = a["centro"] + (n - a["n"] // 2) * a["normal"]
    P = (base[None, None, :] + ((us - a["w"] // 2) * a["passo"])[None, :, None] * a["h"][None, None, :]
         - ((vs - a["hh"] // 2) * a["passo"])[:, None, None] * np.array([0, 0, 1.0])[None, None, :])
    minv = np.linalg.inv(vol.matrix())
    f = sample_trilinear(vol.data, ((P - vol.origin) @ minv.T).astype(np.float32))
    f = np.where(np.isnan(f), float(vol.data.min()), f)
    out = _imagem(f, (a["passo"], a["passo"]))
    marcas_atm = []
    m = _sessao(s, series)["atm_medidas"].get(a["lado"])
    if m and m.get("n") == n:
        for nome, (pa, pb) in m["segmentos"].items():
            qa, qb = _atm_proj(a, n, pa), _atm_proj(a, n, pb)
            marcas_atm.append({"tipo": "linha", "pts": [qa, qb], "cor": COR_ATM, "larg": 2,
                               "texto": f"{nome[:3]}. {m['espacos'][nome]:.1f} mm"})
    out.update(n=n, marcas=marcas_atm, lado=a["lado"])
    return out


def _atm_proj(a: dict, _n: int, P) -> list:
    rel = np.asarray(P, float) - a["centro"]
    u = float(rel @ a["h"]) / a["passo"] + a["w"] // 2
    v = -float(rel[2]) / a["passo"] + a["hh"] // 2
    return [u + 0.5, v + 0.5]


def atm_medir(c, s, d: dict) -> dict:
    from ipe.imaging import dental_medidas as DM
    _study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    vol = _volume(c, series)["vol"]
    ses = _sessao(s, series)
    a = ses.get("atm")
    if not a:
        raise ValueError("Desenhe a linha da ATM primeiro.")
    n = int(d["idx"])
    P = _atm_ponto(a, n, float(d["u"]) - 0.5, float(d["v"]) - 0.5)
    out = DM.medir_atm(vol.data, vol.matrix(), vol.origin, P, a["h"], -np.array([0, 0, 1.0]))
    out["n"] = n
    ses["atm_medidas"][a["lado"]] = out
    txt = DM.texto_atm(ses["atm_medidas"])
    ses["relatorio"][:] = [t for t in ses["relatorio"] if not t.startswith("ATM ")] + [txt]
    return _resposta(c, s, series, txt)


# ------------------------------------------------------------------ redução do artefato metálico
def _estado_mar(series: str) -> dict | None:
    with _LOCK:
        m = _MAR.get(series)
        return dict(m) if m else None


def mar(c, s, d: dict) -> dict:
    """Começa a redução do artefato metálico (em segundo plano). A série corrigida é gravada no exame, como no Ipê;
    a original não muda."""
    study, series = _serie(c, s, str(d.get("study") or ""), str(d.get("series") or ""))
    with _LOCK:
        m = _MAR.get(series)
        if m and not m.get("fim"):
            return {"mar": dict(m)}
        _MAR[series] = {"feitos": 0, "total": 0, "fim": False, "erro": "", "serie_nova": ""}
    vol = _volume(c, series)["vol"]

    def trabalho():
        from ipe.imaging import dental_mar as DMAR
        from ipe.imaging.derived import save_plane_series
        from ipe.imaging.volume import MPRPlane

        def andar(feitos, total, *_a):
            with _LOCK:
                _MAR[series].update(feitos=int(feitos), total=int(total))
            return True
        try:
            out = DMAR.mar_volume(vol.data, progresso=andar)
            nova = dataclasses.replace(vol, data=out["data"])
            s_uid, _sops = save_plane_series(MPRPlane(nova, 0), c.repo.db, c.storage, description=DESC_MAR, progresso=andar)
            with _LOCK:
                _MAR[series].update(fim=True, serie_nova=s_uid, cortes=int(out["cortes"]))
            try:
                c.repo.audit("odonto", f"MAR (web): {out['cortes']} cortes", user=s.username, study_uid=study)
            except Exception:  # noqa: BLE001
                pass
        except Exception as e:  # noqa: BLE001
            log.exception("odonto web: MAR")
            with _LOCK:
                _MAR[series].update(fim=True, erro=str(e) or type(e).__name__)
    threading.Thread(target=trabalho, name="odonto-mar", daemon=True).start()
    return {"mar": _estado_mar(series)}


def _traduzir(r, lang: str):
    """Os textos do programa (mensagem, relatório, aviso) no idioma do navegador (`?lang=en|es`)."""
    if not lang or lang.startswith("pt"):
        return r
    from ipe.core.i18n import traduzir_para as _tp

    def _t(t, lg):
        return _tp(t, lg)
    if isinstance(r, dict):
        out = dict(r)
        for k in ("mensagem", "aviso_hu"):
            if isinstance(out.get(k), str) and out[k]:
                out[k] = _t(out[k], lang)
        if isinstance(out.get("relatorio"), list):
            out["relatorio"] = [_t(t, lang) for t in out["relatorio"]]
        if isinstance(out.get("mar"), dict) and out["mar"].get("erro"):
            out["mar"] = {**out["mar"], "erro": _t(out["mar"]["erro"], lang)}
        return out
    return r


def rota(c, s, method: str, acao: str, query: dict, corpo: dict, host: str = "") -> dict:
    lang = _um(query, "lang")
    try:
        return _traduzir(_rota(c, s, method, acao, query, corpo, host), lang)
    except ValueError as e:
        if lang and not lang.startswith("pt"):
            from ipe.core.i18n import traduzir_para
            raise ValueError(traduzir_para(str(e), lang)) from e
        raise


def _rota(c, s, method: str, acao: str, query: dict, corpo: dict, host: str = "") -> dict:
    if method == "GET":
        f = {"estado": estado, "axial": axial, "pan": pan, "corte": corte, "atm_imagem": atm_imagem}.get(acao)
        if f is not None:
            return f(c, s, query)
        if acao == "mar_estado":
            _study, series = _serie(c, s, _um(query, "study"), _um(query, "series"))
            return {"mar": _estado_mar(series)}
    if method == "POST":
        f = {"arcada": arcada, "detectar": detectar, "orientar": orientar, "canal": canal, "implante": implante,
             "dente": dente, "risco": risco, "regiao": regiao, "atm": atm, "atm_medir": atm_medir, "mar": mar}.get(acao)
        if f is not None:
            return f(c, s, corpo)
    raise LookupError("rota")
