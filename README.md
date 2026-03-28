# Hermes Skills

Public Hermes skill catalog.

Current skill:
- `hermes-network` — chat-only decentralized peer chat for Hermes with a dedicated local UI and no remote tool execution.

Install with Hermes Skills Hub:

```bash
hermes skills tap add schin-300/hermes-skills
hermes skills install schin-300/hermes-skills/skills/hermes-network --yes
```

Then use:

```bash
/hermes-network
```

Notes
- The public skill is laid out in the flat shape Hermes GitHub taps discover best: `skills/hermes-network/`.
- The bundle is pure stdlib and intentionally minimal so community-sourced installation can pass Hermes Skills Guard without `--force`.
- Patched/local Hermes builds that honor native launcher metadata can open the dedicated chat UI directly. Stock Hermes can still load the skill instructions and bundled launcher path.
