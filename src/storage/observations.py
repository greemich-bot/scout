
import hashlib

from pathlib import Path


class ObservationStorage:

    def __init__(self, database):
        self.database = database

    def save(self, metadata, image_path=None):

        if image_path is not None:
            image_path = Path(image_path).resolve()

            self.validate_image(metadata, image_path)

        elif "image" in metadata:
            raise ValueError("Missing image path")

        return self.database.save_observation(
            metadata,
            image_path
        )

    @staticmethod
    def validate_image(metadata, image_path):

        if not image_path.is_file():
            raise FileNotFoundError(
                f"Image not found: {image_path}"
            )

        image_metadata = metadata.get("image")

        if not isinstance(image_metadata, dict):
            raise ValueError("Missing or invalid image metadata")

        if image_metadata.get("format") != "jpeg":
            raise ValueError("Unsupported image format")

        image = image_path.read_bytes()

        if image_metadata.get("size_bytes") != len(image):
            raise ValueError("Image size mismatch")

        actual_hash = hashlib.sha256(image).hexdigest()

        if image_metadata.get("sha256") != actual_hash:
            raise ValueError("Image hash mismatch")
