# Protocolo Longdan (Omlet Arcade) — engenharia reversa

Mapa do protocolo de rede do Omlet Arcade (`mobisocial.arcade` v1.111.9), decodificado
a partir do APK (`omlet-jadx/`) e validado capturando o tráfego real do app contra um
servidor Python próprio (`omlet-server/longdan_server.py`).

> **Contexto**: o serviço Omlet Arcade foi desligado em 30/06/2023; todos os servidores
> (`*.omlet.me` e o staging `*.omapi.net`) estão fora do ar. Objetivo deste trabalho:
> reapontar o app para um servidor pessoal e reimplementar o protocolo para "usar o app"
> offline. A camada de transporte + cripto + handshake está **feita e provada no device**;
> falta a camada de **conta** (ver o fim).

---

## 1. Como o app descobre o backend

`mobisocial/longdan/a.java` (ClusterIdentities) carrega `res/raw/oml_pk.json` (escolhido
pelo config `omlet.server`: ausente/"Prod"→`oml_pk`, "Dev/Stage/Test"→`oml_*pk`). O JSON tem:

```json
{
  "ClusterEndpoints": {"ONE": ["https://us.omlet.me"], ...},
  "ClusterKeys":      {"ONE": "<base64 32B chave publica NaCl>", ...},
  "DefaultCluster":   "ONE",
  "IdpEndpoints":     ["https://idp.omlet.me"],
  "IdpKey":           "<base64 32B>",
  "ReadOnlyEndpoints":["https://arcade.omlet.me"],
  "ReadOnlyKey":      "<base64 32B>"
}
```

**Redirect**: substituir esse arquivo (`omlet-modifications/res/raw/oml_pk.json`) apontando
todos os endpoints para o servidor pessoal e todas as chaves para a **nossa** chave pública
Curve25519. Isso é o que faz o app conectar em nós (não o override do `AppConfigurationFactory`,
que exige `override(Context,String,String)` — a `ConfigServerActivity` chamava a assinatura
errada e nunca funcionou; de qualquer modo o `oml_pk.json` é o ponto certo).

## 2. Transporte

`WsRpcConnection` usa OkHttp: `newWebSocket(url)` com a URL do endpoint + `/device`
(ou `/readonlydevice`). Se o endpoint for **`http://`**, conecta em **ws:// puro (sem TLS)** —
por isso usamos `http://IP:8000` no `oml_pk.json` e liberamos cleartext no
`network_security_config.xml`.

Conexões observadas: `/readonlydevice` (guest) e `/device` (principal/conta).

## 3. Envelope (serialização JSON — `et/a.java`)

`RpcWrapper`: `{"q": <request>}` (cliente→servidor) ou `{"r": <response>}` (servidor→cliente).

Request base (`ou0`) e response base (`bv0`) têm `#` (id) e campos por tipo:

| chave | tipo (req `ou0`) | tipo (resp `bv0`) |
|---|---|---|
| `*` | `md0` (hello) | `nd0` (hello resp) |
| `+` | `he` (auth device) | `ie` (cluster) |
| `-` | `rp0` (keepalive) | `sp0` (keepalive resp) |

Exemplo real: `{"q":{"#":1,"*":{...md0...}}}` → `{"r":{"#":1,"*":{...nd0...}}}`.

## 4. Handshake (autenticação mútua Curve25519 — `cp/b.java`)

`cp.b` é Curve25519 padrão (NaCl). Chaves de 32B. Fluxo:

1. **Cliente → `md0`** (hello): `k`=chave pública do cliente (`base·J`), `c`=desafio
   aleatório (32B), `a`=K (16B), `z`=true.
2. **Servidor → `nd0`**: `c`=desafio do servidor (≥32B aleatório),
   **`r` = SHA256(0x01 ‖ shared ‖ desafioCliente)**, `z`=timestamp(ms).
   - `shared = X25519(serverPriv, k)` = `X25519(J, serverPub)` (comuta).
   - O cliente valida `r`; se bater, confia no servidor.
