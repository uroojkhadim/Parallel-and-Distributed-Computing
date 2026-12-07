import ctypes
import hashlib
import ipaddress
import logging
import os
import platform
import re
import select
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
import zipfile
import zlib

try:
    from PyQt6.QtCore import QObject, pyqtSignal
except ImportError:  # Allow headless / non-GUI testing of core transfer logic
    class _BoundSignal:
        def __init__(self):
            self._slots = []
            self._lock = threading.Lock()

        def connect(self, slot):
            with self._lock:
                if slot not in self._slots:
                    self._slots.append(slot)

        def disconnect(self, slot=None):
            with self._lock:
                if slot is None:
                    self._slots.clear()
                elif slot in self._slots:
                    self._slots.remove(slot)

        def emit(self, *args):
            with self._lock:
                slots = list(self._slots)
            for slot in slots:
                slot(*args)

    class pyqtSignal:  # noqa: N801
        def __init__(self, *types):
            self._types = types
            self._attr_name = None

        def __set_name__(self, owner, name):
            self._attr_name = f"__sig_{name}"

        def __get__(self, instance, owner=None):
            if instance is None:
                return self
            sig = instance.__dict__.get(self._attr_name)
            if sig is None:
                sig = _BoundSignal()
                instance.__dict__[self._attr_name] = sig
            return sig

    class QObject:
        def __init__(self, parent=None):
            pass


def get_resource_path(relative_path):
    """Get the absolute path to a resource, works for dev and PyInstaller."""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative_path)


CRC32_LIB = None
MD5_LIB = None
CRC32_PATH = get_resource_path("crc32.dll")
MD5_PATH = get_resource_path("libmd5.dll")
CRC32_LOAD_ERROR = None

try:
    if os.path.exists(CRC32_PATH):
        CRC32_LIB = ctypes.CDLL(CRC32_PATH)
        CRC32_LIB.crc32_compute.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
        CRC32_LIB.crc32_compute.restype = ctypes.c_uint32
        logging.info(f"Loaded crc32.dll from {CRC32_PATH}")
    else:
        CRC32_LOAD_ERROR = f"File not found at {CRC32_PATH}"
except Exception as e:
    CRC32_LOAD_ERROR = f"CDLL Load Error: {e}"
    CRC32_LIB = None

