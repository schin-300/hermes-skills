# Install and Run

Public install path:
- repository tap: `owner/repo`
- skill path: `owner/repo/skills/hermes-network`

Expected user path after install:
- `/hermes-network`

If Hermes does not hand off to the dedicated UI automatically, launch manually from the installed skill directory:

```bash
bash scripts/hermes-network.sh app
```

Direct modes:

```bash
bash scripts/hermes-network.sh host --name NAME
bash scripts/hermes-network.sh join HOST:PORT --name NAME
```

Notes:
- `HOST:PORT` is the invite shown by the hosting node.
- The bundled app uses Python stdlib only.
- The host screen prints shareable invites automatically.
- Joiners can also connect later from inside chat with `/connect HOST:PORT`.
