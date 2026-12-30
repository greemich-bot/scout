
import socket
import json
from time import perf_counter

from src.network.protocol import send_message, receive_message


class Client:
    def __init__(self, host="chloe.local", port=5000, timeout=10):
        self.host = host
        self.port = port
        self.timeout = timeout

    def send(self, metadata, image=b""):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
            client.settimeout(self.timeout)

            start = perf_counter()
            client.connect((self.host, self.port))
            connection_ms = (perf_counter() - start) * 1000

            start = perf_counter()

            send_message(client, metadata, image)
            response, _ = receive_message(client)

            transfer_ms = (perf_counter() - start) * 1000

            return {
                "response": response,
                "connection_ms": round(connection_ms, 2),
                "transfer_ms": round(transfer_ms, 2)
            }
