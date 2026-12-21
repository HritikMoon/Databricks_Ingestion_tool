import sys, os, traceback
from pathlib import Path
from threading import Lock
from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QPushButton, QComboBox, QFileDialog, QPlainTextEdit,
    QMessageBox, QProgressBar
)
from .authentication import create_client
from .ingestion import StateStore, batch_upload, FolderMonitor

APP_DIR = Path.home() / ".databricks_local_volume_connector"
APP_DIR.mkdir(exist_ok=True)

class LogBridge(QWidget):
    message = Signal(str)

class Worker(QThread):
    finished_result = Signal(object)
    failed = Signal(str)
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
    def run(self):
        try:
            self.finished_result.emit(self.fn())
        except Exception as e:
            self.failed.emit(str(e))

class ConnectorWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Databricks Local Volume Connector")
        self.resize(780, 720)
        self.client = None
        self.state = StateStore(APP_DIR)
        self.monitor = None
        self.worker = None
        self._active_connect_attempt = 0
        self._connect_timeout_seconds = 60
        self._connect_workers = []
        self._connect_timer = QTimer(self)
        self._connect_timer.setSingleShot(True)
        self._connect_timer.timeout.connect(self.connection_timed_out)
        self.log_bridge = LogBridge()
        self.log_bridge.message.connect(self.append_log)
        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout(self)
        conn_box = QGroupBox("Databricks connection")
        form = QFormLayout(conn_box)

        self.host = QLineEdit()
        self.host.setPlaceholderText("https://your-workspace.cloud.databricks.com")
        form.addRow("Workspace URL", self.host)

        self.auth = QComboBox()
        self.auth.addItems(["OAuth", "Service Principal", "Personal Access Token"])
        form.addRow("Authentication", self.auth)

        self.client_id = QLineEdit()
        self.client_secret = QLineEdit()
        self.client_secret.setEchoMode(QLineEdit.Password)
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.Password)
        self.id_row_label = QLabel("Client ID")
        self.secret_row_label = QLabel("Client Secret")
        self.token_row_label = QLabel("Personal Access token")
        form.addRow(self.id_row_label, self.client_id)
        form.addRow(self.secret_row_label, self.client_secret)
        form.addRow(self.token_row_label, self.token)

        self.auth.currentTextChanged.connect(self.update_auth_fields)
        self.update_auth_fields(self.auth.currentText())

        self.connect_btn = QPushButton("Connect")
        self.connect_btn.setStyleSheet("QPushButton { background-color: #2563eb; color: white; font-weight: bold; padding: 6px; }")
        self.connect_btn.clicked.connect(self.connect_databricks)
        form.addRow(self.connect_btn)
        main.addWidget(conn_box)

        source_box = QGroupBox("Ingestion configuration")
        source_form = QFormLayout(source_box)
        source_row = QHBoxLayout()
        self.source = QLineEdit()
        self.source.setPlaceholderText("Local folder to monitor or upload")
        browse = QPushButton("Browse")
        browse.clicked.connect(self.browse_folder)
        source_row.addWidget(self.source, 1)
        source_row.addWidget(browse)
        source_form.addRow("Source folder", source_row)

        self.destination = QLineEdit()
        self.destination.setPlaceholderText("/Volumes/catalog/schema/volume/path")
        source_form.addRow("Destination Volume path", self.destination)

        self.extensions = QLineEdit(".csv,.json,.parquet")
        source_form.addRow("File extensions", self.extensions)
        main.addWidget(source_box)

        actions = QHBoxLayout()
        self.batch_btn = QPushButton("Upload Existing Files")
        self.batch_btn.clicked.connect(self.start_batch)
        self.monitor_btn = QPushButton("Start Monitoring")
        self.monitor_btn.setStyleSheet("QPushButton { background-color: #16a34a; color: white; font-weight: bold; padding: 6px; }")
        self.monitor_btn.clicked.connect(self.toggle_monitor)
        self.batch_btn.setEnabled(False)
        self.monitor_btn.setEnabled(False)
        self.batch_completed = False
        actions.addWidget(self.batch_btn)
        actions.addWidget(self.monitor_btn)
        main.addLayout(actions)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        main.addWidget(self.progress)

        log_box = QGroupBox("Activity")
        log_layout = QVBoxLayout(log_box)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        log_layout.addWidget(self.log_view)
        main.addWidget(log_box, 1)

        note = QLabel("Files are uploaded with overwrite enabled. Unchanged files are skipped by SHA-256 checksum.")
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        main.addWidget(note)

    def update_auth_fields(self, value):
        oauth = value == "OAuth"
        sp = value == "Service Principal"
        pat = value == "Personal Access Token"
        self.id_row_label.setVisible(sp)
        self.client_id.setVisible(sp)
        self.secret_row_label.setVisible(sp)
        self.client_secret.setVisible(sp)
        self.token_row_label.setVisible(pat)
        self.token.setVisible(pat)

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select local source folder")
        if folder:
            self.source.setText(folder)

    def append_log(self, message):
        from datetime import datetime
        self.log_view.appendPlainText(f"[{datetime.now():%H:%M:%S}] {message}")

    def log(self, message):
        self.log_bridge.message.emit(message)

    def connect_databricks(self):
        host = self.host.text().strip()
        auth_type = self.auth.currentText()
        cid, secret, token = self.client_id.text(), self.client_secret.text(), self.token.text()
        self._active_connect_attempt += 1
        attempt_id = self._active_connect_attempt
        self.connect_btn.setEnabled(False)
        self.connect_btn.setText("Connecting...")
        self.progress.show()
        self._connect_timer.start(self._connect_timeout_seconds * 1000)
        def connect():
            client = create_client(host, auth_type, cid, secret, token)
            return client
        worker = Worker(connect)
        self.worker = worker
        self._connect_workers.append(worker)  # Keep timed-out workers alive until their thread exits.
        worker.finished_result.connect(lambda client, aid=attempt_id: self.connected(client, aid))
        worker.failed.connect(lambda message, aid=attempt_id: self.connection_failed(message, aid))
        worker.finished.connect(lambda w=worker: self._cleanup_connect_worker(w))
        worker.start()

    def _cleanup_connect_worker(self, worker):
        if worker in self._connect_workers:
            self._connect_workers.remove(worker)

    def connection_timed_out(self):
        # The SDK/browser authentication call is synchronous and may continue in its
        # worker thread. Ignore any late result from this attempt, but restore UI.
        self._active_connect_attempt += 1
        self.connect_btn.setText("Connect")
        self.connect_btn.setStyleSheet("QPushButton { background-color: #2563eb; color: white; font-weight: bold; padding: 6px; }")
        self.connect_btn.setEnabled(True)
        self.progress.hide()
        message = f"Connection attempt timed out after {self._connect_timeout_seconds} seconds. Check the workspace URL, network, and authentication browser, then try again."
        self.log(message)
        QMessageBox.warning(self, "Connection timeout", message)

    def connected(self, client, attempt_id=None):
        if attempt_id is not None and attempt_id != self._active_connect_attempt:
            return  # Ignore a result from an older/timed-out attempt.
        self._connect_timer.stop()
        self.client = client
        self.connect_btn.setText("Connected")
        self.connect_btn.setStyleSheet("QPushButton { background-color: #16a34a; color: white; font-weight: bold; padding: 6px; }")
        self.connect_btn.setEnabled(False)
        self.progress.hide()
        self.batch_btn.setEnabled(not self.batch_completed)
        self.monitor_btn.setEnabled(True)
        self.client_secret.clear()
        self.token.clear()
        self.log("Databricks connection successful. Authenticated.")
        QMessageBox.information(self, "Connected", "Databricks connection successful.")

    def connection_failed(self, message, attempt_id=None):
        if attempt_id is not None and attempt_id != self._active_connect_attempt:
            return  # Ignore a result from an older/timed-out attempt.
        self._connect_timer.stop()
        self.connect_btn.setText("Connect")
        self.connect_btn.setStyleSheet("QPushButton { background-color: #2563eb; color: white; font-weight: bold; padding: 6px; }")
        self.connect_btn.setEnabled(True)
        self.progress.hide()
        self.log(f"Connection error: {message}")
        QMessageBox.critical(self, "Connection failed", message)

    def validate_inputs(self):
        if not self.client:
            QMessageBox.warning(self, "Not connected", "Connect to Databricks first.")
            return False
        if not self.source.text().strip() or not Path(self.source.text()).is_dir():
            QMessageBox.warning(self, "Source folder", "Choose a valid local source folder.")
            return False
        dest = self.destination.text().strip()
        if not dest.startswith("/Volumes/"):
            QMessageBox.warning(self, "Destination", "Destination must be a Unity Catalog Volume path beginning /Volumes/. ")
            return False
        exts = {x.strip().lower() for x in self.extensions.text().split(",") if x.strip()}
        if not exts or any(not x.startswith(".") for x in exts):
            QMessageBox.warning(self, "Extensions", "Enter extensions such as .csv,.json,.parquet")
            return False
        return True

    def start_batch(self):
        if not self.validate_inputs():
            return
        source, dest = Path(self.source.text()), self.destination.text().strip()
        exts = {x.strip().lower() for x in self.extensions.text().split(",") if x.strip()}
        self.batch_btn.setEnabled(False)
        self.progress.show()
        self.worker = Worker(lambda: batch_upload(self.client, self.state, source, dest, exts, self.log))
        self.worker.finished_result.connect(self.batch_finished)
        self.worker.failed.connect(self.batch_failed)
        self.worker.start()

    def batch_finished(self, result):
        self.progress.hide()
        uploaded, skipped, failed = result
        if failed == 0:
            self.batch_completed = True
            self.batch_btn.setEnabled(False)
            self.batch_btn.setText("Upload Existing Files — Completed")
        else:
            self.batch_btn.setEnabled(True)
        self.log("Batch upload finished.")

    def batch_failed(self, message):
        self.progress.hide()
        self.batch_btn.setEnabled(True)
        self.log(f"Batch error: {message}")
        QMessageBox.critical(self, "Batch upload failed", message)

    def toggle_monitor(self):
        if self.monitor:
            self.monitor.stop()
            self.monitor = None
            self.monitor_btn.setText("Start Monitoring")
            self.monitor_btn.setStyleSheet("QPushButton { background-color: #16a34a; color: white; font-weight: bold; padding: 6px; }")
            self.log("Monitoring stopped.")
            return
        if not self.validate_inputs():
            return
        source, dest = Path(self.source.text()), self.destination.text().strip()
        exts = {x.strip().lower() for x in self.extensions.text().split(",") if x.strip()}
        self.monitor = FolderMonitor(self.client, self.state, source, dest, exts, self.log)
        try:
            self.monitor.start(recursive=False)
            self.monitor_btn.setText("Stop Monitoring")
            self.monitor_btn.setStyleSheet("QPushButton { background-color: #dc2626; color: white; font-weight: bold; padding: 6px; }")
        except Exception as e:
            self.monitor = None
            self.monitor_btn.setText("Start Monitoring")
            self.monitor_btn.setStyleSheet("QPushButton { background-color: #16a34a; color: white; font-weight: bold; padding: 6px; }")
            QMessageBox.critical(self, "Monitor error", str(e))

    def closeEvent(self, event):
        if self.monitor:
            self.monitor.stop()
        event.accept()

def main():
    app = QApplication(sys.argv)
    window = ConnectorWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
