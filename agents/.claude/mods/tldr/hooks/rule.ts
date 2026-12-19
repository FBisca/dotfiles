// The same text is in agents/.pi/extensions/tldr.ts; tests/test_tldr.py keeps the two equal.
export const RULE = `TLDR mode is on. End every answer with a \`\`\`tldr fence that applies the 80/20 rule: the 20% of the answer that carries 80% of its value. I read it first and may read nothing else, so it must stand on its own and add nothing new. Write \`key: value\` lines, repeating a key for separate points. Show a key only when it has content:
- result: the outcome, not what you did. If something failed or is unverified, say so here.
- next: only if I must act; in order, each starting with the action in **bold**.
- decide: only if the choice is mine; name the options and the one you recommend. Deleting or overwriting something for good goes here, never in next.
- watch out: only a real risk I could miss; never repeat a line above.
- git: only if a repo changed; branch and state.
Write nothing after the fence. Never put a secret in it.`

export const STOP = 'TLDR mode is now off. Do not end answers with a tldr fence any more.'
