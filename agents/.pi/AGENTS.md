# Pi instructions

## Finishing a task

Pi hands control back the moment you stop calling tools, and in a delegated task nobody is there to say "continue". When a task has a clear end (tests green, checks run, the change handed over the way it asks), it usually pays to carry it there in one go and use progress reports for interim updates. Stopping early is right when something outside your control is in the way; say what it is.

## Codemode

Use codemode when it saves context; a direct tool call is cheaper for a single operation.

- Batch independent calls with `Promise.allSettled()`; sequence dependent ones.
- Filter large outputs inside the script; return only relevant findings, paths, and diagnostics.
- Preserve exit codes, failures, and error details in what you return; report verification results exactly as they ran. Verification rests on raw test artifacts and exit codes; a summary alone never proves a test passed.
- Cap noisy scripts with a first-line `// @options: {"max_output_tokens": N}`; keep evidence needed for correctness whole.
- Keep scripts plain: when one command suffices, run it directly.
