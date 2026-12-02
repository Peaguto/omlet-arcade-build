"""Servidor WebSocket de CAPTURA do protocolo longdan.

Objetivo: ver os frames reais que o app Omlet envia ao conectar (o "hello
challenge" e o que vem depois), pra reimplementar o handshake.

Nao responde protocolo ainda - so loga tudo (texto e binario) e mantem a
conexao aberta o maximo possivel.

Rodar: python longdan_capture.py   (escuta em 0.0.0.0:8000)
"""
import asyncio
import datetime
import sys

import websockets


def ts():
    return datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]


async def handler(ws):
    path = getattr(ws, "path", "?")
    peer = getattr(ws, "remote_address", ("?",))[0]
    print(f"\n[{ts()}] === CONEXAO path={path} de {peer} ===", flush=True)
    try:
        async for msg in ws:
            if isinstance(msg, (bytes, bytearray)):
                b = bytes(msg)
                print(f"[{ts()}] <- BIN {len(b)}B", flush=True)
                print(f"           hex : {b[:300].hex()}", flush=True)
                txt = b.decode("utf-8", "replace")
                if sum(c.isprintable() or c in '\r\n\t' for c in txt) > len(txt) * 0.7:
                    print(f"           utf8: {txt[:600]}", flush=True)
            else:
                print(f"[{ts()}] <- TXT {len(msg)}B: {msg[:800]}", flush=True)
    except Exception as e:
        print(f"[{ts()}] === FECHOU: {type(e).__name__}: {e} ===", flush=True)


async def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    async with websockets.serve(handler, "0.0.0.0", port, max_size=None):
        print(f"[{ts()}] captura WS escutando em 0.0.0.0:{port}", flush=True)
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
