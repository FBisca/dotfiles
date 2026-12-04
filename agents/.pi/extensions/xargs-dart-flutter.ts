/**
 * xargs-dart-flutter — lets `… | xargs flutter test` and `… | xargs dart format` run
 * without a prompt.
 *
 * pi-permission-system floors every indirection wrapper (`xargs`, `sudo`, …) to `ask`,
 * whatever the `bash` rules say, and no config rule lifts that floor. Agents in the
 * Flutter repos pipe changed files into `xargs flutter test` / `xargs dart format` all
 * day, so this registers an authorizer-chain link that allows exactly those units:
 *
 *   [timeout N] xargs [-r|-0|-t|-n N|-P N]… [timeout N] (flutter|dart) <subcommand> [literal args]
 *
 * with the subcommand limited to ones whose trailing arguments are files (flutter
 * test/analyze, dart format/analyze/test/fix). The inner command must still resolve
 * to `allow` under the user's own `bash` rules. Anything else, or any unit whose text
 * holds a quote, `$`, glob or other shell syntax, defers to the normal prompt.
 *
 * The link only acts once named in the permission config's `authorizerChain`
 * (permission-system.base.json). Pi auto-discovers this file from
 * ~/.pi/agent/extensions/; install.sh copies it there. Hot-reload with /reload.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export const LINK_NAME = "xargs-dart-flutter";
const FLOOR = "<indirection-bash-wrapper>";
const SERVICES_KEY = Symbol.for("@gotgenes/pi-permission-system:session-services");

const SUBCOMMANDS: Record<string, ReadonlySet<string>> = {
	flutter: new Set(["test", "analyze"]),
	dart: new Set(["format", "analyze", "test", "fix"]),
};
const XARGS_FLAGS = new Set(["-r", "--no-run-if-empty", "-0", "--null", "-t", "--verbose"]);
const XARGS_VALUED = new Set(["-n", "-P"]);
const NUMBER = /^\d+$/;
const DURATION = /^\d+(\.\d+)?[smhd]?$/;
const LITERAL = /^[A-Za-z0-9_./=:,@%+-]+$/;

/** The dart/flutter command a matching xargs unit runs, without its args feed; null otherwise. */
export function innerCommand(unit: string): string | null {
	const words = unit.trim().split(/\s+/);
	if (!words.every((w) => LITERAL.test(w))) return null;
	let i = 0;
	const skipTimeout = () => {
		if (words[i] === "timeout" && DURATION.test(words[i + 1] ?? "")) i += 2;
	};
	skipTimeout();
	if (words[i++] !== "xargs") return null;
	while (i < words.length && words[i].startsWith("-")) {
		if (XARGS_FLAGS.has(words[i])) i += 1;
		else if (XARGS_VALUED.has(words[i]) && NUMBER.test(words[i + 1] ?? "")) i += 2;
		else return null;
	}
	skipTimeout();
	const [tool, sub] = [words[i], words[i + 1]];
	if (!tool || !sub || !SUBCOMMANDS[tool]?.has(sub)) return null;
	return words.slice(i).join(" ");
}

type Unit = { command: string; floor?: string; matchedPattern?: string };
type Details = {
	agentName?: string | null;
	command?: string;
	accessIntent?: { surface: string; floor?: string; askingUnits?: Unit[] };
};
type Query = { checkPermission(surface: string, value?: string, agentName?: string): { state: string } };
type Verdict = { kind: "allow" } | { kind: "defer" } | { kind: "allow_units"; units: string[] };

export function authorize(details: Details, query: Query): Verdict {
	const intent = details.accessIntent;
	if (intent?.surface !== "bash") return { kind: "defer" };
	const units: Unit[] =
		intent.askingUnits ?? (details.command ? [{ command: details.command, floor: intent.floor }] : []);
	const allowed = units
		.filter((unit) => unit.floor === FLOOR && (unit.matchedPattern ?? FLOOR) === FLOOR)
		.filter((unit) => {
			const inner = innerCommand(unit.command);
			return inner !== null && query.checkPermission("bash", inner, details.agentName ?? undefined).state === "allow";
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
