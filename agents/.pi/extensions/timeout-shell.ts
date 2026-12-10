/**
 * timeout-shell — lets `timeout N bash -c '<cmd> && <cmd> | <cmd>'` run without a prompt
 * when every command inside would run without one.
 *
 * pi-permission-system already resolves `timeout N <cmd>` by `<cmd>`'s own rule, but a
 * `bash -c` payload is opaque to it, so `timeout N bash -c '…'` is floored to `ask`
 * (`<indirection-bash-wrapper>`) whatever the `bash` rules say. Workers wrap test runs
 * this way to bound them, and an unanswered prompt stalls the run. This authorizer-chain
 * link allows exactly that unit:
 *
 *   timeout [--foreground|--preserve-status|-v|-k D|-s SIG]… D (bash|sh) [-e|-u|-x|-o pipefail]… -c '<seq>'
 *
 * when the payload is a plain sequence split on `&&`, `||`, `;` and `|`, and:
 *   - every part, and the whole sequence, resolves to `allow` under the user's own
 *     `bash` rules (the query decomposes at gate parity, so a nested wrapper, a
 *     `git push --force` or an `rm -rf` keeps its prompt);
 *   - every word passes the `path` and `external_directory` rules, also against the
 *     directory a leading `cd <dir>` moved to, since the path gate cannot see inside
 *     the payload (`cat .env` stays denied, `/etc/hosts` keeps its prompt);
 *   - the payload holds no expansion, substitution, redirect, glob, background job or
 *     other shell syntax, and changes directory only by `cd <relative dir>`.
 * Anything else defers to the normal prompt. It never allows more than the inner
 * commands would get unwrapped.
 *
 * The link only acts once named in the permission config's `authorizerChain`
 * (permission-system.base.json). Pi auto-discovers this file from
 * ~/.pi/agent/extensions/; install.sh copies it there. Hot-reload with /reload.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export const LINK_NAME = "timeout-shell";
const FLOOR = "<indirection-bash-wrapper>";
const SERVICES_KEY = Symbol.for("@gotgenes/pi-permission-system:session-services");

const DURATION = /^\d+(\.\d+)?[smhd]?$/;
const SIGNAL = /^[A-Z0-9]+$/;
const LITERAL = /^[A-Za-z0-9_./=:,@%+-]+$/;
const LITERAL_CHAR = /[A-Za-z0-9_./=:,@%+-]/;
const TIMEOUT_FLAGS = new Set(["--foreground", "--preserve-status", "-v", "--verbose"]);
const TIMEOUT_VALUED: Record<string, RegExp> = { "-k": DURATION, "-s": SIGNAL };
const SHELL = /^(?:\/bin\/|\/usr\/bin\/)?(?:bash|sh)$/;
const SHELL_FLAG = /^-[eux]+$/;
const SHELL_C = /^-[eux]*c$/;
const ASSIGNMENT = /^[A-Za-z_][A-Za-z0-9_]*=/;
const CWD_CHANGERS = new Set(["pushd", "popd", "builtin", "command", "exec", "eval", "source", "."]);

/** The `-c` payload of a `timeout … (bash|sh) -c '<payload>'` unit; null for any other shape. */
export function shellPayload(unit: string): string | null {
	const quoted = /\s('([^']*)'|"([^"$`\\]*)")$/.exec(unit.trim());
	if (!quoted) return null;
	const words = unit.trim().slice(0, quoted.index).split(/\s+/);
	if (!words.every((w) => LITERAL.test(w)) || words[0] !== "timeout") return null;
	let i = 1;
	while (words[i]?.startsWith("-")) {
		const [flag, value] = words[i].split(/=(.*)/s);
		if (TIMEOUT_FLAGS.has(words[i])) i += 1;
		else if (TIMEOUT_VALUED[words[i]]?.test(words[i + 1] ?? "")) i += 2;
		else if (flag === "--kill-after" && DURATION.test(value ?? "")) i += 1;
		else if (flag === "--signal" && SIGNAL.test(value ?? "")) i += 1;
		else return null;
	}
	if (!DURATION.test(words[i++] ?? "") || !SHELL.test(words[i++] ?? "")) return null;
	while (SHELL_FLAG.test(words[i] ?? "") || (words[i] === "-o" && words[i + 1] === "pipefail")) {
		i += words[i] === "-o" ? 2 : 1;
	}
	if (!SHELL_C.test(words[i++] ?? "") || i !== words.length) return null;
	return quoted[2] ?? quoted[3];
}

export type Part = { text: string; words: string[] };

