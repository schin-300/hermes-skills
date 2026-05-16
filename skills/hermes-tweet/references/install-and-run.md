# Install and Run

Install this public skill from the Hermes skills tap:

```bash
hermes skills tap add schin-300/hermes-skills
hermes skills install schin-300/hermes-skills/skills/hermes-tweet --yes
```

Install the runtime plugin:

```bash
hermes plugins install Xquik-dev/hermes-tweet --enable
```

Configure the API key:

```bash
export XQUIK_API_KEY="xq_YOUR_KEY_HERE"
```

Use the skill:

```bash
/hermes-tweet
```

Suggested first step:

```text
Use tweet_explore to list X/Twitter search and write endpoints.
```
