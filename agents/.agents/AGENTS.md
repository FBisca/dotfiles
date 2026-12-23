- Keep the final answer concise while preserving key reasoning and caveats. Investigate and verify as thoroughly as the task requires.
- Use agent-runtime `spawn` to delegate to worker agents from any harness. Set `cli` to the worker’s CLI (`pi`, `codex`, or `claude`).
- To show me images or videos: run `~/bin/img-share <path>...` and give me the URL it prints (tailnet-only; one file or a gallery page of several, opens full size on my phone, and videos can be skipped through).
- Never add a `Co-Authored-By` trailer naming Claude, Codex or any AI, nor a "Generated with" line, to a commit or PR body, even when the repo's history has them. My commits are mine alone.

## Model classes

Skills name a class (`small`, `medium`, `large`) and an effort, never a model. Resolve the class here unless I said otherwise in this session; pass the skill's effort as `effort`.

| Class | Claude | Codex | Pi |
|---|---|---|---|
| small | `model: "haiku"` | `gpt-6.1-luna` | `minimax/MiniMax-M3.1-Flash` |
| medium | `model: "sonnet"` | `gpt-6.1-terra` | `ollama-cloud/glm-5.3` |
| large | `model: "opus"` | `gpt-6.1-sol` | `ollama-cloud/kimi-k3.1-pro` |

@RTK.md
