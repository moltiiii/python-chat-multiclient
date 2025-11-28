import socket
import threading

# clients: socket -> {"nickname": str, "channel": str or None}
clients = {}

# channels: name -> {
#     "members": [sockets in ordine di ingresso],
#     "admin": socket,
#     "banned": set(nickname)
# }
channels = {}

lock = threading.Lock()


# ----------------------------------------------------------
# UTILITY
# ----------------------------------------------------------
def send(sock, msg):
    """Invia un messaggio a un singolo client."""
    try:
        sock.sendall((msg + "\n").encode("utf-8"))
    except:
        pass


def broadcast(channel, msg, exclude=None):
    """Invia un messaggio a tutti gli utenti di un canale."""
    for s in channels[channel]["members"]:
        if s != exclude:
            send(s, msg)


def find_socket(nickname):
    nickname = nickname.lower()
    for s, info in clients.items():
        if info["nickname"].lower() == nickname:
            return s
    return None


# ----------------------------------------------------------
# GESTIONE CANALI
# ----------------------------------------------------------
def join_channel(sock, new_channel):
    nick = clients[sock]["nickname"]
    old_channel = clients[sock]["channel"]

    # -------------------------- uscita dal vecchio canale
    if old_channel in channels:
        if sock in channels[old_channel]["members"]:
            channels[old_channel]["members"].remove(sock)
            broadcast(old_channel, f"{nick} ha lasciato il canale.")

            # Se era admin → riassegna o elimina canale
            if channels[old_channel]["admin"] == sock:
                if channels[old_channel]["members"]:
                    new_admin = channels[old_channel]["members"][0]
                    channels[old_channel]["admin"] = new_admin
                    send(new_admin, "Ora sei l'amministratore del canale.")
                else:
                    del channels[old_channel]

    # -------------------------- creazione nuovo canale
    if new_channel not in channels:
        channels[new_channel] = {
            "members": [],
            "admin": sock,
            "banned": set()
        }
        send(sock, f"Canale '{new_channel}' creato.")

    # -------------------------- ingresso nel nuovo canale
    channels[new_channel]["members"].append(sock)
    clients[sock]["channel"] = new_channel

    send(sock, f"Sei entrato nel canale '{new_channel}'.")
    broadcast(new_channel, f"{nick} è entrato nel canale.", exclude=sock)


