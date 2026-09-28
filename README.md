# Parallel-and-Distributed-Computing

## Lab 3: Run the multithreaded server and client

The server and client are in separate folders. Start the server first in one
terminal, then run the client in a second terminal.

### Terminal 1: Start the server

From the project directory, run:

```powershell
cd "Lab 3\activity 1"
python server.py
```

The server listens on `127.0.0.1:5000`. It should print:

```text
Server is running...
Waiting for clients...
```

Leave this terminal open while using the client.

### Terminal 2: Run the client

Open a second terminal in the project directory and run:

```powershell
cd "Lab 3\activity2"
python client.py
```

The client should print:

```text
Server: Hello from the multithreaded server!
```

The server terminal will also report that it served the client and received
`Hello Server!`.

### Troubleshooting `WinError 10061`

The client connects to `127.0.0.1` on port `5000`. This error means it could
not find a server listening at that address and port. Make sure you started
`Lab 3\activity 1\server.py` first and that its terminal is still running,
then run the client again. The server is in `activity 1`, not `activity2`.