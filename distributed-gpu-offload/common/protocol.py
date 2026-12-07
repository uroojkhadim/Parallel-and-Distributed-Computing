"""
Shared wire protocol for the offload system (used by both client/ and server/).

Control messages are JSON objects framed as:   [4-byte big-endian length][UTF-8 JSON]
File payloads are raw bytes that directly follow a control message announcing their
size, so the receiver always knows exactly how many bytes to read.

Message flow (see README "Protocol" for the full table):

  C -> S  HELLO {version, token}          S -> C  HELLO_ACK {gpu, nvenc, queue_depth}
  C -> S  PING  {ts}                      S -> C  PONG
  C -> S  SUBMIT {job_id, size, sha256, settings}   S -> C  ACCEPT {offset}
  C -> S  <raw bytes from offset>         S -> C  TRANSFER_OK | TRANSFER_BAD
  S -> C  STATE / LOG / PROGRESS / HEARTBEAT ... DONE | FAILED | CANCELLED
  C -> S  GET_RESULT {job_id, offset}     S -> C  RESULT_META {size, sha256} + raw bytes
  C -> S  CLEANUP / CANCEL / ATTACH / BYE
"""
import hashlib
import json
import socket
import struct

PROTOCOL_VERSION = 1
DEFAULT_PORT = 5050
CHUNK_SIZE = 1024 * 1024
MAX_CONTROL_MSG = 1 << 20      # reject JSON frames larger than 1 MiB
HEARTBEAT_INTERVAL = 5         # server -> client keep-alive while a job runs (seconds)
CLIENT_IDLE_TIMEOUT = 30       # client declares the link dead after this much silence
CONNECT_TIMEOUT = 5


class ProtocolError(Exception):
    """Malformed or unexpected data from the peer (not retryable)."""


def tune_socket(sock):
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)


def send_msg(sock, obj):
    payload = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    sock.sendall(struct.pack("!I", len(payload)) + payload)


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(min(n - len(buf), 1 << 16))
        if not chunk:
            raise ConnectionError("peer closed the connection")
        buf += chunk
    return bytes(buf)


def recv_msg(sock):
    (length,) = struct.unpack("!I", recv_exact(sock, 4))
    if length > MAX_CONTROL_MSG:
        raise ProtocolError(f"control frame too large ({length} bytes)")
    try:
        msg = json.loads(recv_exact(sock, length))
    except ValueError as exc:
        raise ProtocolError("invalid JSON control frame") from exc
    if not isinstance(msg, dict):
        raise ProtocolError("control frame is not a JSON object")
    return msg


def sha256_file(path, chunk=CHUNK_SIZE):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def send_file(sock, path, offset=0, on_bytes=None):
    """Stream path[offset:] to the peer. on_bytes(total_done) is called per chunk."""
    done = offset
    with open(path, "rb") as f:
        f.seek(offset)
        while True:
            block = f.read(CHUNK_SIZE)
            if not block:
                break
            sock.sendall(block)
            done += len(block)
            if on_bytes:
                on_bytes(done)
    return done


def recv_file(sock, path, offset, total_size, on_bytes=None):
    """Receive bytes until the file holds total_size bytes. offset > 0 appends (resume)."""
    done = offset
    with open(path, "r+b" if offset else "wb") as f:
        f.seek(offset)
        f.truncate(offset)
        while done < total_size:
            chunk = sock.recv(min(CHUNK_SIZE, total_size - done))
            if not chunk:
                raise ConnectionError("connection lost mid-transfer")
            f.write(chunk)
            done += len(chunk)
            if on_bytes:
                on_bytes(done)
    return done


def human_size(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