/** The payload's commands, split on `&&`, `||`, `;` and `|`; null if it holds any other shell syntax. */
export function splitSequence(payload: string): Part[] | null {
	const parts: Part[] = [];
	let words: string[] = [];
	let word: string | null = null;
	let start = 0;
	const endWord = () => {
		if (word !== null) words.push(word);
		word = null;
	};
	const endPart = (end: number) => {
		endWord();
		if (words.length === 0) return false;
		parts.push({ text: payload.slice(start, end).trim(), words });
		words = [];
		return true;
	};
	for (let i = 0; i < payload.length; ) {
		const c = payload[i];
		const op = payload.startsWith("&&", i) || payload.startsWith("||", i) ? 2 : c === ";" || c === "|" ? 1 : 0;
		if (op) {
			if (!endPart(i)) return null;
			i += op;
			start = i;
		} else if (c === " " || c === "\t") {
			endWord();
			i += 1;
		} else if (c === "'" || c === '"') {
			const close = payload.indexOf(c, i + 1);
			const body = payload.slice(i + 1, close);
			if (close === -1 || (c === '"' && /[$`\\!]/.test(body))) return null;
			word = (word ?? "") + body;
			i = close + 1;
		} else if (LITERAL_CHAR.test(c)) {
			word = (word ?? "") + c;
			i += 1;
		} else {
			return null;
		}
	}
	return endPart(payload.length) ? parts : null;
}

type Unit = { command: string; floor?: string; matchedPattern?: string };
type Details = {
	agentName?: string | null;
	command?: string;
	accessIntent?: { surface: string; floor?: string; askingUnits?: Unit[] };
};
type Query = { checkPermission(surface: string, value?: string, agentName?: string): { state: string } };
type Verdict = { kind: "allow" } | { kind: "defer" } | { kind: "allow_units"; units: string[] };

/** True when every command in the payload, and every word it names, is allowed on its own. */
export function payloadAllowed(payload: string, query: Query, agentName?: string): boolean {
	const parts = splitSequence(payload);
	if (!parts || payload.includes("CDPATH")) return false;
	const allowed = (surface: string, value: string) => query.checkPermission(surface, value, agentName).state === "allow";
	if (!allowed("bash", payload)) return false;
	let base = "";
	for (const { text, words } of parts) {
		if (!allowed("bash", text)) return false;
		const head = words.findIndex((w) => !ASSIGNMENT.test(w));
		if (CWD_CHANGERS.has(words[head])) return false;
		for (const value of words.flatMap((w) => (w.includes("=") ? [w, w.slice(w.indexOf("=") + 1)] : [w]))) {
			if (!value) continue;
			const paths = base && !value.startsWith("/") ? [value, `${base}/${value}`] : [value];
			if (!paths.every((p) => allowed("path", p) && allowed("external_directory", p))) return false;
		}
		if (words[head] === "cd") {
			const dir = words[head + 1];
			if (head !== 0 || words.length !== 2 || dir.startsWith("/") || dir.startsWith("-")) return false;
			base = base ? `${base}/${dir}` : dir;
		}
	}
	return true;
}

export function authorize(details: Details, query: Query): Verdict {
	const intent = details.accessIntent;
	if (intent?.surface !== "bash") return { kind: "defer" };
	const units: Unit[] =
		intent.askingUnits ?? (details.command ? [{ command: details.command, floor: intent.floor }] : []);
	const allowed = units
		.filter((unit) => unit.floor === FLOOR && (unit.matchedPattern ?? FLOOR) === FLOOR)
		.filter((unit) => {
			const payload = shellPayload(unit.command);
			return payload !== null && payloadAllowed(payload, query, details.agentName ?? undefined);
		})
		.map((unit) => unit.command);
	if (allowed.length === 0) return { kind: "defer" };
	if (!intent.askingUnits) return { kind: "allow" };
	return { kind: "allow_units", units: allowed };
}

type Service = { registerAuthorizer(name: string, fn: (d: any, q: any, log: any) => Promise<Verdict>): () => void };

export default function (pi: ExtensionAPI) {
	const registered = new Map<string, () => void>();

	pi.events.on("permissions:ready", (data) => {
		const sessionId = (data as { sessionId?: string | null })?.sessionId;
		if (!sessionId || registered.has(sessionId)) return;
		const services = (globalThis as Record<symbol, unknown>)[SERVICES_KEY] as Map<string, Service> | undefined;
		const service = services?.get(sessionId);
		if (!service) return;
		registered.set(
			sessionId,
			service.registerAuthorizer(LINK_NAME, async (details, query, log) => {
				const verdict = authorize(details, query);
				if (verdict.kind !== "defer") log.review(`${LINK_NAME}.allowed`, { requestId: details.requestId, verdict });
				return verdict;
			}),
		);
	});

	pi.on("session_shutdown", async () => {
		for (const dispose of registered.values()) dispose();
		registered.clear();
	});
}
