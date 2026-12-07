"""Real hardware monitoring: CPU/RAM via psutil, GPU via NVML."""

from __future__ import annotations

import logging
import threading
from typing import Optional

log = logging.getLogger("gpushare.hardware")


class HardwareMonitor:
    """Samples system and NVIDIA GPU telemetry.

    NVML is optional: when no NVIDIA driver/library is present the GPU fields
    stay None so the UI can display "not available" instead of fake numbers.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._nvml = None
        self._handle = None
        self.gpu_name = ""
        self.gpu_memory_total_mb: Optional[float] = None
        self._initialise_psutil()
        self._initialise_nvml()

    # ------------------------------------------------------------------ setup
    def _initialise_psutil(self) -> None:
        try:
            import psutil

            self._psutil = psutil
            psutil.cpu_percent(interval=None)  # prime the counter
        except Exception as exc:  # pragma: no cover
            self._psutil = None
            log.warning("psutil unavailable: %s", exc)

    def _initialise_nvml(self) -> None:
        try:
            import pynvml

            pynvml.nvmlInit()
            self._nvml = pynvml
            if pynvml.nvmlDeviceGetCount() > 0:
                self._handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                name = pynvml.nvmlDeviceGetName(self._handle)
                self.gpu_name = name.decode() if isinstance(name, bytes) else str(name)
                try:
                    mem = pynvml.nvmlDeviceGetMemoryInfo(self._handle)
                    self.gpu_memory_total_mb = round(mem.total / (1024 * 1024), 1)
                except Exception:
                    pass
        except Exception:
            self._nvml = None
            self._handle = None

    # ------------------------------------------------------------------ query
    @property
    def gpu_available(self) -> bool:
        return self._handle is not None

    def gpu_summary(self) -> dict:
        return {
            "available": self.gpu_available,
            "name": self.gpu_name or self._torch_gpu_name() or "",
            "memory_total_mb": self.gpu_memory_total_mb,
        }

    @staticmethod
    def _torch_gpu_name() -> str:
        try:
            import torch

            if torch.cuda.is_available():
                return torch.cuda.get_device_name(0)
        except Exception:
            pass
        return ""

    def sample(self) -> dict:
        with self._lock:
            stats = {
                "cpu_percent": 0.0,
                "ram_percent": 0.0,
                "ram_used_bytes": 0,
                "ram_total_bytes": 0,
                "gpu_available": self.gpu_available,
                "gpu_name": self.gpu_name or self._torch_gpu_name(),
                "gpu_utilization": None,
                "gpu_memory_used_mb": None,
                "gpu_memory_total_mb": self.gpu_memory_total_mb,
                "gpu_temperature_c": None,
            }
            if self._psutil is not None:
                try:
                    vm = self._psutil.virtual_memory()
                    stats["cpu_percent"] = float(self._psutil.cpu_percent(interval=None))
                    stats["ram_percent"] = float(vm.percent)
                    stats["ram_used_bytes"] = int(vm.used)
                    stats["ram_total_bytes"] = int(vm.total)
                except Exception:
                    pass
            if self._nvml is not None and self._handle is not None:
                stats.update(self._sample_gpu())
            return stats

    def _sample_gpu(self) -> dict:
        out = {}
        try:
            util = self._nvml.nvmlDeviceGetUtilizationRates(self._handle)
            out["gpu_utilization"] = float(util.gpu)
        except Exception:
            pass
        try:
            mem = self._nvml.nvmlDeviceGetMemoryInfo(self._handle)
            out["gpu_memory_used_mb"] = round(mem.used / (1024 * 1024), 1)
            out["gpu_memory_total_mb"] = round(mem.total / (1024 * 1024), 1)
        except Exception:
            pass
        try:
            out["gpu_temperature_c"] = float(
                self._nvml.nvmlDeviceGetTemperature(self._handle, self._nvml.NVML_TEMPERATURE_GPU)
            )
        except Exception:
            pass
        return out

    def close(self) -> None:
        if self._nvml is not None:
            try:
                self._nvml.nvmlShutdown()
            except Exception:
                pass
            self._nvml = None
            self._handle = None
