import psutil
import socket
import subprocess
import shutil

class ResourceMonitor:
    @staticmethod
    def get_hostname() -> str:
        return socket.gethostname()

    @staticmethod
    def get_ip() -> str:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"

    @staticmethod
    def get_cpu_cores() -> int:
        return psutil.cpu_count(logical=True) or 4

    @staticmethod
    def get_ram_gb() -> float:
        return round(psutil.virtual_memory().total / (1024 ** 3), 2)

    @staticmethod
    def get_cpu_percent() -> float:
        return round(psutil.cpu_percent(interval=None), 1)

    @staticmethod
    def get_ram_percent() -> float:
        return round(psutil.virtual_memory().percent, 1)

    @staticmethod
    def get_gpu_info() -> str:
        if shutil.which("nvidia-smi"):
            try:
                out = subprocess.check_output(
                    ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                    timeout=2,
                    text=True
                ).strip()
                if out:
                    lines = out.split("\n")
                    return lines[0] # e.g. "NVIDIA GeForce RTX 3080, 10240 MB"
            except Exception:
                pass
        return "N/A (CPU Only)"
