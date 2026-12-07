"""Resource-utilisation samplers used for the benchmarking report."""
import shutil
import subprocess
import threading


def query_gpu():
    """Return {name, vram_total_mb, vram_used_mb, util_pct} for GPU 0, or None."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total,memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5).stdout.strip().splitlines()[0]
        name, total, used, util = [x.strip() for x in out.split(",")]
        return {"name": name, "vram_total_mb": int(total), "vram_used_mb": int(used), "util_pct": int(util)}
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


class _Sampler:
    def __init__(self, interval=1.0):
        self.interval = interval
        self.data = []
        self._halt = threading.Event()
        self._thread = None

    def sample(self):            # overridden
        return None

    def prime(self):
        pass

    def start(self):
        self.prime()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def _loop(self):
        while not self._halt.is_set():
            s = self.sample()
            if s is not None:
                self.data.append(s)
            self._halt.wait(self.interval)

    def stop(self):
        self._halt.set()
        if self._thread:
            self._thread.join(timeout=3)
        return self.summary()

    def summary(self):
        return {}


class GpuSampler(_Sampler):
    def sample(self):
        q = query_gpu()
        return (q["util_pct"], q["vram_used_mb"]) if q else None

    def summary(self):
        if not self.data:
            return {}
        util = [d[0] for d in self.data]
        mem = [d[1] for d in self.data]
        return {"gpu_util_avg": round(sum(util) / len(util), 1), "gpu_util_max": max(util),
                "vram_max_mb": max(mem)}


class CpuSampler(_Sampler):
    """System-wide CPU % (needs psutil; silently reports nothing without it)."""
    def prime(self):
        try:
            import psutil
            psutil.cpu_percent(interval=None)
        except ImportError:
            pass

    def sample(self):
        try:
            import psutil
            return psutil.cpu_percent(interval=None)
        except ImportError:
            return None

    def summary(self):
        if not self.data:
            return {}
        return {"cpu_avg": round(sum(self.data) / len(self.data), 1), "cpu_max": max(self.data)}
