"""Model evaluation: loss/accuracy, confusion matrix, classification report."""

from __future__ import annotations

from typing import Sequence


def evaluate_model(model, loader, device, class_names: Sequence[str], criterion=None) -> dict:
    """Run one pass over ``loader`` and return genuine metrics."""
    import torch

    import time

    if criterion is None:
        criterion = torch.nn.CrossEntropyLoss()

    model.eval()
    total_loss = 0.0
    total = 0
    correct = 0
    y_true: list[int] = []
    y_pred: list[int] = []
    started = time.perf_counter()
    with torch.no_grad():
        for inputs, targets in loader:
            inputs = inputs.to(device, non_blocking=True)
            targets = targets.to(device, non_blocking=True)
            outputs = model(inputs)
            loss = criterion(outputs, targets)
            total_loss += float(loss.item()) * targets.size(0)
            preds = outputs.argmax(dim=1)
            correct += int((preds == targets).sum().item())
            total += int(targets.size(0))
            y_true.extend(targets.detach().cpu().tolist())
            y_pred.extend(preds.detach().cpu().tolist())
    elapsed = time.perf_counter() - started
    accuracy = correct / total if total else 0.0
    avg_loss = total_loss / total if total else 0.0
    matrix, report_text, report_dict = classification(y_true, y_pred, class_names)
    return {
        "loss": avg_loss,
        "accuracy": accuracy,
        "samples": total,
        "seconds": elapsed,
        "confusion_matrix": matrix,
        "classification_report": report_dict,
        "classification_report_text": report_text,
        "y_true": y_true,
        "y_pred": y_pred,
    }


def classification(y_true: Sequence[int], y_pred: Sequence[int], class_names: Sequence[str]):
    from sklearn.metrics import classification_report, confusion_matrix

    labels = list(range(len(class_names)))
    matrix = confusion_matrix(y_true, y_pred, labels=labels).tolist() if y_true else []
    if y_true:
        report_text = classification_report(
            y_true, y_pred, labels=labels, target_names=list(class_names), zero_division=0
        )
        report_dict = classification_report(
            y_true,
            y_pred,
            labels=labels,
            target_names=list(class_names),
            zero_division=0,
            output_dict=True,
        )
    else:
        report_text = "no samples evaluated"
        report_dict = {}
    return matrix, report_text, report_dict
