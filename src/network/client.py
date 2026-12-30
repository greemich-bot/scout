
import socket
from time import perf_counter


HOST = "chloe.local"
PORT = 5000


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.settimeout(5)

        start = perf_counter()

        client.connect((HOST, PORT))

        connection_ms = (perf_counter() - start) * 1000

        print(f"Connected to {HOST}:{PORT}")
        print(f"Connection time: {connection_ms:.2f} ms")

        message = "Hello Chloe, this is Scout!"

        start = perf_counter()

        client.sendall(message.encode("utf-8"))

        response = client.recv(1024)

        elapsed = (perf_counter() - start) * 1000

        print(f"Sent: {message}")
        print(f"Received: {response.decode('utf-8')}")
        print(f"Request-response time: {elapsed:.2f} ms")


if __name__ == "__main__":
    main()
