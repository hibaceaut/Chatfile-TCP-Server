import socket

HOST = '127.0.0.1'
PORT = 5000

def main():
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    client_socket.connect((HOST, PORT))
    print(f"Connected to server at {HOST}:{PORT}")

    message = "Hello server"
    client_socket.sendall(message.encode('utf-8'))
    print(f"Sent to server: {message}")

    data = client_socket.recv(1024)
    if data:
        reply = data.decode('utf-8')
        print(f"Received from server: {reply}")

    client_socket.close()
    print("Client closed.")

if __name__ == "__main__":
    main()
