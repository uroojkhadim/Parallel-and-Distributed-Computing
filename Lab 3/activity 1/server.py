import socket
import threading


# Function to handle each client
def handle_client(client_socket, client_address):
    print(f"Client with port number {client_address[1]} is served by "
          f"{threading.current_thread().name}")

    # Send message to client
    message = "Hello from the multithreaded server!"
    client_socket.send(message.encode())

    # Receive message from client
    data = client_socket.recv(1024).decode()
    print(f"Message from client {client_address[1]}: {data}")

    # Close connection
    client_socket.close()


def main():
    # Create socket
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # Bind server to localhost and port
    server_socket.bind(("127.0.0.1", 5000))

    # Listen for incoming connections
    server_socket.listen(5)

    print("Server is running...")
    print("Waiting for clients...")

    while True:
        # Accept client connection
        client_socket, client_address = server_socket.accept()

        # Create a new thread for every client
        client_thread = threading.Thread(
            target=handle_client,
            args=(client_socket, client_address)
        )

        # Start the thread
        client_thread.start()


if __name__ == "__main__":
    main()