try:
    if os.path.exists(MD5_PATH):
        MD5_LIB = ctypes.CDLL(MD5_PATH)
        MD5_LIB.MD5_Compress.argtypes = [ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
        MD5_LIB.MD5_Compress.restype = None
        logging.info(f"Loaded libmd5.dll from {MD5_PATH}")
except Exception as e:
    logging.warning(f"Failed to load libmd5.dll: {e}")
    MD5_LIB = None


# Protocol and transfer constants
CHUNK_SIZE = 131072  # 128 KB chunks for high-throughput LAN/Ethernet transfers
SOCKET_BUF_SIZE = 1048576  # 1 MB TCP send/receive buffers
SEPARATOR = "<SEPARATOR>"
BUFFER_SIZE = CHUNK_SIZE + 16
MAX_FILES_PER_TRANSFER = 10000
BROADCAST_PORT = 50000
DEFAULT_TRANSFER_PORT = 5000
BUNDLE_PREFIX = "__lanshare_bundle__"

DISCOVER_MESSAGE = "DISCOVER_P2P"
RESPONSE_PREFIX = "P2P_RESPONSE"
HANDSHAKE_REQUEST = "P2P_CONNECT_REQUEST"
HANDSHAKE_ACCEPT = "P2P_ACCEPT"
HANDSHAKE_DENY = "P2P_DENY"

CMD_DATA = b"D"
CMD_PAUSE = b"P"
CMD_RESUME = b"R"
CMD_ABORT = b"A"
CMD_KEEPALIVE = b"K"


def compute_md5(file_path):
    """Compute MD5 hex digest using custom assembly DLL if loaded, with hashlib fallback."""
    if MD5_LIB:
        try:
            state = (ctypes.c_uint32 * 4)(0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476)
            state_ptr = ctypes.cast(state, ctypes.POINTER(ctypes.c_uint32))
            total_len = 0
            block_buf = bytearray(64)
            buf_len = 0
            with open(file_path, "rb") as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    chunk_idx = 0
                    chunk_len = len(chunk)
                    while chunk_idx < chunk_len:
                        needed = 64 - buf_len
                        avail = chunk_len - chunk_idx
                        if avail >= needed:
                            block_buf[buf_len:64] = chunk[chunk_idx:chunk_idx + needed]
                            chunk_idx += needed
                            buf_len = 0
                            c_buf = (ctypes.c_ubyte * 64).from_buffer(block_buf)
                            MD5_LIB.MD5_Compress(state_ptr, ctypes.byref(c_buf))
                            total_len += 64
                        else:
                            block_buf[buf_len:buf_len + avail] = chunk[chunk_idx:chunk_idx + avail]
                            buf_len += avail
                            chunk_idx += avail
            total_real_len = total_len + buf_len
            block_buf[buf_len] = 0x80
            buf_len += 1
            if buf_len > 56:
                while buf_len < 64:
                    block_buf[buf_len] = 0
                    buf_len += 1
                c_buf = (ctypes.c_ubyte * 64).from_buffer(block_buf)
                MD5_LIB.MD5_Compress(state_ptr, ctypes.byref(c_buf))
                buf_len = 0
            while buf_len < 56:
                block_buf[buf_len] = 0
                buf_len += 1
            struct.pack_into("<Q", block_buf, 56, total_real_len * 8)
            c_buf = (ctypes.c_ubyte * 64).from_buffer(block_buf)
            MD5_LIB.MD5_Compress(state_ptr, ctypes.byref(c_buf))
            digest = struct.pack("<IIII", state[0], state[1], state[2], state[3])
            return digest.hex()
        except Exception as e:
            logging.warning(f"MD5 DLL fallback to hashlib for {file_path}: {e}")

    hasher = hashlib.md5()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(262144)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_crc32(data):
    """Compute CRC32 using assembly DLL if available, else zlib.crc32."""
    if CRC32_LIB:
        try:
            return CRC32_LIB.crc32_compute(data, len(data), 0xFFFFFFFF)
        except Exception as e:
            logging.warning(f"CRC32 DLL fallback to zlib: {e}")
    return zlib.crc32(data) & 0xFFFFFFFF


def sanitize_filename(filename):
    """Sanitize a single filename component while preserving spaces and common characters."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename).strip()
    if cleaned in ("", ".", ".."):
        return "unnamed_file"
    return cleaned


def sanitize_relative_path(rel_path):
    """Sanitize a relative path (e.g. 'MyFolder/sub/file.txt') and block path traversal."""
    normalized = rel_path.replace("\\", "/")
    parts = []
    for seg in normalized.split("/"):
        seg = seg.strip()
        if not seg or seg in (".", ".."):
            continue
        if len(seg) >= 2 and seg[1] == ":" and seg[0].isalpha():
            continue
        parts.append(sanitize_filename(seg))
    if not parts:
        return "unnamed_file"
    return "/".join(parts)


def is_socket_valid(sock):
    """Check if a socket is valid and connected."""
    if sock is None:
        return False
    try:
        sock.getpeername()
        return True
    except (socket.error, ValueError, OSError):
        return False


def _configure_tcp_socket(sock):
    """Apply TCP optimizations for high-throughput LAN transfers."""
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SOCKET_BUF_SIZE)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, SOCKET_BUF_SIZE)
    except OSError:
        pass
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if platform.system() == "Windows":
            sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 30000, 5000))
        elif platform.system() == "Linux":
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 30)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 10)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
    except OSError:
        pass


def recv_n_bytes(sock, n):
    """Receive exactly n bytes from sock, or return None on EOF/error."""
    if n <= 0:
        return b""
    chunks = []
    received = 0
    while received < n:
        try:
            chunk = sock.recv(n - received)
            if not chunk:
                return None
            chunks.append(chunk)
            received += len(chunk)
        except socket.timeout:
            raise
        except Exception as e:
            logging.error(f"recv_n_bytes error: {e}")
            return None
    return b"".join(chunks)


def recv_line(sock, max_len=65536):
    """Read a newline-terminated UTF-8 control line without over-reading binary payload."""
    buf = bytearray()
    while len(buf) < max_len:
        ch = sock.recv(1)
        if not ch:
            return None if not buf else buf.decode(errors="ignore")
        if ch == b"\n":
            return buf.decode(errors="ignore").rstrip("\r")
        buf.extend(ch)
    return buf.decode(errors="ignore")


def _calc_broadcast(ip, netmask):
    """Compute IPv4 directed broadcast address from IP and netmask."""
    try:
        net = ipaddress.IPv4Network(f"{ip}/{netmask}", strict=False)
        return str(net.broadcast_address)
    except Exception:
        parts = ip.split(".")
        if len(parts) == 4:
            if ip.startswith("169.254."):
                return "169.254.255.255"
            return f"{parts[0]}.{parts[1]}.{parts[2]}.255"
        return "255.255.255.255"


def _default_mask_for_ip(ip):
    """Best-effort netmask when OS mask is unavailable."""
    if ip.startswith("169.254."):
        return "255.255.0.0"
    if ip.startswith("10."):
        return "255.0.0.0"
    return "255.255.255.0"


def get_active_ipv4_interfaces():
    """Enumerate active non-loopback IPv4 interfaces (Ethernet, Wi-Fi, APIPA 169.254.x.x)."""
    interfaces = []
    seen_ips = set()

    # 1. Prefer psutil (cross-platform, works cleanly on Python 3.13 without C compiler)
    try:
        import psutil
        stats = psutil.net_if_stats()
        addrs = psutil.net_if_addrs()
        for iface_name, addr_list in addrs.items():
            iface_stat = stats.get(iface_name)
            if iface_stat is not None and not iface_stat.isup:
                continue
            for addr in addr_list:
                if addr.family == socket.AF_INET:
                    ip = addr.address
                    if not ip or ip.startswith("127.") or ip == "0.0.0.0":
                        continue
                    mask = addr.netmask or _default_mask_for_ip(ip)
                    bcast = addr.broadcast or _calc_broadcast(ip, mask)
                    if ip not in seen_ips:
                        seen_ips.add(ip)
                        interfaces.append({
                            "name": iface_name,
                            "ip": ip,
                            "netmask": mask,
                            "broadcast": bcast,
                        })
        if interfaces:
            return interfaces
    except Exception:
        pass

    # 2. Fallback to netifaces if installed
    try:
        import netifaces
        for iface in netifaces.interfaces():
            for addr in netifaces.ifaddresses(iface).get(netifaces.AF_INET, []):
                ip = addr.get("addr", "")
                if not ip or ip.startswith("127."):
                    continue
                mask = addr.get("netmask") or _default_mask_for_ip(ip)
                bcast = addr.get("broadcast") or _calc_broadcast(ip, mask)
                if ip not in seen_ips:
                    seen_ips.add(ip)
                    interfaces.append({
                        "name": iface,
                        "ip": ip,
                        "netmask": mask,
                        "broadcast": bcast,
                    })
        if interfaces:
            return interfaces
    except Exception:
        pass

    # 3. Standard-library hostname resolution fallback
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip or ip.startswith("127.") or ip in seen_ips:
                continue
            mask = _default_mask_for_ip(ip)
            bcast = _calc_broadcast(ip, mask)
            seen_ips.add(ip)
            interfaces.append({
                "name": "LAN",
                "ip": ip,
                "netmask": mask,
                "broadcast": bcast,
            })
    except Exception:
        pass

    return interfaces


def get_local_ip(target_ip="8.8.8.8"):
    """Determine best local IPv4 address, working both online and completely offline over Ethernet."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect((target_ip, 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass

    # Offline / direct LAN cable fallback: pick an active physical/LAN interface
    ifaces = get_active_ipv4_interfaces()
    if ifaces:
        # Prefer Ethernet / Local Area Connection / non-virtual adapters when offline
        def _score(item):
            name = item["name"].lower()
            ip = item["ip"]
            is_virtual = any(v in name for v in ("vmware", "virtualbox", "vethernet", "wsl", "docker", "loopback"))
            is_eth = any(e in name for e in ("ethernet", "local area"))
            is_apipa = ip.startswith("169.254.")
            return (0 if not is_virtual else 1, 0 if is_eth else 1, 0 if not is_apipa else 1)

        best = sorted(ifaces, key=_score)[0]
        return best["ip"]

    try:
        ip = socket.gethostbyname(socket.gethostname())
        return ip or "127.0.0.1"
    except Exception:
        return "127.0.0.1"


def get_best_local_ip_for_peer(peer_ip):
    """Find the local IPv4 interface on the same subnet as peer_ip (ideal for direct Ethernet)."""
    if peer_ip == "127.0.0.1":
        return "127.0.0.1"
    try:
        peer_addr = ipaddress.IPv4Address(peer_ip)
        for iface in get_active_ipv4_interfaces():
            try:
                net = ipaddress.IPv4Network(f"{iface['ip']}/{iface['netmask']}", strict=False)
                if peer_addr in net:
                    return iface["ip"]
            except Exception:
                continue
    except Exception:
        pass
    return get_local_ip(peer_ip)


def get_all_local_ips():
    """Return every non-loopback IPv4 address bound to this host."""
    ips = {iface["ip"] for iface in get_active_ipv4_interfaces()}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                ips.add(ip)
    except Exception:
        pass
    return ips


def get_broadcast_addresses():
    """Return all active subnet broadcast addresses including APIPA 169.254.255.255 and global broadcast."""
    broadcast_addrs = []
    for iface in get_active_ipv4_interfaces():
        bcast = iface.get("broadcast")
        if bcast and bcast not in broadcast_addrs:
            broadcast_addrs.append(bcast)
    for fallback in ("169.254.255.255", "255.255.255.255"):
        if fallback not in broadcast_addrs:
            broadcast_addrs.append(fallback)
    return broadcast_addrs


def format_speed(bytes_per_sec):
    """Format transfer speed clearly in KB/s or MB/s (with Mbps)."""
    if bytes_per_sec <= 0:
        return "0.0 KB/s"
    mbps_bytes = bytes_per_sec / (1024 * 1024)
    if mbps_bytes < 0.1:
        return f"{bytes_per_sec / 1024:.1f} KB/s"
    mbits_sec = (bytes_per_sec * 8) / 1_000_000
    return f"{mbps_bytes:.2f} MB/s ({mbits_sec:.0f} Mbps)"


def _detect_link_type(peer_ip, interfaces):
    """Classify discovered peer connection as Ethernet, Wi-Fi, or LAN based on matching local subnet."""
    try:
        peer_addr = ipaddress.IPv4Address(peer_ip)
        for iface in interfaces:
            try:
                net = ipaddress.IPv4Network(f"{iface['ip']}/{iface['netmask']}", strict=False)
                if peer_addr in net:
                    name = iface["name"].lower()
                    if "wi-fi" in name or "wifi" in name or "wlan" in name or "wireless" in name:
                        return "Wi-Fi"
                    if "ethernet" in name or "local area" in name or peer_ip.startswith("169.254."):
                        return "Ethernet"
                    return iface["name"]
            except Exception:
                continue
    except Exception:
        pass
    if peer_ip.startswith("169.254."):
        return "Ethernet"
    return "LAN"


class PeerDiscovery:
    """UDP broadcast discovery across all active LAN/Ethernet interfaces (zero IP config)."""

    def __init__(self, broadcast_port=BROADCAST_PORT):
        self.broadcast_port = broadcast_port
        self._running = False
        self._thread = None
        self._sock = None
        self.last_discovered = []

    def start_receiver_announcement(self, transfer_port, allow_self=False):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._announcement_loop,
            args=(transfer_port, allow_self),
            daemon=True,
        )
        self._thread.start()

    def _announcement_loop(self, transfer_port, allow_self=False):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            try:
                s.bind(("0.0.0.0", self.broadcast_port))
            except Exception:
                s.bind(("", self.broadcast_port))
            self._sock = s
            our_ips = get_all_local_ips()
            hostname = (platform.node() or "LANShare-PC").replace(":", "_")
            while self._running:
                try:
                    data, addr = s.recvfrom(1024)
                    msg = data.decode(errors="ignore").strip()
                    if msg == DISCOVER_MESSAGE:
                        if not allow_self and addr[0] in our_ips:
                            continue
                        if not allow_self:
                            refreshed = get_all_local_ips()
                            if refreshed != our_ips:
                                our_ips = refreshed
                                if addr[0] in our_ips:
                                    continue
                        local_ip = get_best_local_ip_for_peer(addr[0])
                        resp = f"{RESPONSE_PREFIX}:{local_ip}:{transfer_port}:{hostname}"
                        s.sendto(resp.encode(), (addr[0], addr[1]))
                except OSError:
                    break
                except Exception as e:
                    logging.error(f"Announcement loop error: {e}")
                    continue
        except Exception as e:
            logging.error(f"Announcement failed: {e}")
        finally:
            try:
                if self._sock:
                    self._sock.close()
            except Exception:
                pass

    def stop(self):
        self._running = False
        try:
            if self._sock:
                self._sock.close()
        except Exception:
            pass
        self._sock = None

    def discover_peers_detailed(self, timeout=2.5, include_self=False):
        """Broadcast discovery on every active interface and return peer metadata dicts."""
        found = []
        sockets_info = []
        interfaces = get_active_ipv4_interfaces()
        our_ips = get_all_local_ips()

        # Bind one UDP socket per active local IP so Windows sends out each NIC (Ethernet, APIPA, WiFi)
        for iface in interfaces:
            ip = iface["ip"]
            bcast = iface["broadcast"]
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((ip, 0))
                sock.setblocking(False)
                targets = [bcast]
                if "255.255.255.255" not in targets:
                    targets.append("255.255.255.255")
                if ip.startswith("169.254.") and "169.254.255.255" not in targets:
                    targets.append("169.254.255.255")
                sockets_info.append((sock, targets))
            except Exception as e:
                logging.debug(f"Could not bind discovery socket to {ip}: {e}")

        # Always add a generic unbound socket as fallback
        try:
            fallback_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            fallback_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            fallback_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            fallback_sock.bind(("", 0))
            fallback_sock.setblocking(False)
            sockets_info.append((fallback_sock, get_broadcast_addresses()))
        except Exception as e:
            logging.debug(f"Could not bind fallback discovery socket: {e}")

        if not sockets_info:
            return []

        def send_all():
            payload = DISCOVER_MESSAGE.encode()
            for sock, targets in sockets_info:
                for bcast_addr in targets:
                    try:
                        sock.sendto(payload, (bcast_addr, self.broadcast_port))
                    except Exception:
                        pass

        try:
            rebroadcast_interval = 0.6
            send_all()
            start = time.time()
            next_rebroadcast = start + rebroadcast_interval
            raw_sockets = [pair[0] for pair in sockets_info]

            while True:
                now = time.time()
                if now - start >= timeout:
                    break
                if now >= next_rebroadcast:
                    send_all()
                    next_rebroadcast = now + rebroadcast_interval

                remaining = max(0.05, min(0.25, timeout - (now - start)))
                readable, _, _ = select.select(raw_sockets, [], [], remaining)
                for sock in readable:
                    try:
                        data, addr = sock.recvfrom(1024)
                        msg = data.decode(errors="ignore").strip()
                        if msg.startswith(RESPONSE_PREFIX):
                            parts = msg.split(":")
                            if len(parts) >= 3:
                                ip = parts[1].strip()
                                port = int(parts[2].strip())
                                hostname = parts[3].strip() if len(parts) >= 4 and parts[3].strip() else ip
                                if not include_self and ip in our_ips:
                                    continue
                                link_type = _detect_link_type(ip, interfaces)
                                found.append({"ip": ip, "port": port, "hostname": hostname, "link": link_type})
                    except Exception:
                        continue
        finally:
            for sock, _ in sockets_info:
                try:
                    sock.close()
                except Exception:
                    pass

        unique = []
        seen = set()
        for peer in found:
            key = (peer["ip"], peer["port"])
            if key not in seen:
                seen.add(key)
                unique.append(peer)
        self.last_discovered = unique
        return unique

    def discover_peers(self, timeout=2.5, include_self=False):
        """Return discovered peers as [(ip, port), ...] for compatibility."""
        detailed = self.discover_peers_detailed(timeout=timeout, include_self=include_self)
        return [(p["ip"], p["port"]) for p in detailed]


