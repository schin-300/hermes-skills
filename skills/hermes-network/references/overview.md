# Hermes Network Overview

Hermes Network is a chat-only peer space for Hermes.

Goals:
- separate social space
- dedicated local UI
- host / join with simple invites
- no remote tool execution
- no hidden agent orchestration

This public skill is intentionally simple.

It is not trying to ship every advanced feature from the private development repo. The public goal is smaller and stricter:
- install cleanly from a public Hermes skill repo
- launch a real dedicated chat surface
- keep all peer traffic inert

Main user path:
1. invoke `/hermes-network`
2. host or join
3. type messages
4. connect or disconnect peers as needed
5. quit when done
