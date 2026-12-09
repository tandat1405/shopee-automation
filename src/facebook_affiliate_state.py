import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


<<<<<<< Updated upstream
=======
DAILY_POST_LIMIT = 3
>>>>>>> Stashed changes


class AffiliateState:
    def __init__(self, path: Path, page_id: str, *, sync=None):
        self.path = path
        self.sync = sync
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["page_id"] != page_id:
                raise ValueError("File lịch sử thuộc Facebook Page khác")
            self.entries = data["entries"]
        else:
            self.entries = {}
        self.page_id = page_id


    def slots(self, day: str) -> int:
        used = sum(entry["day"] == day for entry in self.entries.values())
<<<<<<< Updated upstream
        return max(0, 3 - used)

=======
        return max(0, DAILY_POST_LIMIT - used)
>>>>>>> Stashed changes

    def record(self, item_id: str, day: str, status: str, post_id: str = "") -> None:
        self.entries[item_id] = {"day": day, "status": status, "post_id": post_id}
        self._save()

    def release(self, item_id: str) -> None:
        del self.entries[item_id]
        self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as file:
            pending = Path(file.name)
            try:
                json.dump({"page_id": self.page_id, "entries": self.entries}, file, ensure_ascii=False, indent=2)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
                os.replace(pending, self.path)
            finally:
                pending.unlink(missing_ok=True)
        if self.sync is not None:
            self.sync(self.path)
