import json
import logging
import os


class SettingsManager:
    def __init__(self, filename="config.json"):
        self.filename = filename
        self.settings = self._load_settings()

    def _load_settings(self):
        if not os.path.exists(self.filename):
            return self._default_settings()
        try:
            with open(self.filename, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            defaults = self._default_settings()
            defaults.update(loaded)
            return defaults
        except Exception as e:
            logging.error(f"Failed to load settings: {e}")
            return self._default_settings()

    def _default_settings(self):
        return {
            "language": "en",
            "window_width": 1060,
            "window_height": 740,
            "window_x": 100,
            "window_y": 100,
            "save_dir": os.path.join(os.path.expanduser("~"), "Downloads", "LANShare"),
            "auto_accept": True,
            "auto_refresh": True,
            "listen_port": 5000,
            "theme": "light",
        }

    def save_settings(self):
        try:
            with open(self.filename, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=4, ensure_ascii=False)
        except Exception as e:
            logging.error(f"Failed to save settings: {e}")

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save_settings()