3. **Cliente → `he`** (via `+`): `r` = SHA256(0x02 ‖ shared ‖ desafioServidor) (prova de volta),
   `c` = SHA256(apiSecret ‖ desafioServidor), + infos do device (`d` modelo, `m` fabricante,
   `f` fingerprint, `i` deviceId, `l` idioma, `v` versão, `Z` tz-offset...).
4. **Servidor → `ie`** (via `+`): `l` = cluster mais próximo (ex.: `"ONE"`). O cliente entra
   em `State.AUTHENTICATED`.

Implementado e **validado**: o app aceita o `nd0` e segue o fluxo. Ver `longdan_server.py`.

## 5. Keepalive (`rp0`/`sp0`)

A cada 28s o cliente manda `rp0` (via `-`): `{"l":<rtt>,"n":28000}`. O servidor deve
responder `sp0` (via `-`): `{"t":<timestamp ms>}`. Sem resposta → "keepalive failed" e cai.
Implementado.

## 6. Conta (FALTA — o bloqueio atual)

A criação/login de conta passa pelo `idpClient()` (conexão com `IdpEndpoints`), chamando:

```
b.z zVar = (b.z) idpClient().callSynchronous(new b.qb(), b.z.class);
```

- `qb` = "conectar conta" → `z` = resposta com a conta (`z.f59246a` = account id;
  `z.f59684a` = detalhes; omletId via identidade `be0`).
- `signinOrCreateGuestAccountBlocking(...)` usa `k31` → `z` (criar/entrar conta guest).
- `ClientAuthUtils`/`ClientIdentityUtils` tocam **~25 tipos** (`qb, z, k31, nz0, be0, me, ne,
  er, hn0, ...`). Depois, `SetUserProfileNameJobHandler` seta o omletId (a "ID de usuário").

**Problema observado**: ao tocar "CONTINUAR" na tela de criar conta, o RPC fica enfileirado e
é esvaziado em `WsRpcConnectionHandler.onSocketConnected`, mas o `call` **falha no cliente
antes de chegar ao servidor** (a `/device` fica `ESTABLISHED` no TCP, mas nenhum RPC de conta
é logado). Ou seja, o estado "autenticado-com-conta" que esse RPC exige ainda não está montado
pelo nosso handshake. Como o RPC não sai, **não dá para capturá-lo** — a implementação do
`qb`/`z` teria que ser feita pelo código (decodificar os ~25 tipos + persistir a conta +
devolvê-la nas reconexões + servir perfil/feed). É um projeto à parte.

## 7. Como rodar o que já funciona

```bash
# servidor (handshake + keepalive + auth guest)
cd omlet-server
./.venv/Scripts/python.exe longdan_server.py 8000     # escuta 0.0.0.0:8000

# captura crua do protocolo (para decodificar novas mensagens)
./.venv/Scripts/python.exe longdan_capture.py 8000
```

APK: gerado pelo workflow `.github/workflows/build-apk.yml` (branch `fix/ci-apk-build`),
que decodifica o APK original, substitui `res/raw/oml_pk.json` (redirect), libera cleartext,
injeta a `ConfigServerActivity`, recompila (apktool 2.9.3 + aapt2) e assina.
Instalar: `adb install omlet-arcade-mod.apk`. O celular precisa alcançar o IP do PC na LAN
(ou `adb reverse tcp:8000 tcp:8000`).

## 8. Arquivos-chave (no APK decodificado)

| Arquivo | Papel |
|---|---|
| `mobisocial/longdan/a.java` | carrega `oml_pk.json` (endpoints+chaves) |
| `mobisocial/longdan/net/WsRpcConnection.java` | transporte WS + handshake |
| `mobisocial/longdan/net/RpcWrapper.java` | envelope `q`/`r` |
| `mobisocial/longdan/b.java` | TODAS as mensagens (`md0,nd0,he,ie,rp0,sp0,qb,z,...`) |
| `cp/b.java` | Curve25519 (NaCl) |
| `et/a.java` | serializador JSON |
| `mobisocial/omlib/client/ClientAuthUtils.java` | fluxo de conta (`qb`→`z`) |
