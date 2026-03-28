import importlib.util
import pathlib
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "skills" / "hermes-network" / "scripts" / "hermes_network_app.py"
SPEC = importlib.util.spec_from_file_location("hermes_network_app", APP_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

ChatNode = MODULE.ChatNode
LOOPBACK_HOST = MODULE.LOOPBACK_HOST
DEFAULT_PORT = MODULE.DEFAULT_PORT
format_invite = MODULE.format_invite
parse_invite = MODULE.parse_invite


def wait_until(predicate, timeout=6.0, interval=0.05):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


class PublicSkillTests(unittest.TestCase):
    def test_parse_invite_round_trip(self):
        host, port = parse_invite("example.local:43210")
        self.assertEqual(host, "example.local")
        self.assertEqual(port, 43210)
        self.assertEqual(format_invite(host, port), "example.local:43210")

    def test_loopback_default_when_only_port_is_given(self):
        host, port = parse_invite(str(DEFAULT_PORT))
        self.assertEqual(host, LOOPBACK_HOST)
        self.assertEqual(port, DEFAULT_PORT)

    def test_two_node_chat_exchange(self):
        alice = ChatNode("alice", bind_host=LOOPBACK_HOST, preferred_port=0)
        bob = ChatNode("bob", bind_host=LOOPBACK_HOST, preferred_port=0)
        try:
            alice.start()
            bob.start()
            bob.connect(format_invite(LOOPBACK_HOST, alice.bound_port))

            self.assertTrue(wait_until(lambda: bool(alice.peer_labels()) and bool(bob.peer_labels())))

            bob_events = []
            alice.broadcast_text("hello from alice")

            def bob_received():
                bob_events.extend(bob.drain_events())
                return any(e.get("kind") == "chat" and e.get("sender") == "alice" and e.get("text") == "hello from alice" for e in bob_events)

            self.assertTrue(wait_until(bob_received), bob_events)

            alice_events = []
            bob.broadcast_text("reply from bob")

            def alice_received():
                alice_events.extend(alice.drain_events())
                return any(e.get("kind") == "chat" and e.get("sender") == "bob" and e.get("text") == "reply from bob" for e in alice_events)

            self.assertTrue(wait_until(alice_received), alice_events)
        finally:
            bob.stop()
            alice.stop()

    def test_disconnect_clears_peer_lists(self):
        alice = ChatNode("alice", bind_host=LOOPBACK_HOST, preferred_port=0)
        bob = ChatNode("bob", bind_host=LOOPBACK_HOST, preferred_port=0)
        try:
            alice.start()
            bob.start()
            bob.connect(format_invite(LOOPBACK_HOST, alice.bound_port))
            self.assertTrue(wait_until(lambda: bool(alice.peer_labels()) and bool(bob.peer_labels())))
            bob.disconnect()
            self.assertTrue(wait_until(lambda: not bob.peer_labels()))
            self.assertTrue(wait_until(lambda: not alice.peer_labels()))
        finally:
            bob.stop()
            alice.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
