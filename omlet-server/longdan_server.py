"""Servidor longdan (reimplementacao parcial) - fase handshake.

Responde o "hello challenge" (md0 -> nd0) com a prova NaCl correta e loga tudo
o que vier depois (o 'he' de autenticacao), pra ir implementando passo a passo.

Envelope: {"q":{"#":id,"*":{md0}}}  ->  {"r":{"#":id,"*":{nd0}}}
nd0.r = SHA256(0x01 || ECDH(serverPriv, clientPub) || clientChallenge)

Rodar: python longdan_server.py   (0.0.0.0:8000)
"""
import asyncio
import base64
import hashlib
import json
import os
import sys
import time

import websockets
import nacl.bindings

# chave privada do IDP (par da chave publica colocada no oml_pk.json)
IDP_PRIV = base64.b64decode("YE8FCOfQG2AvcQ2N6HQl/fTPqtjZvxry5sbyte5pTeI=")


def b64d(s):
    return base64.b64decode(s)


def b64e(b):
    return base64.b64encode(b).decode()


def ts():
    return time.strftime("%H:%M:%S")


async def handler(ws):
    path = getattr(ws, "path", "?")
    print(f"\n[{ts()}] === CONEXAO {path} ===", flush=True)
    state = {}
    try:
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except Exception:
                print(f"  (nao-json {len(raw)}B) {raw[:120]!r}", flush=True)
                continue

            if "q" not in msg:
                print(f"  ?? {json.dumps(msg)[:200]}", flush=True)
                continue

            q = msg["q"]
            rid = q.get("#")
            payload_keys = [k for k in q.keys() if k != "#"]

            if "*" in q:  # md0 = hello challenge
                md0 = q["*"]
                client_pub = b64d(md0["k"])
                client_chal = b64d(md0["c"])
                shared = nacl.bindings.crypto_scalarmult(IDP_PRIV, client_pub)
                state["shared"] = shared
                state["client_chal"] = client_chal
                server_chal = os.urandom(32)
                state["server_chal"] = server_chal
                r = hashlib.sha256(bytes([1]) + shared + client_chal).digest()
                nd0 = {"c": b64e(server_chal), "r": b64e(r), "z": int(time.time() * 1000)}
                await ws.send(json.dumps({"r": {"#": rid, "*": nd0}}))
                print(f"  <- hello #{rid} (a={md0.get('a')})  -> nd0 ok", flush=True)

            elif "+" in q:  # he = autenticacao/registro de device -> responde ie (cluster)
                he = q["+"]
                # sanity: confere a prova do cliente (digest2 = SHA256(0x02||shared||serverChal))
                try:
                    exp = hashlib.sha256(bytes([2]) + state["shared"] + state["server_chal"]).digest()
                    ok = (b64d(he.get("c", "")) == exp)
                except Exception:
                    ok = "?"
                print(f"  <- he #{rid} device={he.get('m')}/{he.get('d')} id={he.get('i')} prova_cliente={ok}", flush=True)
                # ie.l = cluster mais proximo (ONE -> nosso servidor)
                await ws.send(json.dumps({"r": {"#": rid, "+": {"l": "ONE"}}}))
                print(f"  -> ie enviado (cluster ONE)", flush=True)

            elif "-" in q:  # rp0 = keepalive -> responde sp0 {"t": tempo}
                await ws.send(json.dumps({"r": {"#": rid, "-": {"t": int(time.time() * 1000)}}}))
                # (silencioso; keepalive a cada 28s)

            else:
                # qualquer outra request: logar cru e mandar ack vazio pra nao travar
                print(f"  <- RPC #{rid} campos={payload_keys}: {json.dumps(q)[:600]}", flush=True)
                if rid is not None:
                    await ws.send(json.dumps({"r": {"#": rid}}))
    except Exception as e:
        print(f"[{ts()}] === FECHOU: {type(e).__name__}: {e} ===", flush=True)


async def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    async with websockets.serve(handler, "0.0.0.0", port, max_size=None):
        print(f"[{ts()}] longdan server (handshake) em 0.0.0.0:{port}", flush=True)
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
