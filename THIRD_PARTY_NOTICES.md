# Third-party notices

reviewloop is licensed under AGPL-3.0-only (see `LICENSE`). The container image and the optional extras also include
the agent SDKs below, each under its own licence. They are separate works that reviewloop calls; their licences are
not changed by reviewloop's.

| Package | Version | Extra | Licence |
| --- | --- | --- | --- |
| `claude-agent-sdk` (bundles the Claude Code CLI) | 0.2.189 | `claude` | MIT licence file; use governed by Anthropic's Commercial Terms of Service (https://www.anthropic.com/legal/commercial-terms) |
| `openai-codex` | 0.172.0 | `codex` | Apache-2.0 |
| `openai-codex-cli-bin` (the Codex runtime) | 0.172.0 | `codex` | Apache-2.0 |
| `cursor-sdk` (bundles the Cursor SDK bridge) | 1.5.2 | `cursor` | Proprietary, see below |

## cursor-sdk

```text
Cursor SDK License

© Anysphere Inc. All rights reserved. Use is subject to Cursor's Terms of Service
(https://cursor.com/terms-of-service).
```

`cursor-sdk` is not part of reviewloop's core install: only `pip install 'reviewloop-ai[cursor]'` (or `[all]`) and the
container image pull it. Using the Cursor agent means accepting Cursor's terms.

Other Python dependencies are listed with their licences in `uv.lock` and on PyPI.
