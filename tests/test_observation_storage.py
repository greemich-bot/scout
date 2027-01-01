
import unittest
import sqlite3
import hashlib
import json

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from uuid import uuid4
from unittest.mock import patch


from src.storage.database import Database
from src.storage.observations import ObservationStorage



class TestObservationStorage(unittest.TestCase):

    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.root = Path(self.temp_dir.name)

        self.database = Database(
            self.root / "test.db"
        )

        self.storage = ObservationStorage(
            self.database
        )

        self.metadata = {
            "protocol_version": 1,
            "message_type": "observation",
            "observation_id": str(uuid4()),
            "device_id": "scout-001",
            "growing_area_id": "area-001",
            "sensors": {
                "temperature_c": 24.5,
                "humidity_pct": 50.0
            }
        }

    def get_row(self, observation_id):
        with closing(
            sqlite3.connect(self.database.path)
        ) as connection:

            connection.row_factory = sqlite3.Row

            return connection.execute("""
                SELECT *
                FROM observations
                WHERE observation_id = ?
            """, (observation_id,)).fetchone()

    def create_image(self):
        image = b"test image data"

        image_path = self.root / "test.jpg"
        image_path.write_bytes(image)

        self.metadata["image"] = {
            "filename": image_path.name,
            "format": "jpeg",
            "size_bytes": len(image),
            "sha256": hashlib.sha256(image).hexdigest()
        }

        return image_path

    def count_observations(self):
        with closing(
            sqlite3.connect(self.database.path)
        ) as connection:

            return connection.execute("""
                SELECT COUNT(*)
                FROM observations
            """).fetchone()[0]

    def test_sensor_only_observation(self):
        observation_id = self.storage.save(
            self.metadata
        )

        row = self.get_row(observation_id)

        self.assertIsNotNone(row)
        self.assertEqual(
            observation_id,
            self.metadata["observation_id"]
        )
        self.assertEqual(
            json.loads(row["metadata_json"]),
            self.metadata
        )
        self.assertIsNone(row["image_path"])
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["attempts"], 0)

    def test_observation_with_image(self):
        image = b"test image data"

        image_path = self.root / "test.jpg"
        image_path.write_bytes(image)

        self.metadata["image"] = {
            "filename": image_path.name,
            "format": "jpeg",
            "size_bytes": len(image),
            "sha256": hashlib.sha256(image).hexdigest()
        }

        observation_id = self.storage.save(
            self.metadata,
            image_path
        )

        row = self.get_row(observation_id)

        self.assertIsNotNone(row)
        self.assertEqual(
            observation_id,
            self.metadata["observation_id"]
        )
        self.assertEqual(
            json.loads(row["metadata_json"]),
            self.metadata
        )
        self.assertEqual(
            row["image_path"],
            str(image_path.resolve())
        )
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["attempts"], 0)

        self.assertTrue(image_path.is_file())
        self.assertEqual(
            image_path.read_bytes(),
            image
        )
    
    def test_missing_image_file(self):
        image_path = self.create_image()
        image_path.unlink()

        with self.assertRaises(FileNotFoundError):
            self.storage.save(
                self.metadata,
                image_path
            )

        self.assertEqual(self.count_observations(), 0)

    def test_missing_image_path(self):
        self.create_image()

        with self.assertRaisesRegex(
            ValueError, "Missing image path"
        ):
            self.storage.save(self.metadata)

        self.assertEqual(self.count_observations(), 0)

    def test_missing_image_metadata(self):
        image_path = self.create_image()
        del self.metadata["image"]

        with self.assertRaisesRegex(
            ValueError, "Missing or invalid image metadata"
        ):
            self.storage.save(
                self.metadata,
                image_path
            )

        self.assertEqual(self.count_observations(), 0)


    def test_unsupported_image_format(self):
        image_path = self.create_image()
        self.metadata["image"]["format"] = "png"

        with self.assertRaisesRegex(
            ValueError, "Unsupported image format"
        ):
            self.storage.save(
                self.metadata,
                image_path
            )

        self.assertEqual(self.count_observations(), 0)

    def test_incorrect_image_size(self):
        image_path = self.create_image()
        self.metadata["image"]["size_bytes"] += 1

        with self.assertRaisesRegex(
            ValueError, "Image size mismatch"
        ):
            self.storage.save(
                self.metadata,
                image_path
            )

        self.assertEqual(self.count_observations(), 0)

    def test_incorrect_image_hash(self):
        image_path = self.create_image()
        self.metadata["image"]["sha256"] = "0" * 64

        with self.assertRaisesRegex(
            ValueError, "Image hash mismatch"
        ):
            self.storage.save(
                self.metadata,
                image_path
            )

        self.assertEqual(self.count_observations(), 0)


    def test_duplicate_observation_id(self):
        image_path = self.create_image()
        original_image = image_path.read_bytes()

        observation_id = self.storage.save(
            self.metadata,
            image_path
        )

        original_row = dict(
            self.get_row(observation_id)
        )

        self.metadata["sensors"]["temperature_c"] = 99.0

        with self.assertRaises(sqlite3.IntegrityError):
            self.storage.save(
                self.metadata,
                image_path
            )

        current_row = dict(
            self.get_row(observation_id)
        )

        self.assertEqual(self.count_observations(), 1)
        self.assertEqual(current_row, original_row)
        self.assertEqual(
            image_path.read_bytes(),
            original_image
        )

    def test_database_write_failure(self):
        image_path = self.create_image()
        original_image = image_path.read_bytes()

        with patch.object(
            self.database,
            "save_observation",
            side_effect=sqlite3.OperationalError(
                "Simulated database write failure"
            )
        ):
            with self.assertRaises(
                sqlite3.OperationalError
            ):
                self.storage.save(
                    self.metadata,
                    image_path
                )

        self.assertEqual(self.count_observations(), 0)
        self.assertTrue(image_path.is_file())
        self.assertEqual(
            image_path.read_bytes(),
            original_image
        )



if __name__ == "__main__":
    unittest.main()
