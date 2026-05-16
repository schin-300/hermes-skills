# Hermes Skills

Public Hermes skill catalog.

Current skills:
- `hermes-network` — chat-only decentralized peer chat for Hermes with a dedicated local UI and no remote tool execution.
- `hermes-tweet` — Hermes Agent X/Twitter plugin route for tweet search, replies, users, monitors, follower exports, posts, replies, and DMs with explicit write approval.

Install with Hermes Skills Hub:

```bash
hermes skills tap add schin-300/hermes-skills
hermes skills install schin-300/hermes-skills/skills/hermes-network --yes
hermes skills install schin-300/hermes-skills/skills/hermes-tweet --yes
```

Then use:

```bash
/hermes-network
/hermes-tweet
```

Notes
- Public skills are laid out in the flat shape Hermes GitHub taps discover best: `skills/<name>/`.
- Hermes Tweet documents the runtime plugin from `Xquik-dev/hermes-tweet` and keeps write actions behind the plugin's approval gate.
- The Hermes Network bundle is pure stdlib and intentionally minimal so community-sourced installation can pass Hermes Skills Guard without `--force`.
- Patched/local Hermes builds that honor native launcher metadata can open the dedicated chat UI directly. Stock Hermes can still load the skill instructions and bundled launcher path.
