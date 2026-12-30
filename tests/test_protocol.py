
import socket
import unittest

from src.network.protocol import send_message, receive_message


class TestProtocol(unittest.TestCase):

    def test_metadata_only(self):
        metadata = {
            "device_id": "scout-001",
            "temperature_c": 24.5
        }

        sender, receiver = socket.socketpair()

        with sender, receiver:
            sender.settimeout(2)
            receiver.settimeout(2)

            send_message(sender, metadata)

            received_metadata, received_image = receive_message(
                receiver
            )

            self.assertEqual(received_metadata, metadata)
            self.assertEqual(received_image, b"")

    def test_metadata_and_binary(self):
        metadata = {"device_id": "scout-001"}
        image = bytes(range(256))

        sender, receiver = socket.socketpair()

        with sender, receiver:
            sender.settimeout(2)
            receiver.settimeout(2)

            send_message(sender, metadata, image)

            received_metadata, received_image = receive_message(
                receiver
            )

            self.assertEqual(received_metadata, metadata)
            self.assertEqual(received_image, image)


if __name__ == "__main__":
    unittest.main()
