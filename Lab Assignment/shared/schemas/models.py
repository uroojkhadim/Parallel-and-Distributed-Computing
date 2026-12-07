"""Request/response schemas shared by the FastAPI server and Qt client."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

MODEL_CHOICES = ["custom_cnn", "resnet18", "mobilenet_v2"]
OPTIMIZER_CHOICES = ["adam", "adamw", "sgd", "rmsprop"]
DEVICE_CHOICES = ["auto", "cpu", "cuda"]
EXPERIMENT_MODES = ["A", "B", "C", "D"]

MODEL_LABELS = {
    "custom_cnn": "Custom CNN",
    "resnet18": "ResNet18",
    "mobilenet_v2": "MobileNetV2",
}

JOB_STATUSES = [
    "queued",
    "preparing",
    "running",
    "paused",
    "completed",
    "failed",
    "cancelled",
]


class TrainingConfig(BaseModel):
    model_name: str = "custom_cnn"
    epochs: int = Field(5, ge=1, le=500)
    batch_size: int = Field(32, ge=1, le=2048)
    learning_rate: float = Field(0.001, gt=0.0, le=10.0)
    optimizer: str = "adam"
    image_size: int = Field(128, ge=32, le=1024)
    val_split: float = Field(0.15, ge=0.01, le=0.5)
    test_split: float = Field(0.1, ge=0.0, le=0.5)
    seed: int = Field(777, ge=0, le=2**31 - 1)
    num_workers: int = Field(2, ge=0, le=32)
    early_stopping: bool = False
    patience: int = Field(3, ge=1, le=50)
    device: str = "auto"
    pretrained: bool = False

    def validate_choices(self) -> "TrainingConfig":
        if self.model_name not in MODEL_CHOICES:
            raise ValueError(f"unsupported model: {self.model_name}")
        if self.optimizer not in OPTIMIZER_CHOICES:
            raise ValueError(f"unsupported optimizer: {self.optimizer}")
        if self.device not in DEVICE_CHOICES:
            raise ValueError(f"unsupported device: {self.device}")
        if self.val_split + self.test_split >= 0.9:
            raise ValueError("validation + test split must leave at least 10% for training")
        return self


class DatasetSummary(BaseModel):
    dataset_id: Optional[str] = None
    name: str = ""
    root: str = ""
    total_images: int = 0
    valid_images: int = 0
    invalid_images: int = 0
    classes: List[str] = Field(default_factory=list)
    class_counts: Dict[str, int] = Field(default_factory=dict)
    size_bytes: int = 0
    min_width: int = 0
    min_height: int = 0
    max_width: int = 0
    max_height: int = 0
    avg_width: float = 0.0
    avg_height: float = 0.0
    train_count: int = 0
    val_count: int = 0
    test_count: int = 0
    invalid_files: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class UploadStartRequest(BaseModel):
    upload_id: Optional[str] = Field(None, max_length=32)
    filename: str = Field(..., min_length=1, max_length=255)
    size_bytes: int = Field(..., ge=1)
    sha256: str = Field(..., min_length=64, max_length=64)
    dataset_name: str = Field("dataset", max_length=120)


class UploadStartResponse(BaseModel):
    upload_id: str
    offset: int = 0
    chunk_size: int


class UploadStatusResponse(BaseModel):
    upload_id: str
    offset: int
    size_bytes: int
    complete: bool = False


class UploadCompleteResponse(BaseModel):
    dataset_id: str
    summary: DatasetSummary
    receive_seconds: float
    verified: bool


class JobSubmitRequest(BaseModel):
    name: str = Field("training-run", max_length=120)
    dataset_id: str
    config: TrainingConfig
    experiment_mode: str = "D"
    notes: str = ""
    transfer_info: Dict[str, Any] = Field(default_factory=dict)


class JobControlRequest(BaseModel):
    action: str  # pause | resume | cancel


class JobProgress(BaseModel):
    epoch: int = 0
    total_epochs: int = 0
    batch: int = 0
    total_batches: int = 0
    train_loss: float = 0.0
    val_loss: float = 0.0
    train_accuracy: float = 0.0
    val_accuracy: float = 0.0
    elapsed_seconds: float = 0.0
    eta_seconds: float = 0.0
    percent: float = 0.0


class HardwareStats(BaseModel):
    cpu_percent: float = 0.0
    ram_percent: float = 0.0
    ram_used_bytes: int = 0
    ram_total_bytes: int = 0
    gpu_available: bool = False
    gpu_name: str = ""
    gpu_utilization: Optional[float] = None
    gpu_memory_used_mb: Optional[float] = None
    gpu_memory_total_mb: Optional[float] = None
    gpu_temperature_c: Optional[float] = None
    device_in_use: str = "cpu"
    torch_cuda: bool = False
    torch_version: str = ""


class JobInfo(BaseModel):
    id: str
    name: str
    status: str = "queued"
    created_at: str = ""
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    dataset_id: str = ""
    dataset_name: str = ""
    class_names: List[str] = Field(default_factory=list)
    config: Optional[TrainingConfig] = None
    experiment_mode: str = "D"
    device_requested: str = "auto"
    device_used: str = "cpu"
    progress: JobProgress = Field(default_factory=JobProgress)
    hardware: HardwareStats = Field(default_factory=HardwareStats)
    history: List[Dict[str, Any]] = Field(default_factory=list)
    logs: List[str] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    results_available: bool = False
    queue_position: int = 0
    notes: str = ""


class JobListResponse(BaseModel):
    jobs: List[JobInfo] = Field(default_factory=list)


class ServerStatus(BaseModel):
    name: str
    hostname: str
    ip: str
    port: int
    version: str
    auth_required: bool
    running: bool = True
    gpu_name: str = "CPU"
    torch_cuda: bool = False
    queue_length: int = 0
    active_jobs: int = 0
    connected_clients: List[str] = Field(default_factory=list)


class PingResponse(BaseModel):
    ok: bool = True
    name: str
    version: str
    gpu_name: str = "CPU"
    torch_cuda: bool = False
    device_count: int = 0
    datasets: int = 0
