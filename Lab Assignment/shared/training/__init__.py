"""Training core shared by the server engine and the client's local (experiment A) run."""

from .dataset import DatasetIndex, ImageListDataset, build_transforms, discover_dataset  # noqa: F401
from .models import build_model, build_optimizer, count_parameters  # noqa: F401
from .runtime import describe_torch, resolve_device, torch_import_error  # noqa: F401
