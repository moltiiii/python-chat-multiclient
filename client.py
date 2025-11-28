import socket
import threading

def receive_messages(sock):
    """Thread che riceve e stampa messaggi dal server."""
    while True:
        try:
            msg = sock.recv(1024).decode()
            if not msg:
                print("Connessione chiusa dal server.")
                break
            print(msg.rstrip())
        except:
            print("Disconnesso dal server.")
            break


def main():
    print("=== CLIENT CHAT MULTI-CLIENT ===")
    host = input("Indirizzo server (es. 127.0.0.1): ").strip()
    port = input("Porta (es. 4000): ").strip()

    try:
        port = int(port)
    except:
        print("Porta non valida.")
        return

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    try:
        sock.connect((host, port))
        print("Connesso al server!")
    except:
        print("Impossibile connettersi al server.")
        return

    # Thread ricezione messaggi
    threading.Thread(target=receive_messages, args=(sock,), daemon=True).start()

    # Loop invio messaggi
    while True:
        try:
            msg = input()
            if msg.lower() == "exit":
                sock.sendall(b"EXIT")
                break
            sock.sendall(msg.encode("utf-8"))
        except KeyboardInterrupt:
            break
        except:
            break

    sock.close()
    print("Connessione chiusa.")


if __name__ == "__main__":
    main()
