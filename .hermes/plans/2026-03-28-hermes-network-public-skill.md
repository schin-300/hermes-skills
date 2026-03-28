# Hermes Network Public Skill Implementation Plan

> For Hermes: `/crack-knuckles` is active. Implement this plan without routine progress updates. Keep scope locked to the public skill distribution that installs cleanly from a public Hermes skill repo and works on this machine.

Goal
- Ship a public, scanner-clean `hermes-network` skill repo that follows the practical Hermes/Agent Skills standard and provides a real chat-only local P2P experience without requiring manual repo setup.

Architecture
- Create a new public repo at `/home/main/hermes-skills` with flat hub-friendly layout: `skills/hermes-network/`.
- Make the public skill self-contained and pure-stdlib so it does not require pip/bootstrap steps that Hermes Skills Guard would block for community skills.
- Keep the public skill focused on the simple v0 path: host, join, chat, disconnect, status, quit, and a dedicated TUI launched from a bundled script.
- Include Hermes native-launch metadata for patched/local Hermes installs, but ensure the skill body remains valid on stock Hermes where that metadata is ignored.

Non-goals
- Do not upstream Hermes core.
- Do not preserve every advanced capability from the private repo (signed identities, allowlist, discovery mesh, dependency bootstrap) if they threaten clean public installation.
- Do not turn this into a generalized remote execution/tool network.

Definition of Done
1. There is a public-repo-ready tree rooted at `/home/main/hermes-skills`.
2. The installable skill lives at `skills/hermes-network/` and has a valid `SKILL.md` with standards-compliant metadata.
3. The skill bundle scans `safe` under Hermes Skills Guard as a community skill when archived from the bundle path.
4. The bundled app actually works locally for the main user path:
   - host one node
   - join from a second node
   - exchange chat text
   - disconnect / quit cleanly
5. Hermes can discover the installed local skill via `skills_list` / `skill_view`.
6. The repo is committed and pushed to a public GitHub repo if auth permits.

Likely files
- `/home/main/hermes-skills/README.md`
- `/home/main/hermes-skills/skills/hermes-network/SKILL.md`
- `/home/main/hermes-skills/skills/hermes-network/LICENSE.txt`
- `/home/main/hermes-skills/skills/hermes-network/references/overview.md`
- `/home/main/hermes-skills/skills/hermes-network/references/install-and-run.md`
- `/home/main/hermes-skills/skills/hermes-network/references/safety.md`
- `/home/main/hermes-skills/skills/hermes-network/scripts/hermes-network`
- `/home/main/hermes-skills/skills/hermes-network/scripts/hermes_network_app.py`
- `/home/main/hermes-skills/skills/hermes-network/agents/openai.yaml` (optional polish)
- `/home/main/hermes-skills/tests/test_public_skill_app.py`

Validation plan
- Validate `SKILL.md` discoverability with Hermes skills tools.
- Run Hermes Skills Guard on an archive of `skills/hermes-network` and require `verdict: safe`.
- Run unit tests for the bundled app.
- Run a real two-process smoke test: host node + join node + deliver message.
- If possible, install/push the repo publicly and verify exact install path.

Ordered implementation steps
1. Inspect current private repo only for reusable concepts, not for direct public bundling assumptions.
2. Scaffold `/home/main/hermes-skills` with flat `skills/hermes-network/` layout.
3. Implement a pure-stdlib bundled chat app under `scripts/` with no dependency bootstrap.
4. Write a standards-compliant `SKILL.md` focused on stock-Hermes behavior, plus optional native-launch metadata for enhanced local Hermes behavior.
5. Add concise reference docs under `references/` and remove scanner-triggering examples (no literal IP:PORT, no pip install, no git clone, no allowed-tools).
6. Add tests outside the skill bundle and run them.
7. Run Hermes Skills Guard against the skill bundle archive; iterate until `safe`.
8. Validate Hermes discovery locally.
9. Create a public GitHub repo, commit, push, and verify install path.
10. Return only once the repo exists, the bundle is scanner-clean, and the chat path has real evidence.
