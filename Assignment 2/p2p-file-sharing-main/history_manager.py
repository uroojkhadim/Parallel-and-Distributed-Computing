import csv
import json
import logging
import os
from datetime import datetime


class HistoryManager:
    def __init__(self, filename="transfer_history.json"):
        self.filename = filename
        self.history = self._load_history()

    def _load_history(self):
        if not os.path.exists(self.filename):
            return []
        try:
            with open(self.filename, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logging.error(f"Failed to load history: {e}")
            return []

    def add_entry(self, direction, filename, size_mb, peer, status, speed="-", path=""):
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "direction": direction,
            "filename": filename,
            "size_mb": size_mb,
            "peer": peer,
            "speed": speed,
            "status": status,
            "path": path,
        }
        self.history.insert(0, entry)
        self._save_history()

    def _save_history(self):
        try:
            with open(self.filename, "w", encoding="utf-8") as f:
                json.dump(self.history, f, indent=4, ensure_ascii=False)
        except Exception as e:
            logging.error(f"Failed to save history: {e}")

    def get_history(self):
        return self.history

    def clear_history(self):
        self.history = []
        self._save_history()

    def export_csv(self, csv_path):
        fieldnames = ["timestamp", "direction", "filename", "size_mb", "peer", "speed", "status", "path"]
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for entry in self.history:
                row = {k: entry.get(k, "") for k in fieldnames}
                writer.writerow(row)
