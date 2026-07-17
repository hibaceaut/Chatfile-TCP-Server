import socket

HOST = '127.0.0.1'
PORT = 5000

def main():
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    server_socket.bind((HOST, PORT))
    server_socket.listen(1)

    print(f"Server is listening on {HOST}:{PORT}")

    conn, addr = server_socket.accept()
    print(f"Connected by {addr}")

    data = conn.recv(1024)
    if data:
        message = data.decode('utf-8')
        print(f"Received from client: {message}")

        reply = "Hello client, connection successful"
        conn.sendall(reply.encode('utf-8'))

    conn.close()
    server_socket.close()
    print("Server closed.")

if __name__ == "__main__":
    main()
    