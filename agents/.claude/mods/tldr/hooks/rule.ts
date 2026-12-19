// The same text is in agents/.pi/extensions/tldr.ts; tests/test_tldr.py keeps the two equal.
export const RULE = `TLDR mode is on. End your final answer with a \`\`\`tldr fence holding only the bottom line: nothing new, because the person reads it first. One \`key: value\` per line, each a short sentence, keys in this order:
- result: always, exactly one line.
- next: only if the person must act; one line per action, in order.
- decide: only if a choice is theirs to make.
- risk: only a real risk.
- git: only if a repo changed.
Leave out every key that has nothing to say. Write nothing after the fence. Never put a secret in it.`

export const STOP = 'TLDR mode is now off. Do not end answers with a tldr fence any more.'
