
from src.camera.capture import Camera


def main():
    with Camera() as camera:
        result = camera.capture()

        print(f"Image: {result['path']}")
        print(f"Timestamp: {result['timestamp']}")
        print(f"Size: {result['size_bytes'] / 1024:.2f} KB")
        print(f"Capture time: {result['capture_ms']:.2f} ms")


if __name__ == "__main__":
    main()
