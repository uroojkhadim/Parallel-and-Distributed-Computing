"""CNN model factory (custom CNN, ResNet18, MobileNetV2)."""

from __future__ import annotations


def build_model(model_name: str, num_classes: int, pretrained: bool = False):
    """Return (model, description). Weights download only if explicitly asked."""
    import torch.nn as nn
    from torchvision import models

    if num_classes < 1:
        raise ValueError("num_classes must be >= 1")

    if model_name == "custom_cnn":
        model = nn.Sequential(
            _conv_block(3, 32, 3),
            _conv_block(32, 64, 3),
            nn.MaxPool2d(2),
            _conv_block(64, 128, 3),
            nn.MaxPool2d(2),
            nn.AdaptiveAvgPool2d((4, 4)),
            nn.Flatten(),
            nn.Linear(128 * 4 * 4, 256),
            nn.ReLU(inplace=True),
            nn.Dropout(0.4),
            nn.Linear(256, num_classes),
        )
        return model, "Custom CNN (5 conv layers, 2.3M params)"

    if model_name == "resnet18":
        weights = models.ResNet18_Weights.DEFAULT if pretrained else None
        model = models.resnet18(weights=weights)
        model.fc = nn.Linear(model.fc.in_features, num_classes)
        return model, "ResNet18 (pretrained)" if pretrained else "ResNet18 (random init)"

    if model_name == "mobilenet_v2":
        weights = models.MobileNet_V2_Weights.DEFAULT if pretrained else None
        model = models.mobilenet_v2(weights=weights)
        model.classifier[1] = nn.Linear(model.classifier[1].in_features, num_classes)
        return model, "MobileNetV2 (pretrained)" if pretrained else "MobileNetV2 (random init)"

    raise ValueError(f"unsupported model: {model_name}")


def _conv_block(in_channels: int, out_channels: int, kernel: int):
    import torch.nn as nn

    padding = kernel // 2
    return nn.Sequential(
        nn.Conv2d(in_channels, out_channels, kernel, padding=padding),
        nn.BatchNorm2d(out_channels),
        nn.ReLU(inplace=True),
        nn.Conv2d(out_channels, out_channels, kernel, padding=padding),
        nn.BatchNorm2d(out_channels),
        nn.ReLU(inplace=True),
        nn.MaxPool2d(2),
    )


def build_optimizer(name: str, parameters, learning_rate: float):
    import torch

    if name == "adam":
        return torch.optim.Adam(parameters, lr=learning_rate)
    if name == "adamw":
        return torch.optim.AdamW(parameters, lr=learning_rate, weight_decay=1e-4)
    if name == "sgd":
        return torch.optim.SGD(parameters, lr=learning_rate, momentum=0.9, weight_decay=1e-4)
    if name == "rmsprop":
        return torch.optim.RMSprop(parameters, lr=learning_rate)
    raise ValueError(f"unsupported optimizer: {name}")


def count_parameters(model) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)
