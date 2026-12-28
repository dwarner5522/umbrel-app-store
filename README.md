# dwarner5522 App Store for umbrelOS

A community app store for [umbrelOS](https://umbrel.com) with fourteen apps. The first two are listed under **Verus Coin**, the next two under **Zecnero**, then **Monero Datum** under **Crypto**, three under **Mining**, one each under **Bitcoin** and **Developer**, two under **Networking**, one under **Files**, and the last under **AI**:

- **Verus Node** (`dwarner-verus`) – a Verus (VRSC) full node running the official `verusd`, together with an Electrum server for lite wallets such as Verus Desktop. One dashboard shows sync progress, peers, the Electrum index and the connection details. It runs two images: [dwarner5522/umbrel-verus](https://github.com/dwarner5522/umbrel-verus) (node and dashboard) and [dwarner5522/umbrel-verus-electrum](https://github.com/dwarner5522/umbrel-verus-electrum) (ElectrumX).

- **Verus Datum** (`dwarner-verus-datum`) – a stratum server for solo mining Verus with your own miners, using block templates from Verus Node. Block rewards are paid straight to the R-address you enter. It requires Verus Node. The image is built from [dwarner5522/umbrel-verus-datum](https://github.com/dwarner5522/umbrel-verus-datum), which runs [verus-datum-cli](https://github.com/dwarner5522/verus-datum-cli).
- **Zecnero Node** (`dwarner-zecnero`) – a Zecnero (ZMR) full node running `zecnerod`, with a password-protected RPC port for the Zecnero desktop wallet, miners and other software, and a dashboard. The image is built from [dwarner5522/umbrel-zecnero](https://github.com/dwarner5522/umbrel-zecnero), which compiles zecnerod from the [project's source](https://gitlab.com/zecnero/zecnerod).
- **Zecnero Datum** (`dwarner-zecnero-datum`) – a stratum server for solo mining Zecnero with your own miners, using block templates from Zecnero Node. Block rewards are paid straight to the address you enter. It requires Zecnero Node. The image is built from [dwarner5522/umbrel-zecnero-datum](https://github.com/dwarner5522/umbrel-zecnero-datum).
- **Monero Datum** (`dwarner-monero-datum`) – a stratum server for solo mining Monero with your own miners, using block templates from Umbrel's own Monero Node app, which it requires. Block rewards are paid straight to the address you enter. The image is built from [dwarner5522/umbrel-monero-datum](https://github.com/dwarner5522/umbrel-monero-datum).
- **Dualminer Control** (`dwarner-dualminer`) – a control panel for Orange Pi 5 boards running [dualminer](https://github.com/dwarner5522/dual-cpu-miner-orangepi5), the Monero / Zecnero and Verus dual CPU miner. It shows every board on your network and switches one or all of them between Monero + Verus, Zecnero + Verus, Monero only, Zecnero only or Verus only. It needs neither of the other apps. The panel's code is in this repository, in `dwarner-dualminer/app`, and runs on the stock `python` image.
- **Hash Tunnel** (`dwarner-hash-tunnel`) – gives a Verus Proxy and an XMRig-Proxy on your network a public address through [playit.gg](https://playit.gg), so rented hashrate can mine through them without opening a port on your router. It needs a playit.gg account with a Premium plan. The image is built from [dwarner5522/umbrel-hash-xmr-verus](https://github.com/dwarner5522/umbrel-hash-xmr-verus).
- **Hash Rental** (`dwarner-hash-rental`) – rents Monero (RandomX) and Verus (VerusHash) hashrate on [MiningRigRentals](https://www.miningrigrentals.com) and points it at your proxies through Hash Tunnel, which it needs on the same Umbrel. It starts in rehearsal and spends Bitcoin from your MiningRigRentals balance only once you go live. The image is built from [dwarner5522/umbrel-hash-rental](https://github.com/dwarner5522/umbrel-hash-rental).
- **Core Lightning (blake2b)** (`dwarner-core-lightning`) – a Core Lightning node with BLAKE2b support and its web interface, taken from the [Horizon-btc/Bitcoin-store](https://github.com/Horizon-btc/Bitcoin-store) app with an image that also runs on arm64, such as the Orange Pi 5. It needs Bitcoin Knots (`bitcoin-knots`) or Knots (BLAKE2b) Companion (`paulscode-knots-blake2b`, from [paulscode/umbrel-store](https://github.com/paulscode/umbrel-store)): pick one when you install it, or later in the app's settings. It refuses to connect to Bitcoin Node or any other node, and on Umbrel 0.5.4, which has no node picker, it cannot be installed without Bitcoin Node. It uses the same addresses and ports as Umbrel's own Core Lightning app, so install only one of the two.
- **Umbrel MCP Server** (`dwarner-mcp`) – an [MCP](https://modelcontextprotocol.io) server for Umbrel 0.5.4, so AI agents such as Claude Code and Claude Desktop can check on the Umbrel and, if you let them, work with it. Each area (Umbrel system, Verus Node, app logs & containers, Bitcoin / Lightning) has one switch for reading and one for making changes, all off at first. Agents connect with an access token shown in the app. Its code is in this repository, in `dwarner-mcp/app`, and runs on the stock `python` image. See [Connecting AI agents](#connecting-ai-agents-with-umbrel-mcp-server).
- **LLARP** (`dwarner-llarp`) – runs llarpd, the daemon of [LLARP](https://github.com/majestrate/llarp) (a stakeless fork of Lokinet), with a control page. By default the Umbrel is a router node that relays traffic for the network and has a `.snode` address; a switch makes it a client node with a `.loki` address that leads other LLARP users to your Umbrel's login page. The image is built from [dwarner5522/llarp-control](https://github.com/dwarner5522/llarp-control). See [Running LLARP](#running-llarp).
- **XMR LLARP Snode** (`dwarner-xmr-llarp-snode`) – an XMR LLARP service node: an LLARP relay plus a node of the snode ledger, which records registrations, Monero stakes and payouts. It has no wallet: the operator registers, stakes and gets paid from the XMR LLARP Wallet, by pasting in the registration line the app makes. It needs the Monero Node app and can run next to LLARP. It can also run a mining gateway (off until you turn it on), so XMR LLARP Clients pay for access by mining Monero through it. A development release, on a test ledger. The image is built from [dwarner5522/xmr-llarp-snode](https://github.com/dwarner5522/xmr-llarp-snode).
- **Drive Manager** (`dwarner-drives`) – a read-only dashboard for the drives in your Umbrel: free space, how busy and how fast each drive is, which apps are using it, how much space each app takes, and warnings about common causes of slow or failing drives. An early version, not yet tested on every umbrelOS version. The part that reads your files has no network access and cannot write files. Its code is in this repository, in `dwarner-drives/app`, and runs on the stock `python` image.
- **Local AI Cloud Compute Gateway** (`dwarner-ai-cloud-gateway`) – sits between your AI programs and your local AI, such as Ollama, and lets a paid cloud model step in when a request is too long for it or it can't be reached. It compares token prices at Pearl Research, Runpod, OpenRouter, DeepInfra, Novita and Chutes, has spending limits, and one switch that turns the cloud off. It needs an AI server your Umbrel can reach and an account at the service you choose. The image is built from [dwarner5522/umbrel-ai-cloud-gateway](https://github.com/dwarner5522/umbrel-ai-cloud-gateway).

The apps are written to work on current umbrelOS and on Umbrel 0.5.4. On 0.5.4 the home screen widgets are not shown and the Electrum server's memory ceiling is not applied.

## Add it to your Umbrel

1. Open the App Store on your Umbrel.
2. Click the `…` menu in the top right and choose **Community App Stores**.
3. Paste `https://github.com/dwarner5522/umbrel-app-store` and click **Add**.
4. Open the **dwarner5522 app store** and install **Verus Node**, listed under **Verus Coin**.

## Ports

| Port | Use |
| --- | --- |
| 27485 | Verus P2P. Forward it on your router to accept incoming peers. |
| 27486 | `verusd` RPC, for miners and other software on your network. |
| 17485 | Electrum server (plain TCP), for lite wallets on your network. Do not forward it. |
| 9999 | Verus Datum stratum server (plain TCP), for miners on your network. Do not forward it. |
| 8733 | Zecnero P2P. Forward it on your router to accept incoming peers. |
| 8732 | Zecnero Node RPC (plain HTTP, needs the user name and password), for wallets, miners and other software on your network. Do not forward it. |
| 3339 | Zecnero Datum stratum server (plain TCP), for miners on your network. Do not forward it. |
| 3361 | Monero Datum stratum server (plain TCP), for miners on your network. Do not forward it. |
| 2119 | Umbrel MCP Server's MCP endpoint (plain HTTP, needs the access token), for AI agents on your network. Do not forward it. |
| 2137 | Local AI Cloud Compute Gateway (plain HTTP, needs an access key), for AI programs on your network. Do not forward it. |
| 1090 (UDP) | LLARP router node. Forward it on your router so other relays can reach your Umbrel. Not needed in client mode. |
| 1091 (UDP) | XMR LLARP Snode relay. Forward it on your router. |
| 26666 | XMR LLARP Snode ledger P2P. Forward it on your router. |
| 26667 | XMR LLARP Snode ledger RPC, for XMR LLARP Wallets and Clients on your network. Do not forward it. |
| 37894 | XMR LLARP Snode mining gateway: P2Pool's sidechain P2P. Forwarding it is optional (more P2Pool peers). |
| 3346 | XMR LLARP Snode mining gateway: lease gossip with other snodes. Forwarding it is optional while it's the only gateway. |

## Connect Verus Desktop

Open Verus Node on your Umbrel and copy the **Server address** from the Electrum server card, e.g. `umbrel.local:17485:tcp`. In Verus Desktop, enable custom Electrum servers and plain TCP in the settings, set that address as the Electrum server for VRSC, and add VRSC in lite mode.

## Solo mining with Verus Datum

Install **Verus Datum** once Verus Node has synced. Open it, enter the Verus R-address that should receive block rewards, and point your miners at the stratum address it shows, e.g.:

```sh
ccminer -a verus -o stratum+tcp://umbrel.local:9999 -u solo.miner1 -p x
```

The user name is free text and only tells your miners apart. Rewards always go to the address entered in the app: it asks Verus Node to pay that address and never hands out work that pays anywhere else. Use this node for one payout address only; other mining software asking the same node for work with a different address can get in its way.

## Connect the Zecnero desktop wallet

The Zecnero wallet only accepts a node on the same computer, or an `https://` address with a publicly trusted certificate, so it can't use `umbrel.local` directly. An SSH tunnel solves that and encrypts the connection. Open Zecnero Node on your Umbrel and run the two commands it shows on your computer: one saves the node's login as a cookie file, the other opens the tunnel. The tunnel needs your SSH login: `umbrel` on umbrelOS, or your own account if you installed Umbrel on another Linux system, for example `orangepi`. Then choose **My own node** in the wallet's node settings, with port 8732 and that cookie file. The tunnel has to stay open while you use the wallet. If a Zecnero node already runs on your computer, port 8732 is taken: use `-L 18732:127.0.0.1:8732` and port 18732 in the wallet instead.

## Solo mining with Zecnero Datum

Install **Zecnero Datum** once Zecnero Node has synced, which takes minutes while the chain is young. Open it, enter the address that should receive block rewards (`N1…` or `nu1…`), and point your miners at the stratum address it shows, e.g.:

```sh
./xmrig -a rx/zecnero2 -o umbrel.local:3339 -u rig1 -p x
```

The miner needs Zecnero's RandomX, such as [xmrig-zecnero](https://gitlab.com/zecnero/xmrig-zecnero). The user name only tells your miners apart. Rewards always go to the address entered in the app. Saving a new address restarts zecnerod, which takes a few seconds. Use a Zecnero Node for one payout address only.

Each zecnerod release stops working by itself at a set block, about 105 days after it came out. Zecnero Node warns you 45 days ahead; install its updates before then.

## Controlling your Orange Pi miners with Dualminer Control

1. On each Orange Pi, add a `remote` block to dualminer's `config.json`, with the same token on every board, and restart dualminer:

   ```json
   "remote": { "port": 8377, "token": "a-long-random-secret" },
   ```

2. Install **Dualminer Control**, open it and save that token under **Shared token**.
3. Add each board by IP address, or enter your network range (e.g. `192.168.1.0/24`) under **Find miners on the network**.

Use the buttons on a board's card to switch that board, or the **All miners** row to switch every board at once. The Zecnero modes need the Zecnero version of dualminer with a Zecnero pool and wallet set in its `config.json`; boards without that keep the other modes, and **All miners** skips them for the Zecnero modes. Use IP addresses rather than `.local` names, and give the boards fixed addresses in your router so they stay in the list. The panel reaches the boards over plain HTTP on port 8377; do not forward that port.

## Merge mining PBaaS chains

Verus Node can run the vARRR, vDEX and CHIPS chains next to VRSC. Both apps show the same list with
two switches per chain:

- **Run chain** starts that chain's own node inside the Verus Node app. The first time, it downloads
  a bootstrap (a recent copy of the chain) and then catches up from the network; the status column
  shows the progress.
- **Merge mine** has the chain mined together with VRSC. It switches the chain on if needed and
  takes effect once the chain and VRSC are both synced.

Miners need no change: they keep mining at `stratum+tcp://umbrel.local:9999`. Rewards of a
merge-mined chain are paid in that chain's coin to the payout address shown next to the switches.
Saving a payout address in Verus Datum sets it; it can also be changed in Verus Node. To see the
rewards, add the chain in a wallet that holds that address.

### Keeping the Umbrel responsive

- **Bootstraps.** Bootstraps come from [bootstrap.verus.expert](https://bootstrap.verus.expert/)
  (downloads of about 7 GB for vARRR, 6 GB for vDEX and 18.5 GB for CHIPS, which unpack to roughly
  twice that: vDEX takes 13 GB, so expect around 40 GB for CHIPS). Each one is checked against the
  signature of its publisher's VerusID before it is installed. The **Bootstrap** button in Verus Node
  loads a fresh one at any time; it replaces that chain's blockchain.
- **One at a time.** Chains download and sync one at a time; the others wait their turn.
- **Lower priority.** Chain daemons run at a lower CPU and disk priority than the rest of the
  Umbrel, with few peers and a small cache.
- **No CPU mining.** If a chain starts mining on the Umbrel's own CPU (which happens when it loses
  its connection to VRSC), merge mining for that chain is paused for 15 minutes.

Memory still grows with the length of a chain, and no setting changes that. **CHIPS needs about 12
GB of memory**: with a block every 10 seconds it has more than 4.6 million blocks, and loading their
index took `verusd` 11.9 GB in a test (and about 20 minutes on a fast PC). Verus Node only starts
CHIPS on an Umbrel with at least 13 GB of memory. vARRR and vDEX are much shorter chains.

A chain daemon that keeps stopping is restarted after 15 seconds, then 1, 5 and 15 minutes, and left
stopped after 5 failed starts; the status shows why it stopped. **Remove data** next to a chain that
is switched off deletes its blockchain to free the disk space. Switch
on only what your Umbrel has room for. Switching a chain off keeps its downloaded blockchain.

## Memory use

`dwarner-verus/docker-compose.yml` sets three values that trade speed for memory. Edit them there if your Umbrel has room to spare:

- `VERUSD_EXTRA_ARGS: "-maxconnections=48,-dbcache=300"` – `verusd` defaults to 384 peers and a 450 MB cache.
- `CACHE_MB: "400"` – ElectrumX's indexing cache. Higher makes the first index faster.
- `memory: 2g` under `deploy.resources.limits` on the Electrum server – a ceiling, not a reservation.
- `PBAAS_EXTRA_ARGS` – the same kind of flags for each PBaaS chain daemon.

## Connecting AI agents with Umbrel MCP Server

Install **Umbrel MCP Server**, open it and turn on the switches for what the AI may use:

| Area | Read | Changes |
| --- | --- | --- |
| Umbrel system | Version, update, storage, memory, temperature, installed apps | Start, stop, restart, install and update apps |
| Verus Node | Blocks, transactions, identities, currencies, wallet balances | Send funds, register and update identities, offers, signing |
| App logs & containers | Container state, logs, CPU and memory | Start, stop or restart one container |
| Bitcoin / Lightning | Bitcoin Node, and Core Lightning or LND | Broadcast transactions, create and pay invoices |

- **Umbrel system** needs your Umbrel password, entered in the app, because Umbrel 0.5.4 has no other way for an app to read the app list. With two-factor authentication on, log in there again after each restart of the Umbrel.
- **Lightning** needs a Core Lightning rune (for `dwarner-core-lightning`, which serves CLNRest) or an LND macaroon in hex. Give it a read-only one unless the AI should create or pay invoices. The app shows the commands.
- RPC methods that export private keys, import keys or stop a node are never offered, whatever the switches say.
- Logs and containers are read through a filter on the Docker socket that refuses everything else, such as creating containers or running commands in them.

The app shows the access token and the command to add the server to your AI agent. For Claude Code:

```sh
claude mcp add --transport http umbrel http://umbrel.local:2119/mcp --header "Authorization: Bearer <token>"
```

Claude Desktop connects through [mcp-remote](https://www.npmjs.com/package/mcp-remote); the app shows the configuration to paste. Agents read the list of tools when they connect, so reconnect them after changing a switch. The app lists the last 200 tool calls.

Starting and stopping apps uses Umbrel 0.5.4's own event mechanism and does not work on newer versions of umbrelOS.

## Running LLARP

Install **LLARP** and open it. It starts as a **router node** with a `.snode` address:

1. The app detects your public IP. Forward **UDP port 1090** on your home router to your Umbrel's LAN address, which the app shows. Without that, other relays can't reach your node.
2. To use another port, change it in the app and forward that one instead.

Flip the **Node type** switch to make it a **client node**. Your Umbrel then gets a permanent `.loki` address, and anyone on the LLARP network can open `http://<address>.loki` to reach your Umbrel's login page. The app shows a warning with the address while client mode is on. Only port 80 (the login page) is reachable over LLARP: the app sets up a firewall table (`llarp_umbrel`) that drops everything else arriving on its `llarp-umbrel` interface. Client mode needs no port forwarding.

Each mode keeps its own identity, so switching back and forth keeps both the `.snode` and the `.loki` address. The control page itself is only reachable through the Umbrel login.

## Moving from the separate Verus Electrum Server app

Earlier versions of this store had a separate **Verus Electrum Server** app (`dwarner-verus-electrum`). Uninstall it before updating Verus Node, because both use port 17485. Wallets keep using the same address.

The index is rebuilt after the update. To keep the existing one instead, stop both apps and, before uninstalling the old app, move it over SSH:

```sh
sudo mv ~/umbrel/app-data/dwarner-verus-electrum/data/electrumx ~/umbrel/app-data/dwarner-verus/data/electrumx
```

This is a community package and is not maintained by the Verus Coin Foundation, the Zecnero project or Umbrel.
