
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter, sleep

from picamera2 import Picamera2
from libcamera import controls


class Camera:
    def __init__(
        self,
        resolution=(2304, 1296),
        quality=90,
        output_dir="data/images"
    ):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.camera = Picamera2()

        try:
            config = self.camera.create_still_configuration(
                main={"size": resolution},
                buffer_count=1
            )

            self.camera.configure(config)
            self.camera.options["quality"] = quality

            self.camera.set_controls({
                "AfMode": controls.AfModeEnum.Continuous
            })

            self.camera.start()
            sleep(2)

        except Exception:
            self.camera.close()
            raise

    def capture(self):
        timestamp = datetime.now(timezone.utc).strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        path = self.output_dir / f"{timestamp}.jpg"

        start = perf_counter()
        self.camera.capture_file(str(path))
        elapsed = (perf_counter() - start) * 1000

        return {
            "path": str(path),
            "timestamp": timestamp,
            "size_bytes": path.stat().st_size,
            "capture_ms": elapsed
        }

    def close(self):
        self.camera.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
