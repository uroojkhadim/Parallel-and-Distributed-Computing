import socket


def main():
    # Create socket
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # Connect to server
    client_socket.connect(("127.0.0.1", 5000))

    # Receive message from server
    message = client_socket.recv(1024).decode()
    print("Server:", message)

    # Send message to server
    client_socket.send("Hello Server!".encode())

    # Close connection
    client_socket.close()


if __name__ == "__main__":
    main()