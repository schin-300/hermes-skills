#!/usr/bin/env python3

import argparse
import curses
import json
import os
import queue
import socket
import sys
import textwrap
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

APP_TITLE = "Hermes Network"
DEFAULT_PORT = 43111
DEFAULT_BIND_HOST = "0.0.0.0"
LOOPBACK_HOST = "127.0.0.1"
HELP_INVITE = "HOST:PORT"
MAX_MESSAGES = 400
BUFFER_SIZE = 65536
RELAY_WINDOW = 2048


@dataclass
class PeerState:
    sock: socket.socket
    address: tuple[str, int]
    label: str
    name: str = "peer"
    node_id: str = ""
    closed: bool = False
    buffer: str = ""
    announced: bool = False
    connected_at: float = field(default_factory=time.time)


class ChatNode:
    def __init__(self, name: str, bind_host: str = DEFAULT_BIND_HOST, preferred_port: int = DEFAULT_PORT):
        self.name = (name or _default_name()).strip() or _default_name()
        self.bind_host = bind_host or DEFAULT_BIND_HOST
        self.preferred_port = preferred_port
        self.node_id = uuid.uuid4().hex[:12]
        self.bound_port = 0
        self.server_socket: Optional[socket.socket] = None
        self.stop_event = threading.Event()
        self.lock = threading.RLock()
        self.events: "queue.Queue[dict]" = queue.Queue()
        self.peers: dict[str, PeerState] = {}
        self.peer_threads: list[threading.Thread] = []
        self.accept_thread: Optional[threading.Thread] = None
        self.seen_messages: list[str] = []
        self.seen_lookup: set[str] = set()

    def start(self) -> int:
        if self.server_socket is not None:
            return self.bound_port
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        bind_port = _find_available_port(self.bind_host, self.preferred_port)
        server.bind((self.bind_host, bind_port))
        server.listen()
        server.settimeout(0.5)
        self.server_socket = server
        self.bound_port = int(server.getsockname()[1])
        self.accept_thread = threading.Thread(target=self._accept_loop, name="hermes-network-accept", daemon=True)
        self.accept_thread.start()
        self.system_message(f"listening on {_display_bind(self.bind_host, self.bound_port)}")
        return self.bound_port

    def connect(self, invite: str) -> str:
        host, port = parse_invite(invite)
        label = format_invite(host, port)
        with self.lock:
            if label in self.peers and not self.peers[label].closed:
                self.system_message(f"already connected to {label}")
                return label
        sock = socket.create_connection((host, port), timeout=5.0)
        sock.settimeout(0.5)
        peer = PeerState(sock=sock, address=(host, port), label=label)
        self._register_peer(peer)
        self._send_frame(peer, self._hello_frame())
        self.system_message(f"connected to {label}")
        return label

    def disconnect(self, target: str | None = None) -> int:
        with self.lock:
            if not self.peers:
                self.system_message("no peers connected")
                return 0
            if not target or target.strip().lower() in {"all", "*"}:
                peers = list(self.peers.values())
            else:
                wanted = target.strip().lower()
                peers = [
                    peer
                    for peer in self.peers.values()
                    if wanted in peer.label.lower() or wanted in (peer.name or "").lower()
                ]
        if not peers:
            self.system_message(f"no peer matched {target}")
            return 0
        for peer in peers:
            self._close_peer(peer, announce=f"disconnected {peer.label}")
        return len(peers)

    def rename(self, new_name: str) -> None:
        cleaned = (new_name or "").strip()
        if not cleaned:
            self.system_message("name cannot be empty")
            return
        self.name = cleaned
        with self.lock:
            peers = list(self.peers.values())
        hello = self._hello_frame()
        for peer in peers:
            self._send_frame(peer, hello)
        self.system_message(f"name is now {self.name}")

    def broadcast_text(self, text: str) -> None:
        cleaned = (text or "").rstrip()
        if not cleaned:
            return
        frame = {
            "type": "chat",
            "id": uuid.uuid4().hex,
            "sender": self.name,
            "sender_id": self.node_id,
            "text": cleaned,
            "timestamp": time.time(),
        }
        self._remember_message(frame["id"])
        self.events.put({
            "kind": "chat",
            "sender": self.name,
            "text": cleaned,
            "timestamp": frame["timestamp"],
            "local": True,
        })
        self._broadcast_frame(frame)

    def invite_strings(self) -> list[str]:
        return [format_invite(host, self.bound_port) for host in _invite_hosts(self.bind_host)]

    def peer_labels(self) -> list[str]:
        with self.lock:
            peers = [peer for peer in self.peers.values() if not peer.closed]
        peers.sort(key=lambda peer: (peer.name or peer.label, peer.label))
        return [f"{peer.name}@{peer.label}" if peer.name else peer.label for peer in peers]

    def status_lines(self) -> list[str]:
        invites = self.invite_strings()
        peer_labels = self.peer_labels()
        return [
            f"name: {self.name}",
            f"node: {self.node_id}",
            f"listen: {_display_bind(self.bind_host, self.bound_port)}",
            f"peers: {len(peer_labels)}",
            f"invites: {', '.join(invites)}",
            f"connected: {', '.join(peer_labels) if peer_labels else 'none'}",
        ]

    def system_message(self, text: str) -> None:
        self.events.put({
            "kind": "system",
            "sender": "*",
            "text": text,
            "timestamp": time.time(),
        })

    def drain_events(self) -> list[dict]:
        drained: list[dict] = []
        while True:
            try:
                drained.append(self.events.get_nowait())
            except queue.Empty:
                return drained

    def stop(self) -> None:
        self.stop_event.set()
        with self.lock:
            peers = list(self.peers.values())
        for peer in peers:
            self._close_peer(peer)
        if self.server_socket is not None:
            try:
                self.server_socket.close()
            except OSError:
                pass
            self.server_socket = None
        if self.accept_thread and self.accept_thread.is_alive():
            self.accept_thread.join(timeout=1.0)
        for thread in self.peer_threads:
            if thread.is_alive():
                thread.join(timeout=1.0)

    def _accept_loop(self) -> None:
        assert self.server_socket is not None
        while not self.stop_event.is_set():
            try:
                conn, addr = self.server_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(0.5)
            label = format_invite(addr[0], int(addr[1]))
            peer = PeerState(sock=conn, address=(addr[0], int(addr[1])), label=label)
            self._register_peer(peer)
            self._send_frame(peer, self._hello_frame())

    def _register_peer(self, peer: PeerState) -> None:
        with self.lock:
            old = self.peers.get(peer.label)
            if old is not None and old is not peer:
                self._close_peer(old)
            self.peers[peer.label] = peer
        thread = threading.Thread(target=self._peer_reader, args=(peer,), daemon=True)
        self.peer_threads.append(thread)
        thread.start()

    def _peer_reader(self, peer: PeerState) -> None:
        while not self.stop_event.is_set() and not peer.closed:
            try:
                chunk = peer.sock.recv(BUFFER_SIZE)
            except socket.timeout:
                continue
            except OSError:
                break
            if not chunk:
                break
            try:
                peer.buffer += chunk.decode("utf-8")
            except UnicodeDecodeError:
                continue
            while "\n" in peer.buffer:
                line, peer.buffer = peer.buffer.split("\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                self._handle_frame(peer, payload)
        self._close_peer(peer)

    def _handle_frame(self, peer: PeerState, payload: dict) -> None:
        kind = str(payload.get("type") or "").strip().lower()
        if kind == "hello":
            announced_label = str(payload.get("address") or "").strip()
            if announced_label:
                peer.label = announced_label
            announced_name = str(payload.get("name") or "").strip()
            if announced_name:
                peer.name = announced_name
            announced_id = str(payload.get("node_id") or "").strip()
            if announced_id:
                peer.node_id = announced_id
            if not peer.announced:
                peer.announced = True
                self.system_message(f"peer online: {peer.name or peer.label}")
            return
        if kind == "chat":
            message_id = str(payload.get("id") or "").strip()
            if not message_id or message_id in self.seen_lookup:
                return
            text = str(payload.get("text") or "")
            sender = str(payload.get("sender") or peer.name or peer.label or "peer")
            stamp = float(payload.get("timestamp") or time.time())
            self._remember_message(message_id)
            event = {
                "kind": "chat",
                "sender": sender,
                "text": text,
                "timestamp": stamp,
                "local": False,
            }
            self.events.put(event)
            self._broadcast_frame(payload, exclude=peer)
            return
        if kind == "bye":
            self._close_peer(peer, announce=f"peer left: {peer.name or peer.label}")

    def _hello_frame(self) -> dict:
        return {
            "type": "hello",
            "node_id": self.node_id,
            "name": self.name,
            "address": format_invite(_advertise_host(self.bind_host), self.bound_port),
            "timestamp": time.time(),
        }

    def _broadcast_frame(self, frame: dict, exclude: PeerState | None = None) -> None:
        with self.lock:
            peers = [peer for peer in self.peers.values() if not peer.closed and peer is not exclude]
        for peer in peers:
            self._send_frame(peer, frame)

    def _send_frame(self, peer: PeerState, frame: dict) -> None:
        if peer.closed:
            return
        try:
            data = json.dumps(frame, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n"
            peer.sock.sendall(data)
        except OSError:
            self._close_peer(peer)

    def _close_peer(self, peer: PeerState, announce: str | None = None) -> None:
        if peer.closed:
            return
        peer.closed = True
        with self.lock:
            existing = self.peers.get(peer.label)
            if existing is peer:
                self.peers.pop(peer.label, None)
            else:
                for label, candidate in list(self.peers.items()):
                    if candidate is peer:
                        self.peers.pop(label, None)
        try:
            peer.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            peer.sock.close()
        except OSError:
            pass
        if announce:
            self.system_message(announce)

    def _remember_message(self, message_id: str) -> None:
        self.seen_lookup.add(message_id)
        self.seen_messages.append(message_id)
        while len(self.seen_messages) > RELAY_WINDOW:
            old = self.seen_messages.pop(0)
            self.seen_lookup.discard(old)


class HomeScreen:
    def __init__(self, stdscr, args: argparse.Namespace):
        self.stdscr = stdscr
        self.args = args
        self.mode = "home"
        self.input_buffer = ""
        self.status = "H host  J join  Q quit"
        self.node: Optional[ChatNode] = None
        self.messages: list[dict] = []
        self.running = True
        self._configure_curses()

    def run(self) -> int:
        while self.running:
            if self.node is not None:
                self.messages.extend(self.node.drain_events())
                if len(self.messages) > MAX_MESSAGES:
                    self.messages = self.messages[-MAX_MESSAGES:]
            self._draw()
            key = self.stdscr.getch()
            if key == -1:
                continue
            if self.mode == "home":
                self._handle_home_key(key)
            elif self.mode == "join":
                self._handle_join_key(key)
            elif self.mode == "chat":
                self._handle_chat_key(key)
        if self.node is not None:
            self.node.stop()
        return 0

    def _configure_curses(self) -> None:
        curses.curs_set(1)
        self.stdscr.nodelay(True)
        self.stdscr.timeout(100)
        try:
            curses.use_default_colors()
        except curses.error:
            pass

    def _draw(self) -> None:
        self.stdscr.erase()
        height, width = self.stdscr.getmaxyx()
        self._add_line(0, 0, APP_TITLE, curses.A_BOLD)
        if self.mode == "home":
            lines = [
                "Chat-only peer space for Hermes.",
                "Remote text stays inert. No tools over the wire.",
                "",
                "[H] Host a network",
                "[J] Join an invite",
                "[Q] Quit",
            ]
            for idx, line in enumerate(lines, start=2):
                self._add_line(idx, 2, line)
            self._add_line(height - 2, 0, self.status[: max(0, width - 1)])
        elif self.mode == "join":
            self._add_line(2, 2, f"Enter invite ({HELP_INVITE}) and press Enter")
            self._add_line(4, 2, self.input_buffer)
            self._add_line(height - 2, 0, self.status[: max(0, width - 1)])
        else:
            assert self.node is not None
            invites = self.node.invite_strings()
            peer_labels = self.node.peer_labels()
            self._add_line(2, 0, f"name: {self.node.name}")
            self._add_line(3, 0, f"invites: {', '.join(invites)}")
            self._add_line(4, 0, f"peers: {', '.join(peer_labels) if peer_labels else 'none'}")
            self._add_line(5, 0, "commands: /connect HOST:PORT  /disconnect [all|peer]  /nick NAME  /status  /quit")
            body_top = 7
            body_height = max(3, height - body_top - 3)
            wrapped = self._wrapped_messages(width)
            visible = wrapped[-body_height:]
            for idx, line in enumerate(visible, start=body_top):
                self._add_line(idx, 0, line)
            self._add_line(height - 2, 0, "> " + self.input_buffer)
            self._add_line(height - 1, 0, self.status[: max(0, width - 1)])
        self.stdscr.refresh()

    def _wrapped_messages(self, width: int) -> list[str]:
        rows: list[str] = []
        available = max(12, width - 1)
        for entry in self.messages:
            stamp = time.strftime("%H:%M:%S", time.localtime(float(entry.get("timestamp") or time.time())))
            sender = str(entry.get("sender") or "*")
            text = str(entry.get("text") or "")
            prefix = f"[{stamp}] <{sender}> "
            parts = textwrap.wrap(text, max(8, available - len(prefix))) or [""]
            for idx, part in enumerate(parts):
                rows.append((prefix if idx == 0 else " " * len(prefix)) + part)
        return rows

    def _handle_home_key(self, key: int) -> None:
        if key in (ord("h"), ord("H")):
            self._start_host_mode()
            return
        if key in (ord("j"), ord("J")):
            self.mode = "join"
            self.input_buffer = ""
            self.status = f"Paste an invite as {HELP_INVITE}. Esc cancels."
            return
        if key in (ord("q"), ord("Q"), 27):
            self.running = False

    def _handle_join_key(self, key: int) -> None:
        if key == 27:
            self.mode = "home"
            self.input_buffer = ""
            self.status = "H host  J join  Q quit"
            return
        if key in (curses.KEY_ENTER, 10, 13):
            invite = self.input_buffer.strip()
            if not invite:
                self.status = "Invite cannot be empty"
                return
            self._start_join_mode(invite)
            return
        if key in (curses.KEY_BACKSPACE, 127, 8):
            self.input_buffer = self.input_buffer[:-1]
            return
        if 32 <= key <= 126:
            self.input_buffer += chr(key)

    def _handle_chat_key(self, key: int) -> None:
        if key in (curses.KEY_ENTER, 10, 13):
            text = self.input_buffer.strip()
            self.input_buffer = ""
            if text:
                self._submit_chat_line(text)
            return
        if key in (curses.KEY_BACKSPACE, 127, 8):
            self.input_buffer = self.input_buffer[:-1]
            return
        if key == 27:
            return
        if 32 <= key <= 126:
            self.input_buffer += chr(key)

    def _submit_chat_line(self, text: str) -> None:
        assert self.node is not None
        if text.startswith("/"):
            self._handle_command(text)
            return
        self.node.broadcast_text(text)

    def _handle_command(self, text: str) -> None:
        assert self.node is not None
        parts = text.split(maxsplit=1)
        command = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if command == "/quit":
            self.running = False
            return
        if command == "/status":
            for line in self.node.status_lines():
                self.node.system_message(line)
            return
        if command == "/help":
            self.node.system_message("commands: /connect HOST:PORT, /disconnect [all|peer], /nick NAME, /status, /quit")
            return
        if command == "/nick":
            self.node.rename(rest)
            return
        if command == "/connect":
            if not rest:
                self.node.system_message(f"usage: /connect {HELP_INVITE}")
                return
            try:
                self.node.connect(rest)
            except Exception as exc:
                self.node.system_message(f"connect failed: {exc}")
            return
        if command == "/disconnect":
            self.node.disconnect(rest or None)
            return
        self.node.system_message(f"unknown command: {command}")

    def _start_host_mode(self) -> None:
        node = ChatNode(self.args.name or _default_name(), self.args.bind_host, self.args.port)
        node.start()
        for invite in node.invite_strings():
            node.system_message(f"share invite: {invite}")
        self.node = node
        self.mode = "chat"
        self.messages = []
        self.status = "Hosted network. Type to chat."

    def _start_join_mode(self, invite: str) -> None:
        node = ChatNode(self.args.name or _default_name(), self.args.bind_host, self.args.port)
        node.start()
        try:
            node.connect(invite)
        except Exception as exc:
            node.stop()
            self.mode = "join"
            self.status = f"join failed: {exc}"
            return
        self.node = node
        self.mode = "chat"
        self.messages = []
        self.status = f"Joined {invite}. Type to chat."

    def _add_line(self, y: int, x: int, text: str, attr: int = 0) -> None:
        height, width = self.stdscr.getmaxyx()
        if y < 0 or y >= height:
            return
        trimmed = (text or "")[: max(0, width - x - 1)]
        try:
            self.stdscr.addstr(y, x, trimmed, attr)
        except curses.error:
            pass


def parse_invite(value: str, default_port: int = DEFAULT_PORT) -> tuple[str, int]:
    raw = (value or "").strip()
    if not raw:
        raise ValueError(f"invite must look like {HELP_INVITE}")
    if raw.count(":") == 1:
        host, port_text = raw.rsplit(":", 1)
        host = host.strip()
        port = int(port_text.strip())
        if not host:
            raise ValueError("host is required")
        return host, port
    if raw.isdigit():
        return LOOPBACK_HOST, int(raw)
    return raw, int(default_port)


def format_invite(host: str, port: int) -> str:
    return f"{host}:{int(port)}"


def _default_name() -> str:
    user = (os.getenv("USER") or os.getenv("LOGNAME") or "hermes").strip().lower()
    cleaned = "".join(ch for ch in user if ch.isalnum() or ch in {"-", "_"})
    return cleaned or "hermes"


def _advertise_host(bind_host: str) -> str:
    host = (bind_host or "").strip()
    if host and host not in {DEFAULT_BIND_HOST, "::", "0", "*"}:
        return host
    candidates = _local_ipv4_candidates()
    for candidate in candidates:
        if candidate != LOOPBACK_HOST:
            return candidate
    return LOOPBACK_HOST


def _invite_hosts(bind_host: str) -> list[str]:
    host = (bind_host or "").strip()
    if host and host not in {DEFAULT_BIND_HOST, "::", "0", "*"}:
        return [host]
    ordered: list[str] = []
    seen: set[str] = set()
    for candidate in _local_ipv4_candidates() + [LOOPBACK_HOST]:
        if candidate and candidate not in seen:
            ordered.append(candidate)
            seen.add(candidate)
    return ordered or [LOOPBACK_HOST]


def _local_ipv4_candidates() -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    def add(host: str) -> None:
        cleaned = (host or "").strip()
        if not cleaned or cleaned in seen or cleaned.startswith("127."):
            return
        seen.add(cleaned)
        candidates.append(cleaned)

    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM)
        for info in infos:
            add(info[4][0])
    except OSError:
        pass

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            add(probe.getsockname()[0])
    except OSError:
        pass

    return candidates


def _display_bind(host: str, port: int) -> str:
    if host in {DEFAULT_BIND_HOST, "::", "", "0", "*"}:
        return f"all interfaces on port {int(port)}"
    return format_invite(host, port)


def _find_available_port(host: str, preferred: int, attempts: int = 24) -> int:
    if preferred <= 0:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((host, 0))
            return int(sock.getsockname()[1])
    for port in range(int(preferred), int(preferred) + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
            except OSError:
                continue
            return port
    raise RuntimeError("could not find an open port")


def _run_curses(args: argparse.Namespace) -> int:
    def _wrapped(stdscr):
        screen = HomeScreen(stdscr, args)
        if args.mode == "host":
            screen._start_host_mode()
        elif args.mode == "join":
            screen._start_join_mode(args.invite or "")
        return screen.run()

    return curses.wrapper(_wrapped)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Hermes Network public skill app")
    parser.add_argument("mode", nargs="?", default="app", choices=["app", "host", "join"], help="Launch the home screen, host directly, or join directly")
    parser.add_argument("invite", nargs="?", default="", help=f"Invite for join mode in {HELP_INVITE} form")
    parser.add_argument("--name", default="", help="Display name for this node")
    parser.add_argument("--bind-host", default=DEFAULT_BIND_HOST, help="Bind host for the local listener")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Preferred local listen port")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.mode == "join" and not args.invite:
        parser.error(f"join mode requires an invite in {HELP_INVITE} form")
    try:
        return _run_curses(args)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
