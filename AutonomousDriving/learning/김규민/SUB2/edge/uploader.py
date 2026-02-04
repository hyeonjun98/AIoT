import os
import time
import queue
import threading
import requests


class UploadWorker:
    def __init__(self, server_url: str, device_id: str):
        self.server_url = server_url
        self.device_id = device_id
        self.q = queue.Queue()
        self.stop_flag = False
        self.t = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.t.start()

    def enqueue(self, filepath: str, meta: dict):
        self.q.put((filepath, meta))

    def _run(self):
        while not self.stop_flag:
            try:
                filepath, meta = self.q.get(timeout=0.5)
            except queue.Empty:
                continue

            if not os.path.exists(filepath):
                self.q.task_done()
                continue

            ok = False
            for _ in range(10):
                try:
                    with open(filepath, "rb") as f:
                        files = {"file": (os.path.basename(filepath), f, "video/mp4")}
                        data = {"device_id": self.device_id, **meta}
                        r = requests.post(
                            self.server_url, files=files, data=data, timeout=20
                        )
                    if r.status_code == 200:
                        ok = True
                        break
                except Exception:
                    pass
                time.sleep(2)

            if ok:
                try:
                    os.remove(filepath)
                except Exception:
                    pass

            self.q.task_done()

    def stop(self):
        self.stop_flag = True
