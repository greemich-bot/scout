
import hashlib

from pathlib import Path

from src.storage.exceptions import ObservationStateError
from src.network.exceptions import (
    ProtocolError,
    ObservationRejectedError,
    PayloadError
)

class DeliveryManager:

    def __init__(self, database, client):
        self.database = database
        self.client = client

    @staticmethod
    def load_payload(observation):
        """ load the payload from the observation"""
        metadata = observation["metadata"]
        image_path = observation["image_path"]

        if image_path is None:
            if "image" in metadata:
                raise ValueError("Missing image path")

            return metadata, b""

        image = Path(image_path).read_bytes()

        image_metadata = metadata.get("image")

        if not isinstance(image_metadata, dict):
            raise ValueError("Missing or invalid image metadata")

        if image_metadata.get("format") != "jpeg":
            raise ValueError("Unsupported image format")

        if not image:
            raise ValueError("Empty image payload")

        if image_metadata.get("size_bytes") != len(image):
            raise ValueError("Image size mismatch")

        actual_hash = hashlib.sha256(image).hexdigest()

        if image_metadata.get("sha256") != actual_hash:
            raise ValueError("Image hash mismatch")

        return metadata, image

    
    
    def deliver_observation(self, observation_id):
        """ deliver the observation with the given ID """
        observation = self.database.get_observation(
            observation_id
        )

        if observation is None:
            raise ObservationStateError(
                "Observation does not exist"
            )

        if observation["status"] != "pending":
            raise ObservationStateError(
                "Observation is not pending"
            )

        try:
            metadata, image = self.load_payload(observation)

        except (OSError, ValueError) as error:
            self.database.record_failure(
                observation_id, error
            )

            raise PayloadError(str(error)) from error

        self.database.record_attempt(observation_id)

        try:
            result = self.client.send(metadata, image)

        except ObservationRejectedError as error:
            self.database.mark_rejected(
                observation_id, error
            )
            raise

        except (OSError, ProtocolError) as error:
            self.database.record_failure(
                observation_id, error
            )
            raise

        self.database.mark_delivered(observation_id)

        return result
    

    def process_pending(self, limit=100):
        observations = self.database.get_pending_observations(
            limit=limit
        )

        summary = {
            "selected": len(observations),
            "processed": 0,
            "delivered": 0,
            "rejected": 0,
            "failed": 0,
            "stopped_early": False,
            "stop_reason": None
        }

        for observation in observations:
            observation_id = observation["observation_id"]

            summary["processed"] += 1

            try:
                self.deliver_observation(observation_id)

            except ObservationRejectedError:
                summary["rejected"] += 1

            except PayloadError:
                summary["failed"] += 1

            except (OSError, ProtocolError) as error:
                summary["failed"] += 1
                summary["stopped_early"] = True
                summary["stop_reason"] = str(error)
                break

            else:
                summary["delivered"] += 1

        return summary



