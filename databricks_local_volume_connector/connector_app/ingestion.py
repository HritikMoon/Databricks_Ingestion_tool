import hashlib
import sqlite3
from pathlib import Path
from threading import Lock
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

def file_checksum(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

class StateStore:
    def __init__(self, app_dir):
        self.db_path = Path(app_dir) / "connector_state.db"
        self.lock = Lock()
        with sqlite3.connect(self.db_path) as c:
            c.execute("""CREATE TABLE IF NOT EXISTS files (
                source_path TEXT PRIMARY KEY, checksum TEXT NOT NULL,
                destination TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
            c.commit()

    def previous(self, source):
        with self.lock, sqlite3.connect(self.db_path) as c:
            r = c.execute("SELECT checksum FROM files WHERE source_path=?", (str(source),)).fetchone()
        return r[0] if r else None

    def save(self, source, checksum, destination):
        with self.lock, sqlite3.connect(self.db_path) as c:
            c.execute("""INSERT INTO files(source_path,checksum,destination,updated_at)
                VALUES(?,?,?,CURRENT_TIMESTAMP)
                ON CONFLICT(source_path) DO UPDATE SET checksum=excluded.checksum,
                destination=excluded.destination, updated_at=CURRENT_TIMESTAMP""",
                (str(source), checksum, destination))
            c.commit()

def upload_one(client, state, path, destination_root, extensions, log):
    path = Path(path)
    if not path.is_file() or path.suffix.lower() not in extensions:
        return "ignored"
    digest = file_checksum(path)
    previous = state.previous(str(path.resolve()))
    if digest == previous:
        log(f"UNCHANGED: {path.name} — skipped")
        return "skipped"
    destination = f"{destination_root.rstrip('/')}/{path.name}"
    log(f"Uploading: {path.name}")
    with path.open("rb") as f:
        client.files.upload(destination, contents=f, overwrite=True)
    state.save(str(path.resolve()), digest, destination)
    log(f"Uploaded: {path.name} → {destination}")
    return "uploaded"

def batch_upload(client, state, folder, destination, extensions, log):
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError(f"Source folder not found: {folder}")
    uploaded = skipped = failed = 0
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.suffix.lower() not in extensions:
            continue
        try:
            result = upload_one(client, state, p, destination, extensions, log)
            uploaded += result == "uploaded"
            skipped += result == "skipped"
        except Exception as e:
            failed += 1
            log(f"FAILED {p.name}: {e}")
    log(f"Batch complete | uploaded={uploaded}, unchanged={skipped}, failed={failed}")
    return uploaded, skipped, failed

class _Handler(FileSystemEventHandler):
    def __init__(self, callback):
        self.callback = callback
    def on_created(self, event):
        if not event.is_directory:
            self.callback(Path(event.src_path))
    def on_modified(self, event):
        if not event.is_directory:
            self.callback(Path(event.src_path))

class FolderMonitor:
    def __init__(self, client, state, folder, destination, extensions, log):
        self.client, self.state = client, state
        self.folder, self.destination = Path(folder), destination
        self.extensions, self.log = extensions, log
        self.observer = None
        self.lock = Lock()

    def process(self, path):
        with self.lock:
            try:
                upload_one(self.client, self.state, path, self.destination, self.extensions, self.log)
            except Exception as e:
                self.log(f"Monitor upload failed ({Path(path).name}): {e}")

    def start(self, recursive=False):
        if not self.folder.is_dir():
            raise ValueError(f"Source folder not found: {self.folder}")
        if self.observer and self.observer.is_alive():
            return
        self.observer = Observer()
        self.observer.schedule(_Handler(self.process), str(self.folder), recursive=recursive)
        self.observer.start()
        self.log(f"Monitoring started: {self.folder}")

    def stop(self):
        if self.observer:
            self.observer.stop()
            self.observer.join(timeout=5)
            self.observer = None
            self.log("Monitoring stopped.")
