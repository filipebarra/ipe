"""O trabalhador do ditado (0.100.171) — roda no ambiente próprio `venv_ditado` (faster-whisper + sounddevice).

Não importa nada do Ipê. Dois modos:

    python ditado_trabalhador.py --modelo PASTA --idioma pt --prompt "…"            (grava do microfone)
    python ditado_trabalhador.py --modelo PASTA --idioma pt --arquivo fala.wav       (transcreve um WAV)

Gravando: começa a gravar na hora e carrega o modelo ao mesmo tempo (o carregamento não atrasa a fala). Escreve
`GRAVANDO` quando o microfone abriu e `NIVEL <0-100>` umas 5 vezes por segundo. Lê da entrada padrão: `parar` encerra
a gravação e transcreve; `cancelar` (ou a entrada fechada) sai sem transcrever. A resposta é UMA linha JSON no fim:
{"texto": …, "segundos_de_audio": …, "segundos": …} ou {"erro": …}.

CPU, int8: o caminho para quem não tem placa de vídeo.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time

TAXA = 16000


def responder(d: dict) -> None:
    print(json.dumps(d, ensure_ascii=False), flush=True)


def carregar(pasta: str):
    from faster_whisper import WhisperModel
    import os
    threads = max(1, int(os.environ.get("IPE_NUCLEOS") or 0) or (os.cpu_count() or 4))   # 0.100.187: o limite do Ipê
    return WhisperModel(pasta, device="cpu", compute_type="int8", cpu_threads=threads)


def transcrever(modelo, audio, idioma: str, prompt: str) -> str:
    segs, _info = modelo.transcribe(audio, language=idioma or None, initial_prompt=prompt or None, beam_size=5,
                                    vad_filter=True, condition_on_previous_text=False)
    return " ".join(s.text.strip() for s in segs).strip()


def ler_wav(caminho: str):
    import wave
    import numpy as np
    with wave.open(caminho, "rb") as w:
        n, larg, taxa, canais = w.getnframes(), w.getsampwidth(), w.getframerate(), w.getnchannels()
        bruto = w.readframes(n)
    if larg != 2:
        raise RuntimeError("o WAV precisa ser PCM de 16 bits")
    a = np.frombuffer(bruto, dtype=np.int16).astype(np.float32) / 32768.0
    if canais > 1:
        a = a.reshape(-1, canais).mean(axis=1)
    if taxa != TAXA:                                    # reamostragem linear simples
        x = np.linspace(0, len(a), int(len(a) * TAXA / taxa), endpoint=False)
        a = np.interp(x, np.arange(len(a)), a).astype(np.float32)
    return a


def gravar_e_transcrever(args) -> int:
    import numpy as np
    import sounddevice as sd

    blocos: list = []
    nivel = [0.0]
    estado = {"comando": ""}
    pronto = threading.Event()
    modelo: dict = {}

    def carregar_em_paralelo():
        try:
            modelo["m"] = carregar(args.modelo)
        except Exception as e:  # noqa: BLE001
            modelo["erro"] = str(e)
        pronto.set()

    def ouvir_entrada():
        for linha in sys.stdin:
            c = linha.strip().lower()
            if c in ("parar", "cancelar"):
                estado["comando"] = c
                return
        estado["comando"] = estado["comando"] or "cancelar"          # a entrada fechou: o Ipê foi embora

    def chegou(dados, _frames, _tempo, _status):
        blocos.append(dados[:, 0].copy())
        nivel[0] = float(np.sqrt(np.mean(dados[:, 0] ** 2)))

    threading.Thread(target=carregar_em_paralelo, daemon=True).start()
    threading.Thread(target=ouvir_entrada, daemon=True).start()
    try:
        fluxo = sd.InputStream(samplerate=TAXA, channels=1, dtype="float32", callback=chegou,
                               device=args.dispositivo if args.dispositivo is not None else None)
    except Exception as e:  # noqa: BLE001
        responder({"erro": f"não consegui abrir o microfone: {e}"})
        return 2
    t0 = time.time()
    with fluxo:
        print("GRAVANDO", flush=True)
        while not estado["comando"]:
            if time.time() - t0 > args.maximo:
                break
            print(f"NIVEL {min(100, int(nivel[0] * 400))}", flush=True)
            time.sleep(0.2)
    if estado["comando"] == "cancelar":
        responder({"cancelado": True})
        return 0
    audio = np.concatenate(blocos) if blocos else np.zeros(0, dtype=np.float32)
    seg_audio = len(audio) / TAXA
    if seg_audio < 0.3:
        responder({"texto": "", "segundos_de_audio": round(seg_audio, 1), "segundos": 0})
        return 0
    print("TRANSCREVENDO", flush=True)
    pronto.wait()
    if "erro" in modelo:
        responder({"erro": f"não consegui carregar o modelo do Whisper: {modelo['erro']}"})
        return 3
    t1 = time.time()
    texto = transcrever(modelo["m"], audio, args.idioma, args.prompt)
    responder({"texto": texto, "segundos_de_audio": round(seg_audio, 1), "segundos": round(time.time() - t1, 1)})
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Ditado do Ipê (faster-whisper, CPU)")
    ap.add_argument("--modelo", required=True)
    ap.add_argument("--idioma", default="pt")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--arquivo", default="")
    ap.add_argument("--dispositivo", type=int, default=None)
    ap.add_argument("--maximo", type=float, default=600.0, help="segundos máximos de gravação")
    args = ap.parse_args(argv)
    try:
        if args.arquivo:
            t1 = time.time()
            audio = ler_wav(args.arquivo)
            texto = transcrever(carregar(args.modelo), audio, args.idioma, args.prompt)
            responder({"texto": texto, "segundos_de_audio": round(len(audio) / TAXA, 1),
                       "segundos": round(time.time() - t1, 1)})
            return 0
        return gravar_e_transcrever(args)
    except Exception as e:  # noqa: BLE001
        responder({"erro": str(e)})
        return 1


if __name__ == "__main__":
    sys.exit(main())
