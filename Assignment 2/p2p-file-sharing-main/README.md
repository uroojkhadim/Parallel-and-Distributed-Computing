# LANShare — Wi-Fi & Direct LAN File Sharing Application

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![PyQt6](https://img.shields.io/badge/GUI-PyQt6-41CD52?logo=qt&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**LANShare** is a Python desktop application for peer-to-peer file, folder, and message transfer between computers over **local Wi-Fi** (router or Windows Mobile Hotspot) and **direct Ethernet (LAN) cable**—without requiring USB drives, cloud uploads, or internet access.

---

## Table of Contents

1. [Project Introduction](#1-project-introduction)
2. [Features](#2-features)
3. [System Requirements](#3-system-requirements)
4. [Wi-Fi File Transfer Speed](#4-wi-fi-file-transfer-speed)
5. [Wi-Fi Transfer Range](#5-wi-fi-transfer-range)
6. [Network Architecture](#6-network-architecture)
7. [Security](#7-security)
8. [Installation and Setup](#8-installation-and-setup)
9. [How to Use](#9-how-to-use)
10. [Performance Testing](#10-performance-testing)
11. [Limitations](#11-limitations)
12. [Future Improvements](#12-future-improvements)
13. [Troubleshooting](#13-troubleshooting)
14. [License and Credits](#14-license-and-credits)

---

## 1. Project Introduction

- **Project Name:** LANShare
- **Purpose:** Provide a lightweight, offline-capable desktop tool to transfer files, folders, and text messages directly between PCs on the same local network.
- **Overview:** LANShare uses UDP broadcast discovery to locate nearby devices on the same Wi-Fi or Ethernet subnet and establishes direct TCP socket connections for data transfer.
- **Main Problem It Solves:** Eliminates the need for physical USB flash drives, third-party cloud storage, or internet connectivity when moving files between computers in a lab, home, or office.

### Screenshots

| Dashboard | Sender |
| :---: | :---: |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Sender](docs/screenshots/send_tab.png) |

| Receiver | Chat |
| :---: | :---: |
| ![Receiver](docs/screenshots/receive_tab.png) | ![Chat](docs/screenshots/chat_tab.png) |

---

## 2. Features

- **Dashboard:** Displays Wi-Fi/LAN connection status, active local IP addresses, nearby device count, receiver status, quick actions, and recent transfers.
- **Sender:**
  - Select multiple files or entire folders, or drag and drop them directly into the window.
  - Auto-discovers nearby receivers and displays device hostname, IP, port, and link type (`[Wi-Fi]` / `[Ethernet]`).
  - Optional manual **Direct IP** connection (`IP:Port`) and target confirmation prompt before sending.
  - Real-time progress bar, transfer speed (`MB/s` and `Mbps`), ETA, Pause/Resume, Cancel, and completion notifications.
- **Receiver:**
  - Starts listening automatically on launch (default TCP port `5000`) with an Enable/Disable toggle.
  - Displays device name, local IP, save folder selector, and **Auto-accept** toggle (or manual Accept/Reject prompts).
  - Preserves folder directory structures and verifies per-file MD5 checksums.
- **Device Discovery:** Multi-interface UDP broadcast discovery (`port 50000`) across active Wi-Fi, Ethernet, and Mobile Hotspot adapters.
- **File & Folder Transfer:** Transfers individual files, nested folder trees (preserving relative paths), or optional ZIP-compressed bundles that auto-extract on the receiver.
- **Multiple-File Transfer:** Supports batches up to `10,000` items (`MAX_FILES_PER_TRANSFER`).
- **Chat Functionality:** Real-time messaging over the active TCP connection with a searchable device sidebar, online/offline indicators, message bubbles, timestamps, Enter-to-send, auto-scroll, and file attachments.
- **Transfer History:** Persistent JSON log (`transfer_history.json`) with **Export CSV** for lab reports.
- **Mobile Share (Optional):** Built-in HTTP server (`port 8000`) with a 6-digit connection code for browser-based phone uploads/downloads on the same Wi-Fi.

---

## 3. System Requirements

- **Supported Operating Systems:** Windows 10 / Windows 11 (uses Windows-specific `crc32.dll`, `libmd5.dll`, `SIO_KEEPALIVE_VALS`, and `dwmapi` title-bar styling; `zlib`/`hashlib` fallbacks exist for hashing).
- **Hardware Requirements:** Standard x86-64 PC with a Wi-Fi adapter or Ethernet NIC.
- **Wi-Fi / Network Requirements:** Both PCs must be connected to the same local Wi-Fi network, Mobile Hotspot, or direct Ethernet link.
- **Software Dependencies** (`requirements.txt`):
  - Python 3.10+
  - `PyQt6>=6.5`
  - `psutil>=5.9`
  - `pyinstaller>=6.0` (only needed to build standalone `.exe`)
- **Required Network Permissions:** Windows Firewall must allow inbound UDP `50000` (discovery), TCP `5000` (file transfer & chat), and optionally TCP `8000` (Mobile Share). Private network profile is recommended.

---

## 4. Wi-Fi File Transfer Speed

### Protocol Used by LANShare
Based on `core.py`, LANShare transfers files over **TCP** (with `TCP_NODELAY` enabled and `1 MB` send/receive socket buffers) using **128 KB (`131,072` bytes)** chunks. Each chunk includes a 4-byte **CRC32** checksum and waits for a receiver `"OK"` acknowledgment before sending the next chunk, followed by a full-file **MD5** check.

### Theoretical Link Rate vs. Real-World Throughput
The **link rate** advertised by Wi-Fi standards is the raw physical-layer signaling rate, **not** actual file-transfer throughput. Real-world throughput is always lower due to:
- **Protocol overhead:** Wi-Fi MAC framing, TCP/IP headers, and per-chunk CRC32 + ACK round-trips.
- **Signal strength & interference:** Distance, walls, and neighboring 2.4 GHz / 5 GHz networks force lower modulation rates.
- **Hardware & storage:** Adapter capabilities (1x1 vs. 2x2 MIMO), router CPU/switching speed, and SSD/HDD write speeds.

| Wi-Fi Standard | Theoretical Maximum Link Rate | Typical Real-World Throughput |
| :--- | :--- | :--- |
| **Wi-Fi 4 (802.11n)** | Up to 600 Mbps | ~50 – 150 Mbps (~6 – 19 MB/s) |
| **Wi-Fi 5 (802.11ac)** | Up to 3.5 Gbps (typical clients: 867 Mbps – 1.73 Gbps) | ~200 – 600 Mbps (~25 – 75 MB/s) |
| **Wi-Fi 6 (802.11ax)** | Up to 9.6 Gbps (typical clients: 1.2 – 2.4 Gbps) | ~400 – 1,200+ Mbps (~50 – 150+ MB/s) |
| **Wi-Fi 6E (802.11ax, 6 GHz)** | Up to 9.6 Gbps (with wider 160 MHz channels) | ~600 – 1,600+ Mbps (~75 – 200+ MB/s) |

> **Note:** The values above are general networking estimates from IEEE 802.11 / Wi-Fi Alliance specifications, **not** guaranteed LANShare application speeds. Actual LANShare throughput on your hardware requires benchmarking (see [Performance Testing](#10-performance-testing)).

**Sources:**
- IEEE 802.11n / 802.11ac / 802.11ax standard specifications
- Wi-Fi Alliance — *Wi-Fi 6 and Wi-Fi 6E Technical Overview* (wi-fi.org)

---

## 5. Wi-Fi Transfer Range

Transfer range depends on **router/access-point coverage** (or **Windows Mobile Hotspot** range when no router is used). Both computers must remain within usable wireless range of the network. Fixed distances cannot be guaranteed because signal attenuation varies with building materials, antenna design, frequency band (2.4 GHz travels farther than 5 GHz/6 GHz), and neighboring interference.

| Environment | Expected Behavior (Illustrative) |
| :--- | :--- |
| **Same room** | Strongest signal, minimal attenuation, highest link rate |
| **Nearby rooms** | Moderate attenuation through drywall/wood; generally stable |
| **Different floors** | Higher attenuation through concrete/metal; lower speeds or drops |
| **Outdoor open area** | Fewer physical obstructions, but limited by router/hotspot transmit power and interference |

*(Exact supported distances in your environment require on-site testing.)*

---

## 6. Network Architecture

- **Discovery (`PeerDiscovery` in `core.py`):**
  - Receiver listens on UDP port `50000` (`0.0.0.0:50000`).
  - Sender binds a UDP socket to each active IPv4 interface (`psutil` / `netifaces` / `socket` fallback) and broadcasts `"DISCOVER_P2P"` to each subnet broadcast (e.g., `192.168.x.255`, `169.254.255.255`) and `255.255.255.255`.
  - Receiver responds with `"P2P_RESPONSE:<local_ip>:<transfer_port>:<hostname>"`.
- **Connection Topology:** Works through a **Wi-Fi router**, **Windows Mobile Hotspot**, or **direct Ethernet cable** (including APIPA `169.254.x.x/16` without DHCP).
- **Communication Protocol & Ports:**
  - `UDP 50000` — Peer discovery
  - `TCP 5000` — Handshake (`P2P_CONNECT_REQUEST`), file/folder transfer (`CMD_DATA`), and chat (`CHAT:`)
  - `TCP 8000` — Optional Mobile Web Share (`web_server.py`)
- **Internet Access:** **Not required.** All discovery and transfers stay on the local network.

---

## 7. Security

- **Local Network Only:** Traffic stays within your local Wi-Fi or Ethernet subnet.
- **Connection & File Approval:** Receiver supports manual **Accept / Reject** prompts or **Auto-accept** mode.
- **Path Traversal Protection:** `sanitize_relative_path()` strips `..` and drive letters so received files cannot write outside the configured save directory.
- **Integrity Verification:** Per-chunk CRC32 and per-file MD5 checksums detect transmission corruption.
- **Mobile Web Share:** Protected by a 6-digit one-time connection code (OTP).
- **Security Limitations (Important):**
  - **No Encryption:** Desktop-to-desktop TCP transfers (`core.py`) and Mobile Share HTTP (`web_server.py`) are **unencrypted** (plain TCP/HTTP). Do not use on untrusted public Wi-Fi networks.
  - **No User Accounts / Certificates:** Peers are identified by hostname and IP address only.

---

## 8. Installation and Setup

1. **Clone or open the project folder:**
   ```powershell
   cd "d:\GitHub\Parallel-and-Distributed-Computing\Assignment 2\p2p-file-sharing-main"
   ```
2. **Install Python dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
3. **Configure Windows Firewall (recommended, run PowerShell as Administrator):**
   ```powershell
   .\fix_firewall.ps1
   ```
4. **Run the application (on both PCs):**
   ```powershell
   python main.py
   ```
5. *(Optional)* **Build standalone `.exe` with PyInstaller:**
   ```powershell
   .\build_exe.bat
   # Output: dist\LANShare.exe
   ```

---

## 9. How to Use

1. **Start LANShare** on both computers connected to the same Wi-Fi network (or Ethernet cable).
2. **Receiver:** Receiver mode starts automatically on port `5000`. Open the **Receiver** tab to verify your Local IP, change the **Save Folder**, or toggle **Enable/Disable Receiving** and **Auto-accept**.
3. **Sender:** Open the **Sender** tab:
   - Wait for auto-discovery or click **Scan** to find nearby devices (or enter `IP:5000` in **Direct IP**).
   - Click **Select Files**, **Select Folder**, or drag and drop items into the upload area.
   - Select the target device and click **Send Files** (confirm the target device when prompted).
4. **Chat:** Open the **Chat** tab, select a discovered device, click **Connect to Chat**, type a message, and press **Enter** (or click **Send**). Use **📎** to attach and send a file.
5. **Finding Received Files:** Open the **Receiver** tab and click **Open Folder** (default: `Downloads\LANShare`).

---

## 10. Performance Testing

To benchmark real-world transfer speed in your own environment:

1. Prepare test payloads: **100 MB**, **1 GB**, and **5 GB** files.
2. Record **Wi-Fi signal strength**, **distance between devices**, and **router / hotspot configuration** (e.g., 5 GHz Wi-Fi 5 vs. 2.4 GHz Wi-Fi 4).
3. Measure total transfer duration and calculate average throughput:

$$\text{Transfer Speed (MB/s)} = \frac{\text{File Size (MB)}}{\text{Transfer Time (seconds)}}$$

Note that **1 MB/s ≈ 8 Mbps** (megabits per second).

---

## 11. Limitations

- **Windows-oriented:** Relies on Windows DLLs (`crc32.dll`, `libmd5.dll`), `SIO_KEEPALIVE_VALS`, and `os.startfile`.
- **No encryption:** Data is sent in plaintext over TCP/HTTP.
- **Unidirectional idle chat limitation:** `Sender -> Receiver` chat works over the active TCP connection, but `P2PApp` does not run a background reader on `self.sock` while the Sender is idle, so unsolicited `Receiver -> Sender` chat replies are not received without a separate chat socket.
- **Stop-and-wait chunking:** Sender waits for an `"OK"` ACK after each 128 KB chunk, which limits maximum throughput on high-latency links.
- **Router AP isolation:** Public/campus Wi-Fi with client isolation blocks UDP broadcast discovery (use **Direct IP** if allowed, or a Mobile Hotspot).

---

## 12. Future Improvements

- **Transport encryption:** Wrap TCP sockets with TLS (`ssl`) and add peer verification.
- **Pipelined / async chunking:** Allow multiple in-flight chunks before waiting for ACKs to saturate Wi-Fi 6/6E links.
- **Dedicated bidirectional chat channel:** Separate control/chat socket so both Sender and Receiver can message freely at any time.
- **Cross-platform support:** Replace Windows-only calls (`os.startfile`, `windll.dwmapi`) for Linux and macOS.
- **Multi-device broadcast send:** Send the same file batch to multiple selected receivers simultaneously.

---

## 13. Troubleshooting

- **Devices not appearing:** Ensure both PCs are on the same Wi-Fi/subnet, set Windows network profile to **Private**, run `fix_firewall.ps1` as Administrator, or use **Direct IP** (`IP:5000`).
- **Transfer speed too slow:** Move closer to the router, switch from 2.4 GHz to 5 GHz, or close background bandwidth-heavy apps.
- **Connection refused:** Verify the Receiver PC has LANShare open and **Receiver Status** shows `Active` on port `5000`.
- **Firewall blocking communication:** Run `.\fix_firewall.ps1` in an elevated PowerShell window on both PCs.
- **Wi-Fi disconnection / Transfer interrupted:** Reconnect Wi-Fi and re-send; partial files on disk are automatically resumed from the last verified byte offset.

---

## 14. License and Credits

Licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