class P2PApp(QObject):
    progress_updated = pyqtSignal(int)
    file_progress = pyqtSignal(str, int)
    file_status = pyqtSignal(str, str)
    error_occurred = pyqtSignal(str)
    connection_requested = pyqtSignal(str, object)
    connection_status = pyqtSignal(str)
    incoming_connection = pyqtSignal(str, tuple)
    transfer_ready = pyqtSignal(object)
    transfer_completed = pyqtSignal()
    transfer_summary = pyqtSignal(dict)
    transfer_permission_requested = pyqtSignal(int, object)
    file_metadata = pyqtSignal(str, int)
    chat_received = pyqtSignal(str, str)
    data_received = pyqtSignal(str, str, str)  # sender, title, text
    transfer_stats = pyqtSignal(str, str)  # speed_str, eta_str
    transfer_stats_detail = pyqtSignal(dict)

    def __init__(self, mode, host="0.0.0.0", port=DEFAULT_TRANSFER_PORT, compress=False, save_dir=None):
        super().__init__()
        self.mode = mode
        self.host = host
        self.port = port
        self.sock = None
        self.server_sock = None
        self.compress = compress
        self._stop_event = threading.Event()
        self.save_dir = save_dir
        self.discovery = PeerDiscovery()
        self.connected = False
        self.target_host = None
        self.target_port = None
        self.sender_name = None
        self.peer_name = None
        self._pending_client = None
        self.active_socket = None
        self.paused = False
        self.cancelled = False
        self.pending_transfers = {}
        self._send_lock = threading.Lock()
        self.zips_to_cleanup = []

    def set_save_dir(self, path):
        self.save_dir = path

    def start_announcing(self):
        try:
            self.discovery.start_receiver_announcement(self.port)
            self.connection_status.emit(f"Announcing on LAN (port {self.port})")
        except Exception as e:
            self.error_occurred.emit(f"Failed to start announcing: {e}")

    def stop_announcing(self):
        try:
            self.discovery.stop()
            self.connection_status.emit("Stopped announcing presence.")
        except Exception as e:
            self.error_occurred.emit(f"Failed to stop announcing: {e}")

    def discover_peers(self, timeout=2.5, include_self=False):
        return self.discovery.discover_peers(timeout=timeout, include_self=include_self)

    def discover_peers_detailed(self, timeout=2.5, include_self=False):
        return self.discovery.discover_peers_detailed(timeout=timeout, include_self=include_self)

    def connect(self, target_host, target_port, sender_name=None):
        """Initiate TCP connection to receiver and perform handshake."""
        if self.connected and is_socket_valid(self.sock):
            self.connection_status.emit("Already connected.")
            return True
        if sender_name is None:
            sender_name = platform.node() or "Sender"
        self.sender_name = sender_name
        self.target_host = target_host
        self.target_port = int(target_port)
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            _configure_tcp_socket(self.sock)
            self.sock.settimeout(10)
            self.sock.connect((self.target_host, self.target_port))
            handshake_msg = f"{HANDSHAKE_REQUEST}:{sender_name}\n"
            self.sock.sendall(handshake_msg.encode())
            try:
                resp = self.sock.recv(64).decode(errors="ignore").strip()
            except socket.timeout:
                raise Exception("No handshake response (timeout).")
            if resp != HANDSHAKE_ACCEPT:
                self.connection_status.emit("Connection rejected by receiver.")
                raise Exception("Connection rejected by receiver.")
            self.sock.settimeout(None)
            self.connected = True
            self.connection_status.emit(f"Connected to {self.target_host}:{self.target_port}")
            return True
        except Exception as e:
            self.disconnect()
            self.error_occurred.emit(str(e))
            self.connection_status.emit(f"Connection failed: {e}")
            return False

    def pause_transfer(self):
        self.paused = True
        self.connection_status.emit("Transfer paused.")

    def resume_transfer(self):
        self.paused = False
        self.connection_status.emit("Transfer resumed.")

    def stop_transfer(self):
        """Soft cancel: signals abort while keeping connection reusable if possible."""
        self.cancelled = True
        self.connection_status.emit("Stopping transfer...")

    def cancel_transfer(self):
        """Hard cancel: stops transfer and closes active transfer socket."""
        self.stop_transfer()
        if self.active_socket:
            try:
                self.active_socket.close()
            except Exception:
                pass
            self.active_socket = None

    def disconnect(self):
        """Close the active connection."""
        self.stop_transfer()
        if self.active_socket:
            try:
                self.active_socket.close()
            except Exception:
                pass
            self.active_socket = None
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None
        self.connected = False
        self.target_host = None
        self.target_port = None
        self.sender_name = None
        self.connection_status.emit("Disconnected.")

    def send_text_data(self, text_data, title="Text Data"):
        """Send raw text/data directly over the active LAN connection."""
        with self._send_lock:
            if not self.connected or not is_socket_valid(self.sock):
                raise ValueError("Not connected to a receiver.")
            payload = text_data.encode("utf-8")
            safe_title = sanitize_filename(title or "Text Data").replace("|", "_")
            header = f"TEXT_DATA:{safe_title}|{len(payload)}\n".encode("utf-8")
            self.sock.settimeout(15)
            self.sock.sendall(header + payload)
            ack = recv_line(self.sock)
            self.sock.settimeout(None)
            if ack != "TEXT_OK":
                raise RuntimeError(f"Unexpected response for data transfer: {ack}")
            return len(payload)

    def _prepare_transfer_items(self, paths):
        """Expand files and folders into [(abs_path, wire_rel_path, ui_key), ...]."""
        items = []
        temp_zip = None
        self.zips_to_cleanup = []

        if self.compress:
            valid_paths = [p for p in paths if os.path.exists(p)]
            if not valid_paths:
                raise ValueError("No valid files or folders selected.")
            label = sanitize_filename(os.path.basename(valid_paths[0])) if len(valid_paths) == 1 else f"batch_{len(valid_paths)}"
            hasher = hashlib.md5()
            for p in sorted(valid_paths):
                hasher.update(os.path.basename(p).encode("utf-8", errors="ignore"))
            digest = hasher.hexdigest()[:8]
            td = tempfile.mkdtemp(prefix="lanshare_")
            self.zips_to_cleanup.append(td)
            zip_name = f"{BUNDLE_PREFIX}{label}_{digest}.zip"
            temp_zip = os.path.join(td, zip_name)
            with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for p in valid_paths:
                    if os.path.isdir(p):
                        parent = os.path.dirname(os.path.abspath(p))
                        for root, dirs, files in os.walk(p):
                            dirs.sort()
                            files.sort()
                            if not files and not dirs:
                                rel_dir = os.path.relpath(root, parent).replace("\\", "/") + "/"
                                zf.writestr(rel_dir, "")
                            for file in files:
                                abs_f = os.path.join(root, file)
                                rel_f = os.path.relpath(abs_f, parent).replace("\\", "/")
                                zf.write(abs_f, arcname=rel_f)
                    else:
                        zf.write(p, arcname=os.path.basename(p))
            items.append((temp_zip, os.path.basename(temp_zip), os.path.basename(valid_paths[0]) if len(valid_paths) == 1 else "__BATCH__"))
            return items, temp_zip

        for p in paths:
            if not os.path.exists(p):
                raise FileNotFoundError(f"Path not found: {p}")
            if os.path.isdir(p):
                folder_name = os.path.basename(os.path.abspath(p))
                parent = os.path.dirname(os.path.abspath(p))
                folder_files = 0
                for root, dirs, files in os.walk(p):
                    dirs.sort()
                    files.sort()
                    for file in files:
                        abs_f = os.path.join(root, file)
                        if os.path.islink(abs_f):
                            continue
                        rel_f = os.path.relpath(abs_f, parent).replace("\\", "/")
                        items.append((abs_f, sanitize_relative_path(rel_f), folder_name))
                        folder_files += 1
                if folder_files == 0:
                    raise ValueError(f"Folder '{folder_name}' contains no files to send.")
            else:
                base = os.path.basename(p)
                items.append((p, sanitize_relative_path(base), base))
        return items, temp_zip

    def send_files(self, target_host=None, target_port=None, filenames=None, sender_name=None, use_existing_socket=True):
        """Send files and/or folders over LAN TCP socket with CRC32 + MD5 verification."""
        temp_zip = None
        s = None
        with self._send_lock:
            try:
                if not filenames:
                    raise ValueError("No files selected to send.")
                if len(filenames) > MAX_FILES_PER_TRANSFER:
                    raise ValueError(f"Too many items selected. Maximum allowed is {MAX_FILES_PER_TRANSFER}.")

                if use_existing_socket and self.connected and is_socket_valid(self.sock):
                    s = self.sock
                    target_host = self.target_host
                    target_port = self.target_port
                else:
                    if not (target_host and target_port):
                        raise ValueError("Target host and port required.")
                    self.disconnect()
                    if not self.connect(target_host, target_port, sender_name):
                        return
                    s = self.sock

                transfer_items, temp_zip = self._prepare_transfer_items(filenames)
                if len(transfer_items) > MAX_FILES_PER_TRANSFER:
                    raise ValueError(f"Too many files inside selected folders ({len(transfer_items)} > {MAX_FILES_PER_TRANSFER}).")

                if not is_socket_valid(s):
                    raise Exception("Socket became invalid before starting transfer.")

                total_bytes = sum(os.path.getsize(abs_p) for abs_p, _, _ in transfer_items)
                self.active_socket = s

                # Send batch count + total byte size (newline-delimited)
                s.sendall(f"{len(transfer_items)}|{total_bytes}\n".encode())
                s.settimeout(60)
                approval_resp = recv_line(s)
                if approval_resp == "TRANSFER_DENIED":
                    raise Exception("Transfer denied by receiver")
                if approval_resp != "TRANSFER_APPROVED":
                    raise Exception(f"Invalid approval response: {approval_resp}")

                sent_overall = 0
                start_time = time.time()
                last_calc_time = start_time
                bytes_since_last_calc = 0
                ui_completed_counts = {}
                ui_total_counts = {}
                for _, _, ui_key in transfer_items:
                    ui_total_counts[ui_key] = ui_total_counts.get(ui_key, 0) + 1

                s.settimeout(30)
                for abs_p, wire_rel, ui_key in transfer_items:
                    fsize = os.path.getsize(abs_p)
                    md5 = compute_md5(abs_p)
                    metadata = f"{wire_rel}{SEPARATOR}{fsize}{SEPARATOR}{md5}\n"
                    if not is_socket_valid(s):
                        raise Exception("Socket became invalid before sending metadata")
                    s.sendall(metadata.encode("utf-8"))

                    resp = recv_line(s) or ""
                    offset = 0
                    if resp.startswith("OFFSET:"):
                        val = resp.split(":", 1)[1].strip()
                        if val == "FULL":
                            sent_overall += fsize
                            pct = int(sent_overall / total_bytes * 100) if total_bytes > 0 else 100
                            self.progress_updated.emit(pct)
                            ui_completed_counts[ui_key] = ui_completed_counts.get(ui_key, 0) + 1
                            if ui_completed_counts[ui_key] >= ui_total_counts[ui_key]:
                                if self.compress:
                                    for orig in filenames:
                                        self.file_status.emit(os.path.basename(orig), "Sent")
                                else:
                                    self.file_status.emit(ui_key, "Already present")
                            continue
                        try:
                            offset = max(0, int(val))
                        except ValueError:
                            offset = 0

                    status_label = f"Resuming {offset}B" if offset > 0 else "Sending"
                    if self.compress:
                        for orig in filenames:
                            self.file_status.emit(os.path.basename(orig), status_label)
                    else:
                        self.file_status.emit(ui_key, status_label)

                    with open(abs_p, "rb") as f:
                        f.seek(offset)
                        sent_overall += offset
                        if fsize == 0:
                            pass
                        while True:
                            data = f.read(CHUNK_SIZE)
                            if not data:
                                break
                            while self.paused:
                                if self.cancelled:
                                    break
                                s.sendall(CMD_KEEPALIVE)
                                time.sleep(0.3)
                            if self.cancelled:
                                s.sendall(CMD_ABORT)
                                raise Exception("Transfer stopped by sender")
                            if not is_socket_valid(s):
                                raise Exception("Socket became invalid during chunk transfer")

                            crc = compute_crc32(data)
                            packet = CMD_DATA + data + crc.to_bytes(4, "big")
                            s.sendall(packet)

                            retries = 3
                            while retries > 0:
                                readable, _, _ = select.select([s], [], [], 5.0)
                                if not readable:
                                    retries -= 1
                                    continue
                                resp2 = s.recv(8)
                                if not resp2:
                                    raise Exception("Receiver closed connection during transfer.")
                                if resp2.startswith(b"RETRY"):
                                    s.sendall(packet)
                                    retries -= 1
                                    continue
                                if resp2.startswith(b"OK"):
                                    break
                                if resp2.startswith(b"STOP_"):
                                    raise Exception("Transfer stopped by receiver")
                                raise Exception(f"Invalid chunk response: {resp2.hex()}")
                            if retries == 0:
                                raise Exception("Failed to receive valid chunk acknowledgment after retries")

                            sent_overall += len(data)
                            bytes_since_last_calc += len(data)

                            now = time.time()
                            dt = now - last_calc_time
                            if dt >= 0.25:
                                speed_bps = bytes_since_last_calc / dt
                                speed_str = format_speed(speed_bps)
                                remaining = max(0, total_bytes - sent_overall)
                                eta_seconds = remaining / speed_bps if speed_bps > 0 else 0
                                eta_str = time.strftime("%H:%M:%S", time.gmtime(eta_seconds))
                                self.transfer_stats.emit(speed_str, eta_str)
                                self.transfer_stats_detail.emit({
                                    "speed_bps": speed_bps,
                                    "speed_mbps": speed_bps / (1024 * 1024),
                                    "speed_str": speed_str,
                                    "eta_str": eta_str,
                                    "transferred_bytes": sent_overall,
                                    "total_bytes": total_bytes,
                                    "elapsed_s": now - start_time,
                                })
                                last_calc_time = now
                                bytes_since_last_calc = 0

                            pct_file = int(f.tell() / fsize * 100) if fsize else 100
                            if not self.compress and ui_total_counts[ui_key] == 1:
                                self.file_progress.emit(ui_key, pct_file)
                            pct_total = int(sent_overall / total_bytes * 100) if total_bytes > 0 else 100
                            self.progress_updated.emit(pct_total)

                    ui_completed_counts[ui_key] = ui_completed_counts.get(ui_key, 0) + 1
                    if ui_completed_counts[ui_key] >= ui_total_counts[ui_key]:
                        if self.compress:
                            for orig in filenames:
                                self.file_status.emit(os.path.basename(orig), "Sent")
                        else:
                            self.file_status.emit(ui_key, "Sent")
                    elif not self.compress:
                        folder_pct = int(ui_completed_counts[ui_key] / ui_total_counts[ui_key] * 100)
                        self.file_progress.emit(ui_key, folder_pct)

                s.settimeout(None)
                elapsed = max(0.001, time.time() - start_time)
                avg_bps = total_bytes / elapsed if total_bytes > 0 else 0.0
                summary = {
                    "direction": "Send",
                    "files": len(transfer_items),
                    "total_bytes": total_bytes,
                    "elapsed": elapsed,
                    "avg_speed_mbps": avg_bps / (1024 * 1024),
                    "avg_speed_str": format_speed(avg_bps),
                    "peer": f"{self.target_host}:{self.target_port}",
                    "mode": "Compressed" if self.compress else "Direct",
                }
                self.connection_status.emit("Transfer complete.")
                self.progress_updated.emit(100)
                self.transfer_summary.emit(summary)
                self.transfer_completed.emit()
            except (ValueError, FileNotFoundError, PermissionError) as e:
                self.error_occurred.emit(str(e))
            except Exception as e:
                msg = str(e)
                if "Transfer stopped" in msg:
                    self.connection_status.emit("Transfer cancelled.")
                    self.progress_updated.emit(0)
                    return
                if self.active_socket is None and "closed" in msg.lower():
                    self.connection_status.emit("Transfer cancelled by user.")
                    return
                self.error_occurred.emit(msg)
                self.connection_status.emit(f"Disconnected (error): {msg}")
                self.disconnect()
            finally:
                self.active_socket = None
                try:
                    if temp_zip and os.path.exists(temp_zip):
                        os.remove(temp_zip)
                except Exception:
                    pass
                self.paused = False
                self.cancelled = False
                for td in self.zips_to_cleanup:
                    try:
                        shutil.rmtree(td)
                    except Exception:
                        pass
                self.zips_to_cleanup = []

    def send_chat_message(self, message):
        """Send a chat message to the connected peer."""
        try:
            target_socket = self.sock if is_socket_valid(self.sock) else self.active_socket
            if not is_socket_valid(target_socket):
                raise Exception("Not connected")
            target_socket.sendall(f"CHAT:{message}\n".encode())
        except Exception as e:
            self.error_occurred.emit(f"Failed to send chat: {e}")

    def start(self):
        if self.mode in ["receive", "both"]:
            self.start_announcing()
            threading.Thread(target=self.receive, daemon=True).start()
            self.connection_status.emit(f"Receiver listening on {self.host}:{self.port}")
        if self.mode in ["send", "both"]:
            self.connection_status.emit("Ready to send.")

    def stop(self):
        self.stop_transfer()
        self._stop_event.set()
        if self.server_sock:
            try:
                self.server_sock.close()
            except Exception:
                pass
            self.server_sock = None
        self.disconnect()
        self.stop_announcing()

    def receive(self):
        s = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((self.host, self.port))
            s.listen(5)
            s.settimeout(1.0)
            self.server_sock = s
            while not self._stop_event.is_set():
                client = None
                client_ip = "Unknown"
                try:
                    client, addr = s.accept()
                    client_ip = addr[0]
                    _configure_tcp_socket(client)
                    self.incoming_connection.emit("Peer", addr)
                    client.settimeout(10.0)
                    msg = recv_line(client)
                    if not msg:
                        client.close()
                        self.connection_status.emit(f"Disconnected from {client_ip}: Empty handshake")
                        continue
                    if msg.startswith(HANDSHAKE_REQUEST):
                        sender_name = msg.split(":", 1)[1].strip() if ":" in msg else client_ip
                        self.peer_name = f"{sender_name} ({client_ip})"
                        self._pending_client = client
                        self.connection_requested.emit(sender_name, self)
                    else:
                        client.close()
                        self.connection_status.emit(f"Disconnected from {client_ip}: Unexpected handshake")
                except socket.timeout:
                    continue
                except OSError:
                    if self._stop_event.is_set():
                        break
                except Exception as e:
                    if client:
                        try:
                            client.close()
                        except Exception:
                            pass
                    self.error_occurred.emit(str(e))
                    self.connection_status.emit(f"Connection error with {client_ip}: {e}")
        except Exception as e:
            if not self._stop_event.is_set():
                self.error_occurred.emit(str(e))
                self.connection_status.emit(f"Receiver error: {e}")
        finally:
            if s:
                try:
                    s.close()
                except Exception:
                    pass
            self.server_sock = None

    def start_transfer(self, client):
        """Handle incoming transfers and data on an accepted client socket."""
        try:
            self.active_socket = client
            while not self._stop_event.is_set():
                if not self._receive_transfer(client):
                    break
        except Exception as e:
            self.error_occurred.emit(str(e))
        finally:
            self.active_socket = None
            try:
                client.close()
            except Exception:
                pass

    def submit_permission_response(self, client, approved):
        """Provide UI permission response to waiting transfer thread."""
        if client in self.pending_transfers:
            self.pending_transfers[client]["approved"] = approved
            self.pending_transfers[client]["event"].set()

    def _receive_transfer(self, client):
        """Wait for batch header or text/chat message on an active connection."""
        try:
            client.settimeout(2.0)
            try:
                initial = recv_line(client)
            except socket.timeout:
                return True
            except BlockingIOError:
                return True

            client.settimeout(15.0)
            if not initial:
                return False

            if initial.startswith("CHAT:"):
                msg_content = initial.split(":", 1)[1]
                self.chat_received.emit(self.peer_name or "Peer", msg_content)
                return True

            if initial.startswith("TEXT_DATA:"):
                header_body = initial.split(":", 1)[1]
                title, length_str = header_body.rsplit("|", 1)
                length = int(length_str)
                payload = recv_n_bytes(client, length)
                if payload is None:
                    return False
                text_content = payload.decode("utf-8", errors="replace")
                client.sendall(b"TEXT_OK\n")
                self.data_received.emit(self.peer_name or "Peer", title, text_content)
                return True

            total_batch_bytes = 0
            try:
                if "|" in initial:
                    num_str, total_str = initial.strip().split("|", 1)
                    num_files = int(num_str)
                    total_batch_bytes = int(total_str)
                else:
                    num_files = int(initial.strip())
            except ValueError:
                logging.warning(f"Invalid transfer header: {initial[:40]}")
                return False

            client.settimeout(None)
            evt = threading.Event()
            self.pending_transfers[client] = {"event": evt, "approved": False}
            self.transfer_permission_requested.emit(num_files, client)
            evt.wait()
            if client not in self.pending_transfers:
                return False
            approved = self.pending_transfers[client]["approved"]
            del self.pending_transfers[client]
            return self._receive_files(client, num_files, approved, total_batch_bytes=total_batch_bytes)
        except Exception as e:
            if "Transfer stopped" in str(e):
                self.connection_status.emit("Transfer cancelled.")
                return True
            self.error_occurred.emit(str(e))
            return False

    def _extract_bundle_safely(self, zip_path, dest_dir):
        """Extract a LANShare compressed bundle safely into dest_dir."""
        dest_abs = os.path.abspath(dest_dir)
        extracted_files = []
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.infolist():
                rel = sanitize_relative_path(member.filename)
                if member.is_dir() or member.filename.endswith("/"):
                    target_dir = os.path.abspath(os.path.join(dest_abs, rel))
                    if target_dir.startswith(dest_abs):
                        os.makedirs(target_dir, exist_ok=True)
                    continue
                target_path = os.path.abspath(os.path.join(dest_abs, rel))
                if not target_path.startswith(dest_abs + os.sep) and target_path != dest_abs:
                    continue
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                with zf.open(member, "r") as src, open(target_path, "wb") as dst:
                    shutil.copyfileobj(src, dst, length=262144)
                extracted_files.append((rel, target_path, os.path.getsize(target_path)))
        return extracted_files

    def _receive_files(self, client, num_files, approved, total_batch_bytes=0):
        """Receive files with resume, CRC32 per chunk, MD5 verification, and folder extraction."""
        try:
            client.settimeout(30)
            client.setblocking(True)
            self.active_socket = client
            if not approved:
                client.sendall(b"TRANSFER_DENIED\n")
                self.connection_status.emit("Transfer denied")
                return True

            client.sendall(b"TRANSFER_APPROVED\n")
            batch_start = time.time()
            last_calc_time = batch_start
            bytes_since_last_calc = 0
            batch_received = 0
            received_count = 0

            save_base = os.path.abspath(self.save_dir) if self.save_dir else os.path.abspath(".")
            os.makedirs(save_base, exist_ok=True)

            for _ in range(num_files):
                meta = recv_line(client)
                if not meta:
                    raise Exception("Connection closed by sender during metadata")
                try:
                    raw_rel_name, filesize_str, expected_md5 = meta.split(SEPARATOR)
                    filesize = int(filesize_str)
                    expected_md5 = expected_md5.strip().lower()
                except ValueError:
                    raise Exception(f"Invalid metadata format: {meta}")

                safe_rel = sanitize_relative_path(raw_rel_name)
                receiving_path = os.path.abspath(os.path.join(save_base, safe_rel.replace("/", os.sep)))
                if not (receiving_path == save_base or receiving_path.startswith(save_base + os.sep)):
                    raise Exception(f"Unsafe target path rejected: {raw_rel_name}")
                os.makedirs(os.path.dirname(receiving_path), exist_ok=True)

                self.file_metadata.emit(safe_rel, filesize)

                existing = 0
                if os.path.exists(receiving_path):
                    existing = os.path.getsize(receiving_path)
                    if existing == filesize:
                        if compute_md5(receiving_path).lower() == expected_md5:
                            client.sendall(b"OFFSET:FULL\n")
                            self.file_status.emit(safe_rel, "Already present")
                            batch_received += filesize
                            received_count += 1
                            pct_batch = int(batch_received / total_batch_bytes * 100) if total_batch_bytes > 0 else 100
                            self.progress_updated.emit(pct_batch)
                            continue
                        existing = 0
                    elif existing > filesize:
                        existing = 0

                client.sendall(f"OFFSET:{existing}\n".encode())
                bytes_received = existing
                batch_received += existing
                self.file_status.emit(safe_rel, "Receiving")

                file_mode = "r+b" if (existing > 0 and os.path.exists(receiving_path)) else "wb"
                with open(receiving_path, file_mode) as f:
                    if existing > 0:
                        f.seek(existing)
                        f.truncate(existing)
                    chunk_retry_count = 0
                    max_retries = 3
                    while bytes_received < filesize:
                        if self.paused:
                            time.sleep(0.2)
                            continue
                        readable, _, _ = select.select([client], [], [], 1.0)
                        if not readable:
                            if self.cancelled:
                                client.sendall(b"STOP_")
                                raise Exception("Transfer stopped by receiver")
                            continue

                        bytes_remaining = filesize - bytes_received
                        next_chunk_size = min(bytes_remaining, CHUNK_SIZE)
                        cmd = recv_n_bytes(client, 1)
                        if not cmd:
                            raise Exception("Connection closed waiting for command")
                        if cmd == CMD_ABORT:
                            raise Exception("Transfer aborted by sender")
                        if cmd in (CMD_KEEPALIVE, CMD_PAUSE):
                            continue
                        if cmd != CMD_DATA:
                            raise Exception(f"Protocol error: Unexpected command {cmd}")

                        chunk = recv_n_bytes(client, next_chunk_size + 4)
                        if not chunk:
                            raise Exception("Connection closed during data body")
                        payload_data = chunk[:-4]
                        rec_crc = int.from_bytes(chunk[-4:], "big")
                        if self.cancelled:
                            client.sendall(b"STOP_")
                            raise Exception("Transfer stopped by receiver")
                        if compute_crc32(payload_data) != rec_crc:
                            chunk_retry_count += 1
                            if chunk_retry_count >= max_retries:
                                raise Exception(f"CRC failed after {max_retries} retries")
                            client.sendall(b"RETRY")
                            continue

                        chunk_retry_count = 0
                        client.sendall(b"OK")
                        f.write(payload_data)
                        bytes_received += len(payload_data)
                        batch_received += len(payload_data)
                        bytes_since_last_calc += len(payload_data)

                        now = time.time()
                        dt = now - last_calc_time
                        if dt >= 0.25:
                            speed_bps = bytes_since_last_calc / dt
                            speed_str = format_speed(speed_bps)
                            denom = total_batch_bytes if total_batch_bytes > 0 else filesize
                            current = batch_received if total_batch_bytes > 0 else bytes_received
                            remaining = max(0, denom - current)
                            eta_seconds = remaining / speed_bps if speed_bps > 0 else 0
                            eta_str = time.strftime("%H:%M:%S", time.gmtime(eta_seconds))
                            self.transfer_stats.emit(speed_str, eta_str)
                            self.transfer_stats_detail.emit({
                                "speed_bps": speed_bps,
                                "speed_mbps": speed_bps / (1024 * 1024),
                                "speed_str": speed_str,
                                "eta_str": eta_str,
                                "transferred_bytes": current,
                                "total_bytes": denom,
                                "elapsed_s": now - batch_start,
                            })
                            last_calc_time = now
                            bytes_since_last_calc = 0

                        pct_file = int(bytes_received / filesize * 100) if filesize else 100
                        self.file_progress.emit(safe_rel, pct_file)
                        if total_batch_bytes > 0:
                            self.progress_updated.emit(int(batch_received / total_batch_bytes * 100))
                        else:
                            self.progress_updated.emit(pct_file)
                    f.flush()

                # Verify MD5 integrity
                actual_md5 = compute_md5(receiving_path).lower()
                if actual_md5 != expected_md5:
                    self.file_status.emit(safe_rel, "Checksum Error")
                    raise Exception(f"MD5 mismatch for {safe_rel}: expected {expected_md5}, got {actual_md5}")

                # Auto-extract LANShare compressed folder bundles
                if os.path.basename(receiving_path).startswith(BUNDLE_PREFIX) and receiving_path.endswith(".zip"):
                    try:
                        extracted = self._extract_bundle_safely(receiving_path, save_base)
                        os.remove(receiving_path)
                        for ext_rel, _, ext_size in extracted:
                            self.file_metadata.emit(ext_rel, ext_size)
                            self.file_status.emit(ext_rel, "Received")
                        self.file_status.emit(safe_rel, "Extracted")
                        received_count += max(1, len(extracted))
                    except Exception as ext_err:
                        logging.error(f"Bundle extraction failed for {receiving_path}: {ext_err}")
                        self.file_status.emit(safe_rel, "Received")
                        received_count += 1
                else:
                    self.file_progress.emit(safe_rel, 100)
                    self.file_status.emit(safe_rel, "Received")
                    received_count += 1

            elapsed = max(0.001, time.time() - batch_start)
            eff_bytes = total_batch_bytes if total_batch_bytes > 0 else batch_received
            avg_bps = eff_bytes / elapsed if eff_bytes > 0 else 0.0
            self.progress_updated.emit(100)
            self.transfer_summary.emit({
                "direction": "Receive",
                "files": received_count,
                "total_bytes": eff_bytes,
                "elapsed": elapsed,
                "avg_speed_mbps": avg_bps / (1024 * 1024),
                "avg_speed_str": format_speed(avg_bps),
                "peer": self.peer_name or "Sender",
                "mode": "Direct",
            })
            self.transfer_completed.emit()
            return True
        except Exception as e:
            if "Transfer stopped" in str(e):
                self.connection_status.emit("Transfer cancelled.")
                self.progress_updated.emit(0)
                return True
            if self.active_socket is not None:
                self.error_occurred.emit(str(e))
            return False
        finally:
            self.active_socket = None
            self.paused = False
            self.cancelled = False


LANShareApp = P2PApp
