# Simple YouTube for Enigma2 (OpenPLi 5 SH4)

A lightweight YouTube client for **SH4-based** satellite receivers running **OpenPLi 5 (Python 2.7)**.

## How It Works

Older SH4 receivers run Python 2.7 with outdated OpenSSL libraries and limited CPU/RAM, making it impossible to run modern `yt-dlp` or talk directly to YouTube. To solve this, the project is split into two components:

1. **Bridge Server (`bridge/`)** — a lightweight Python 3.12 + FastAPI + `yt-dlp` service. You run it in Docker on a home PC, Raspberry Pi, NAS, or VPS. It handles YouTube search and resolves direct playable stream URLs.
2. **Enigma2 Plugin (`plugin/`)** — installed on the receiver. It queries the Bridge Server, displays paginated search results, and plays videos using the receiver's player (`GStreamer` or `ExtePlayer3`).

```
[SH4 Receiver (Enigma2)]  ──HTTP (port 8088)──▶  [Bridge Server (Docker + yt-dlp)]  ──▶  [YouTube]
```

---

## Step 1. Run the Bridge Server

You can run the server on any machine with Docker on your local network (PC, laptop, NAS, Raspberry Pi) or on a remote VPS.

### Option A: Quick Start with Prebuilt Docker Image (Recommended)

Start a container from the latest image with port `8088` exposed:

```bash
docker run -d \
  --name e2-yt-bridge \
  --restart unless-stopped \
  -p 8088:8088 \
  ghcr.io/igor20192/enigma2-simple-youtube-bridge:main
```

### Option B: Run with Docker Compose (Build from Source)

```bash
git clone https://github.com/igor20192/enigma2-simple-youtube-sh4.git
cd enigma2-simple-youtube-sh4/bridge
docker compose up -d --build
```

### Option C: Run Without Docker (Python 3.10+)

```bash
git clone https://github.com/igor20192/enigma2-simple-youtube-sh4.git
cd enigma2-simple-youtube-sh4/bridge
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8088
```

### Verify the Server (`/health`)

Check that the server is up and responding on the host:

```bash
curl http://localhost:8088/health
```

Expected response:

```json
{"status":"ok"}
```

> **Note:** Take note of the IP address of your host or VPS (e.g., `192.168.1.100` on your LAN, or your VPS public IP) and make sure port `8088` is allowed through the firewall. You can verify connectivity from another device on the network with:
> ```bash
> curl http://<YOUR_SERVER_IP>:8088/health
> ```

### Updating the Server

YouTube frequently changes its stream extraction logic. If search or playback stops working, pull the fresh image (which includes an updated `yt-dlp`) and recreate the container:

```bash
docker pull ghcr.io/igor20192/enigma2-simple-youtube-bridge:main
docker rm -f e2-yt-bridge
docker run -d \
  --name e2-yt-bridge \
  --restart unless-stopped \
  -p 8088:8088 \
  ghcr.io/igor20192/enigma2-simple-youtube-bridge:main
```

---

## Step 2. Install the Plugin on Your Receiver

### Method 1: Install via `.ipk` Package (Recommended)

1. Copy `dist/enigma2-plugin-extensions-simpleyoutube_1.0.0_all.ipk` to `/tmp` on your receiver (via FTP or SCP).
2. Connect to the receiver over SSH or Telnet and run:
   ```sh
   opkg install /tmp/enigma2-plugin-extensions-simpleyoutube_1.0.0_all.ipk
   ```
3. Restart Enigma2 GUI.

### Method 2: Manual Installation

1. Copy the `plugin/Extensions/SimpleYouTube` directory to your receiver at:
   ```
   /usr/lib/enigma2/python/Plugins/Extensions/SimpleYouTube
   ```
2. Restart Enigma2 GUI.

### Building the `.ipk` Package Yourself

If you modify the plugin code, you can rebuild the `.ipk` package from the repository root:

```bash
./build_ipk.sh
```

The generated package will be placed in `dist/`.

### Uninstalling the Plugin

```sh
opkg remove enigma2-plugin-extensions-simpleyoutube
```

---

## Step 3. Configure the Plugin on Your Receiver

1. Open **Menu → Plugins → Simple YouTube**.
2. Press **MENU** (or **INFO / EPG**) on your remote to open **Simple YouTube - Settings**.
3. Highlight **Bridge Server URL** and press **OK** to open the virtual keyboard.
4. Enter your Bridge Server address with port `8088`, for example:
   ```
   http://192.168.1.100:8088
   ```
   (or `http://<YOUR_VPS_IP>:8088`).
5. Press the **YELLOW** button (**Test Server**) to verify `/health`. On success, you will see:
   `OK! Server ... is reachable.`
6. Optionally adjust:
   - **Default Player** — `GStreamer (4097)` (default) or `ExtePlayer3 (5002)` (requires ServiceApp / ExtePlayer3).
   - **Videos per page** — number of search results per page (`10`, `15`, `20`, or `25`).
7. Press the **GREEN** button (**Save**) to save your settings.

---

## Remote Control Bindings

| Button | Action |
|---|---|
| **RED** | Open YouTube search |
| **OK** | Play selected video (or load more when `>>> Load more...` is selected) |
| **GREEN** | Stop playback |
| **YELLOW** | Hide / show the plugin overlay while watching |
| **BLUE** | Toggle player (`GStreamer 4097` ↔ `ExtePlayer3 5002`) |
| **CH+** | Load the next page of search results |
| **MENU / INFO** | Open plugin settings |
| **EXIT** | Restore hidden plugin window / close plugin |

---

## Bridge Server API Reference

- `GET /health` — health check (`{"status": "ok"}`).
- `GET /search?q=<query>&offset=0&limit=15` — search YouTube videos (results are cached for 10 minutes, up to 75 items per query).
- `GET /stream?id=<video_id>` — resolve a YouTube video ID to a direct playable stream URL.

---

## Troubleshooting

- **`Connection failed` when testing the server in plugin settings:**
  - Verify the container is running (`docker ps`) and `curl http://localhost:8088/health` returns `{"status":"ok"}`.
  - Ensure port `8088` is open in your host/VPS firewall.
  - Double-check the IP address and port in **Bridge Server URL**.
- **Video fails to play or has no audio/video:**
  - Try switching the player using the **BLUE** button (`GStreamer 4097` ↔ `ExtePlayer3 5002`).
- **Search or playback stops working over time:**
  - Pull the latest Docker image (see [Updating the Server](#updating-the-server)) to get the newest `yt-dlp`.
