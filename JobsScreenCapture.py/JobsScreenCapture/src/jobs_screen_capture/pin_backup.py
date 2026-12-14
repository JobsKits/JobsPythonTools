"""Opt-in backup of pinned images and their visual state."""

import json
import re
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QIODevice, QSaveFile
from PySide6.QtGui import QImage

IMAGE_NAME = re.compile(r"pin-[0-9a-f]{32}\.png\Z")


class PinBackup:
    def __init__(self, directory: Path):
        self.directory = directory
        self.manifest = directory / "pins.json"

    def load(self):
        if not self.manifest.is_file():
            return [], "默认"
        document = json.loads(self.manifest.read_text(encoding="utf-8"))
        pins = []
        for entry in document.get("pins", []):
            filename = entry.get("file", "")
            if not isinstance(filename, str) or not IMAGE_NAME.fullmatch(filename):
                continue
            image = QImage(str(self.directory / filename))
            if not image.isNull():
                pins.append((image, entry))
        return pins, document.get("group", "默认")

    def save(self, entries, group):
        self.directory.mkdir(parents=True, exist_ok=True)
        created = []
        document = {"group": group, "pins": []}
        try:
            for image, attributes in entries:
                target = self.directory / f"pin-{uuid4().hex}.png"
                created.append(target)
                if not image.save(str(target), "PNG"):
                    raise OSError(f"无法保存贴图 {target.name}。")
                document["pins"].append({**attributes, "file": target.name})
            payload = json.dumps(document, ensure_ascii=False).encode("utf-8")
            file = QSaveFile(str(self.manifest))
            if not file.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError(file.errorString())
            if file.write(payload) != len(payload) or not file.commit():
                raise OSError(file.errorString())
        except (OSError, TypeError, ValueError):
            for path in created:
                path.unlink(missing_ok=True)
            raise
        self._remove_images(keep=set(created))

    def clear(self):
        self.manifest.unlink(missing_ok=True)
        self._remove_images(keep=set())

    def _remove_images(self, keep):
        for path in self.directory.glob("pin-*.png"):
            if IMAGE_NAME.fullmatch(path.name) and path not in keep:
                path.unlink(missing_ok=True)