# ----------------------------------------------------------
# GESTIONE CLIENT
# ----------------------------------------------------------
def handle_client(sock, addr):
    # -------------------------------- Nickname
    while True:
        send(sock, "Scegli un nickname (senza spazi):")
        nick = sock.recv(1024).decode().strip()

        if not nick or " " in nick:
            send(sock, "Nickname non valido.")
            continue

        with lock:
            if nick.lower() in [c["nickname"].lower() for c in clients.values()]:
                send(sock, "Nickname già in uso.")
                continue

            clients[sock] = {"nickname": nick, "channel": None}
            break

    send(sock, f"Benvenuto {nick}! Usa JOIN <canale> per entrare.")
    print(f"[CONNESSO] {nick} da {addr}")

    # -------------------------------- Loop messaggi
    while True:
        try:
            data = sock.recv(1024)
            if not data:
                break
            msg = data.decode().strip()
            if not msg:
                continue

            upper = msg.upper()
            nick = clients[sock]["nickname"]
            chan = clients[sock]["channel"]

            # ------------------------------------------------------
            # COMANDI
            # ------------------------------------------------------

            if upper == "EXIT":
                break

            if upper == "HELP":
                send(sock,
                     "COMANDI DISPONIBILI:\n"
                     "JOIN <canale> - entra in un canale\n"
                     "CHANNELS - lista canali\n"
                     "MYCHANNEL - tuo canale corrente\n"
                     "USERS - lista utenti\n"
                     "BAN <nick> - (admin) banna utente\n"
                     "UNBAN <nick> - (admin) sbanna utente\n"
                     "BANLIST - utenti bannati nel tuo canale\n"
                     "/w <nick> <msg> - messaggio privato\n"
                     "EXIT - disconnetti")
                continue

            if upper == "CHANNELS":
                if channels:
                    send(sock, "Canali: " + ", ".join(channels.keys()))
                else:
                    send(sock, "Nessun canale disponibile.")
                continue

            if upper == "MYCHANNEL":
                send(sock, f"Sei in: {chan}" if chan else "Non sei in nessun canale.")
                continue

            if upper == "USERS":
                lista = ", ".join(c["nickname"] for c in clients.values())
                send(sock, "Utenti: " + lista)
                continue

            # --------------------------------- whisper
            if msg.startswith("/w "):
                parts = msg.split(" ", 2)
                if len(parts) < 3:
                    send(sock, "Uso corretto: /w <utente> <messaggio>")
                    continue

                target, text = parts[1], parts[2]
                other = find_socket(target)
                if not other:
                    send(sock, "Utente non trovato.")
                    continue

                send(other, f"[WHISPER] {nick}: {text}")
                send(sock, f"[WHISPER a {target}] {text}")
                continue

            # --------------------------------- JOIN <canale>
            if upper.startswith("JOIN "):
                new_channel = msg.split(" ", 1)[1].strip()
                if " " in new_channel:
                    send(sock, "Il nome del canale non può contenere spazi.")
                    continue

                with lock:
                    join_channel(sock, new_channel)
                continue

            # --------------------------------- BAN
            if upper.startswith("BAN "):
                if not chan:
                    send(sock, "Non sei in un canale.")
                    continue

                if channels[chan]["admin"] != sock:
                    send(sock, "Solo l'amministratore può usare BAN.")
                    continue

                target = msg.split(" ", 1)[1].strip()
                if target.lower() == nick.lower():
                    send(sock, "Non puoi bannare te stesso.")
                    continue

                target_sock = find_socket(target)
                if not target_sock or target_sock not in channels[chan]["members"]:
                    send(sock, "Utente non trovato nel canale.")
                    continue

                channels[chan]["banned"].add(target)
                broadcast(chan, f"⚠️ {target} è stato bannato.")
                continue

            # --------------------------------- UNBAN
            if upper.startswith("UNBAN "):
                if not chan or channels[chan]["admin"] != sock:
                    send(sock, "Solo l'amministratore può usare UNBAN.")
                    continue

                target = msg.split(" ", 1)[1].strip()
                if target in channels[chan]["banned"]:
                    channels[chan]["banned"].remove(target)
                    broadcast(chan, f"ℹ️ {target} è stato sbannato.")
                else:
                    send(sock, "Utente non era bannato.")
                continue

            if upper == "BANLIST":
                if not chan:
                    send(sock, "Non sei in un canale.")
                    continue
                banned = channels[chan]["banned"]
                send(sock, "Bannati: " + (", ".join(banned) if banned else "(nessuno)"))
                continue

            # ------------------------------------------------------
            # MESSAGGI NORMALI
            # ------------------------------------------------------
            if not chan:
                send(sock, "Devi prima JOINare un canale.")
                continue

            if nick in channels[chan]["banned"]:
                send(sock, "Sei bannato e non puoi inviare messaggi.")
                continue

            broadcast(chan, f"[{chan}] {nick}: {msg}", exclude=sock)

        except:
            break

    # ----------------------------------------------------------
    # LOGOUT / DISCONNESSIONE
    # ----------------------------------------------------------
    with lock:
        nick = clients[sock]["nickname"]
        chan = clients[sock]["channel"]

        # Rimozione dal canale
        if chan in channels and sock in channels[chan]["members"]:
            channels[chan]["members"].remove(sock)
            broadcast(chan, f"{nick} si è disconnesso.")

            # Se era admin → riassegna o elimina
            if channels[chan]["admin"] == sock:
                if channels[chan]["members"]:
                    new_admin = channels[chan]["members"][0]
                    channels[chan]["admin"] = new_admin
                    send(new_admin, "Ora sei l'amministratore del canale.")
                else:
                    del channels[chan]

        del clients[sock]

    print(f"[DISCONNESSO] {addr}")
    try:
        sock.close()
    except:
        pass


# ----------------------------------------------------------
# SERVER MAIN
# ----------------------------------------------------------
def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("0.0.0.0", 4000))
    server.listen(100)
    print("Server in ascolto sulla porta 4000...")

    while True:
        s, addr = server.accept()
        threading.Thread(target=handle_client, args=(s, addr), daemon=True).start()


if __name__ == "__main__":
    main()
