# LANShare | LAN-Based File Transfer Software

**LANShare** is a lightweight Python desktop application for fast, direct peer-to-peer transfer of **files, folders, and text/data** over **both a direct LAN (Ethernet) cable and local Wi-Fi** (including Windows Mobile Hotspot) without requiring USB drives, manual IP configuration, or internet access.

Built with **Python + PyQt6 + Socket Programming + OS/Shutil**, packageable as a standalone `.exe` via **PyInstaller**.

---

## Key Features

- **Direct Ethernet Cable & Local Wi-Fi Transfer:** Works over a direct Ethernet cable between two PCs (including zero-config APIPA `169.254.x.x/16` links) **or** over the same local Wi-Fi / Mobile Hotspot without internet access.
- **Auto-Discover Connected PCs (Zero IP Config):** Automatically detects receivers across all active network adapters (`Ethernet`, `Local Area Connection`, `Wi-Fi`) via multi-interface UDP broadcast discovery (`50000`) and displays peer hostnames, IPs, and link type (`[Ethernet]` / `[Wi-Fi]`). Also supports optional Direct IP connect (`IP:Port`).
- **Fast File & Folder Send:** Uses 128 KB TCP chunks, 1 MB socket buffers, `TCP_NODELAY`, and per-chunk CRC32 + per-file MD5 integrity verification (powered by `crc32.dll` / `libmd5.dll` with automatic `zlib`/`hashlib` fallbacks).
- **Exact Folder Structure & Path Preservation:** Transfers entire folders preserving subdirectories, relative paths, and exact file sizes—or use **Bulk Folder Compress & Send** (`zip` on sender + safe auto-extract on receiver).
- **Text & Data Transfer:** Send text/data snippets directly over the active LAN connection with one-click copy or save as `.txt`.
- **Real-Time Progress & Speed:** Live throughput (`MB/s` and `Mbps`), ETA, transferred MB, and completion summary (average speed, elapsed time, file count).
- **Plug-and-Play Receiver Mode:** Receiver listener starts automatically on launch and supports **Auto-accept & Save automatically** into your configured folder.
- **Transfer History Log:** Tracks sent/received files, folders, peer, speed, and status, with **Export CSV** for experiment reports.
- **Pause / Resume / Cancel & Drag-and-Drop:** Full transfer control plus partial-file resume verified by MD5.
- **Mobile Web Share (Optional):** Built-in HTTP server (`port 8000`) with 6-digit connection code for phones on the same LAN.
- **Trilingual & Themed UI:** English / Русский / Қазақша, Dark / Light theme, and system tray support.

---

## Screenshots

### Send Tab (Files, Folders, Data & Auto-Discovery)
![LANShare Send Tab](docs/screenshots/send_tab.png)

### Receive Tab (Auto-Accept & Save Automatically)
![LANShare Receive Tab](docs/screenshots/receive_tab.png)

### Transfer History Log (with CSV Export)
![LANShare History Tab](docs/screenshots/history_tab.png)

### Mobile Web Share Tab
![LANShare Mobile Tab](docs/screenshots/mobile_tab.png)

---

## Step-by-Step Workflow (Two PCs via Ethernet Cable)

1. **Connect LAN cable** between the two PCs (no router, USB drive, or internet required).
2. **Open LANShare** on both PCs. Receiver mode starts listening automatically.
3. **Browse File, Folder or Data** on the Sender PC (or drag & drop files/folders into the window).
4. **Select the discovered PC** under *Connected LAN PCs* and click **Start Direct Transfer**.
5. **Receive & Save automatically** on the Receiver PC (files and folder trees appear in the configured save folder).

## Step-by-Step Workflow (Two PCs via Wi-Fi)

1. **Connect both PCs to the same Wi-Fi network.** A home/office Wi-Fi network or a Windows Mobile Hotspot works; internet access is not required. Avoid guest networks that isolate connected devices.
2. **Open LANShare on both PCs.** The receiver starts listening automatically. On the receiving PC, open the *Receive* tab to check the save folder, or click **Set Save Folder** to choose another location. **Auto-accept & Save automatically** is enabled by default; turn it off if you want to approve incoming connections.
3. **Choose what to send** on the sending PC: click **Select Files** or **Select Folder**, or drag files/folders into the window.
4. **Find the receiving PC.** In the *Send* tab, click **Scan LAN** (or wait for auto-discovery) and select the receiving PC marked **[Wi-Fi]**.
5. **Start the transfer.** Click **Start Direct Transfer**. If auto-accept is disabled on the receiver, approve the incoming connection there.
6. **Check the result.** Follow progress in LANShare; completed files and folders are saved in the receiving PC's configured save folder.

If the receiving PC does not appear, confirm both PCs are on the same Wi-Fi network, that the network allows devices to communicate with each other, and that LANShare is allowed through Windows Firewall. See [Firewall Setup](#firewall-setup-if-auto-discovery-is-blocked).

---

## Running from Source

### Requirements
- Windows 10 or 11 (Python 3.10+)
- No internet needed once dependencies are installed

```powershell
pip install -r requirements.txt
python main.py
```

### Building Standalone Executable (PyInstaller)

```powershell
.\build_exe.bat
# Output: dist\LANShare.exe
```

### Firewall Setup (If Auto-Discovery Is Blocked)

Windows Firewall may block inbound UDP broadcast or TCP transfer ports on Public networks. Run PowerShell as Administrator:

```powershell
.\fix_firewall.ps1
```

This opens UDP `50000` (discovery), TCP `5000` (direct transfer), and TCP `8000` (mobile web share).

---

## Architecture & Technical Details

See [TECHNICAL_DOCUMENTATION.md](TECHNICAL_DOCUMENTATION.md) for wire protocol, multi-interface discovery, chunking strategy, folder path sanitization, and checksum verification.

## License

[MIT](LICENSE)
