"""PyTorch runtime helpers (device selection, availability checks)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DeviceChoice:
    device: object
    label: str
    warning: str = ""
    gpu_name: str = ""
    cuda_available: bool = False


def torch_import_error() -> str | None:
    try:
        import torch  # noqa: F401
        import torchvision  # noqa: F401
    except Exception as exc:  # pragma: no cover - depends on installation
        return f"PyTorch is unavailable: {exc}"
    return None


def resolve_device(preference: str = "auto") -> DeviceChoice:
    """Pick the real execution device; never pretend a GPU was used."""
    import torch

    cuda_ok = bool(torch.cuda.is_available())
    gpu_name = torch.cuda.get_device_name(0) if cuda_ok else ""
    warning = ""
    if preference == "cpu":
        return DeviceChoice(torch.device("cpu"), "cpu", "", gpu_name, cuda_ok)
    if preference == "cuda":
        if cuda_ok:
            return DeviceChoice(torch.device("cuda"), "cuda", "", gpu_name, True)
        warning = (
            "CUDA was requested but is not available on this computer "
            f"(torch {torch.__version__}, CUDA build {torch.version.cuda or 'none'}). "
            "Training continues on CPU."
        )
        return DeviceChoice(torch.device("cpu"), "cpu", warning, gpu_name, False)
    if cuda_ok:
        return DeviceChoice(torch.device("cuda"), "cuda", "", gpu_name, True)
    return DeviceChoice(torch.device("cpu"), "cpu", "", gpu_name, False)


def describe_torch() -> dict:
    try:
        import torch

        cuda_ok = bool(torch.cuda.is_available())
        return {
            "version": torch.__version__,
            "cuda_build": torch.version.cuda or "",
            "cuda_available": cuda_ok,
            "device_count": torch.cuda.device_count() if cuda_ok else 0,
            "gpu_name": torch.cuda.get_device_name(0) if cuda_ok else "",
        }
    except Exception:
        return {
            "version": "not installed",
            "cuda_build": "",
            "cuda_available": False,
            "device_count": 0,
            "gpu_name": "",
        }


def gpu_label() -> str:
    info = describe_torch()
    if info["cuda_available"]:
        return info["gpu_name"] or "NVIDIA GPU"
    return "CPU only"
