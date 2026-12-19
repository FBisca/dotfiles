/**
 * tldr — /tldr ends every answer of this session with a colored bottom line.
 *
 * Off by default. The model closes its answer with a `tldr` fence, and a display-only
 * transformer draws it as a colored quote block; the stored message keeps the fence.
 * The Claude Code twin is agents/.claude/mods/tldr; tests/test_tldr.py keeps the rule equal.
 */
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";

const RULE = `TLDR mode is on. End every answer with a \`\`\`tldr fence that applies the 80/20 rule: the 20% of the answer that carries 80% of its value. I read it first and may read nothing else, so it must stand on its own and add nothing new. Write \`key: value\` lines, repeating a key for separate points. Show a key only when it has content:
- result: the outcome, not what you did. If something failed or is unverified, say so here.
- next: only if I must act; in order, each starting with the action in **bold**.
- decide: only if the choice is mine; name the options and the one you recommend. Deleting or overwriting something for good goes here, never in next.
- watch out: only a real risk I could miss; never repeat a line above.
- git: only if a repo changed; branch and state.
Write nothing after the fence. Never put a secret in it.`;

const ENTRY = "tldr-mode";
const SECTION = "tldr_mode";

// Palette colors, so they follow the terminal theme.
const LOOK: Record<string, { label: string; on: string; off: string }> = {
	result: { label: "✓ Result", on: "\x1b[32m", off: "\x1b[39m" },
	next: { label: "→ Next", on: "\x1b[34m", off: "\x1b[39m" },
	decide: { label: "? Decide", on: "\x1b[33m", off: "\x1b[39m" },
	"watch out": { label: "! Watch Out", on: "\x1b[31m", off: "\x1b[39m" },
	git: { label: "⎇ Git", on: "\x1b[2m", off: "\x1b[22m" },
};
// Themes draw quotes gray, dim or italic; the bottom line should be none of those. Pi
// restores the quote style after inline code, so it is cancelled there again.
const PLAIN = "\x1b[22;23;39m";
const CODE = /`[^`]+`/g;
// An unclosed fence counts too, so the block is drawn while it streams.
const FENCE = /^```tldr[ \t]*\r?\n([\s\S]*?)(?:^```[ \t]*$|(?![\s\S]))/gm;
// `risk` is what `watch out` was called first; sessions from then still hold it.
const LINE = /^\s*(?:[-*]\s+)?(result|next|decide|watch out|risk|git)\s*:\s*(.*)$/i;
// A plain lowercase word, bold or not: never a path, a branch or `code`.
const WORD = /^(?:\*\*)?[a-z]+(?=[\s,:;*]|$)/;

const capital = (key: string, text: string) =>
	key !== "git" && WORD.test(text) ? text.replace(/[a-z]/, (letter) => letter.toUpperCase()) : text;

export function drawTldr(markdown: string): string {
	return markdown.replace(FENCE, (raw: string, source: string) => {
		const rows: { key: string; text: string }[] = [];
		for (const line of source.split(/\r?\n/)) {
			const match = LINE.exec(line);
			const last = rows.at(-1);
			if (match) rows.push({ key: match[1].toLowerCase().replace("risk", "watch out"), text: match[2].trim() });
			else if (last && line.trim()) last.text = `${last.text} ${line.trim()}`.trim();
		}
		const shown = rows.filter((row) => row.text);
		if (shown.length === 0) return raw;

		const groups = Object.entries(LOOK).flatMap(([key, look]) => {
			const texts = shown.filter((row) => row.key === key).map((row) => capital(key, row.text).replace(CODE, (code) => code + PLAIN));
			if (texts.length === 0) return [];
			const body = texts.map((text, index) => `> ${PLAIN}${key === "next" && texts.length > 1 ? `${index + 1}. ` : ""}${text}`);
			// Two trailing spaces are Markdown's hard line break.
			return [[`> ${PLAIN}${look.on}${look.label}${look.off}`, ...body].join("  \n")];
		});
		return [`> ${PLAIN}**TLDR**`, ...groups].join("\n>\n");
	});
}

export default function (pi: ExtensionAPI) {
	let isOn = false;

	const show = (ctx: ExtensionContext) => ctx.ui.setStatus("tldr", isOn ? "tldr" : undefined);
	const restore = (ctx: ExtensionContext) => {
		isOn = false;
		for (const entry of ctx.sessionManager.getBranch()) {
			if (entry.type === "custom" && entry.customType === ENTRY) isOn = (entry.data as { isOn?: boolean } | undefined)?.isOn === true;
		}
		show(ctx);
	};

	pi.on("session_start", async (_event, ctx) => restore(ctx));
	pi.on("session_tree", async (_event, ctx) => restore(ctx));

	pi.registerCommand("tldr", {
		description: "End every answer of this session with a TLDR block: /tldr [on|off]",
		handler: async (args, ctx) => {
			const arg = args.trim().toLowerCase();
			if (arg && arg !== "on" && arg !== "off") {
				ctx.ui.notify("Use /tldr, /tldr on or /tldr off.", "warning");
				return;
			}
			isOn = arg ? arg === "on" : !isOn;
			pi.appendEntry(ENTRY, { isOn });
			show(ctx);
			ctx.ui.notify(isOn ? "TLDR is on for this session." : "TLDR is off.", "info");
		},
	});

	// A section, not a new prompt: Pi then sends only the change and keeps the cached prefix.
	pi.on("before_agent_start", (event) => {
		if (isOn) event.systemPromptOptions.sections[SECTION] = RULE;
		else delete event.systemPromptOptions.sections[SECTION];
	});

	pi.registerMarkdownTransformer((markdown) => drawTldr(markdown), { messageTypes: ["assistant"] });
}
