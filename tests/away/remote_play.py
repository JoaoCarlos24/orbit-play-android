"""Echo stand-ins for the console's Remote Play ports, on loopback."""
import socket
import socketserver
import threading


class Echo(socketserver.BaseRequestHandler):
    def handle(self):
        while data := self.request.recv(65536):
            self.request.sendall(data)


def udp_echo(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(('127.0.0.1', port))
    while True:
        data, sender = sock.recvfrom(65535)
        sock.sendto(data, sender)


for port in (9295, 9296, 9297, 9302):
    threading.Thread(target=udp_echo, args=(port,), daemon=True).start()
socketserver.ThreadingTCPServer.allow_reuse_address = True
server = socketserver.ThreadingTCPServer(('127.0.0.1', 9295), Echo)
server.daemon_threads = True
server.serve_forever()
