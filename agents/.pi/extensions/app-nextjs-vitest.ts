import { lstatSync, readFileSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import type { ExecuteToolOptions, ExtensionAPI, ExtensionToolContext } from "@earendil-works/pi-coding-agent";

const API = "apps/api";
const MAX_FILES = 32;
const MAX_PATH = 240;
const FILES_SCHEMA = { type: "array", items: { type: "string", maxLength: MAX_PATH }, minItems: 1, maxItems: MAX_FILES };

function isAppWorktree(root: string, app: "app-nextjs" | "app-flutter") {
	const main = realpathSync(join(homedir(), "developer/kalios", app));
	if (root === main) return lstatSync(join(main, ".git")).isDirectory();
	const dotGit = join(root, ".git");
	const info = lstatSync(dotGit);
	if (!info.isFile() || info.size > 4096) return false;
	const link = /^gitdir: ([^\r\n]+)\r?\n?$/.exec(readFileSync(dotGit, "utf8"));
	if (!link) return false;
	const admin = realpathSync(resolve(root, link[1]));
	// Verify the main repository's registration, not just a checkout's claim.
	return dirname(admin) === join(main, ".git/worktrees") &&
		realpathSync(resolve(admin, readFileSync(join(admin, "gitdir"), "utf8").trimEnd())) === dotGit;
}

function apiScope(cwd: string) {
	try {
		const dir = realpathSync(cwd);
		const inApi = dir.endsWith(`/${API}`);
		const root = inApi ? dirname(dirname(dir)) : dir;
		const api = join(root, API);
		if (isAppWorktree(root, "app-nextjs") && realpathSync(api) === api) return { api, inApi };
	} catch {
		// Missing or stale checkout metadata does not grant access.
	}
	return undefined;
}

function flutterScope(cwd: string) {
	try {
		const dir = realpathSync(cwd);
		if (isAppWorktree(dir, "app-flutter") && lstatSync(join(dir, "pubspec.yaml")).isFile()) return dir;
	} catch {
		// The Flutter command must run from a registered package root.
	}
	return undefined;
}

function projectFiles(files: unknown, root: string, accepts: (file: string) => boolean, prefix = ""): string[] {
	if (!Array.isArray(files) || files.length === 0 || files.length > MAX_FILES) {
		throw new Error(`Pass 1–${MAX_FILES} explicit files.`);
	}
	return files.map((value: unknown) => {
		const file = prefix && typeof value === "string" && value.startsWith(prefix) ? value.slice(prefix.length) : value;
		if (typeof file !== "string" || file.length > MAX_PATH || !accepts(file) ||
			/[^A-Za-z0-9._/-]/.test(file) || file.split("/").some((part) => !part || part.startsWith("."))) {
			throw new Error("Pass literal project-relative files accepted by this tool, not options, directories, or globs.");
		}
		const path = join(root, file);
		let local = false;
		try {
			local = realpathSync(path) === path && lstatSync(path).isFile();
		} catch {
			// Missing paths must not turn into broader filters.
		}
		if (!local) throw new Error("Pass existing project files without symlinks.");
		return file;
	});
}

async function runBash(ctx: ExtensionToolContext, command: string, options: ExecuteToolOptions) {
	const outcome = await ctx.executeTool("bash", { command, timeout: 600 }, options);
	return { ...outcome.result, isError: outcome.isError };
}

function registerFlutterTools(pi: ExtensionAPI) {
	const tools = [
		{
			name: "app_flutter_test",
			label: "App Flutter Test",
			description: "Run selected app-flutter tests without xargs. Pass existing test/*_test.dart file paths.",
			command: "flutter test",
			accepts: (file: string) => file.startsWith("test/") && file.endsWith("_test.dart"),
		},
		{
			name: "app_dart_format",
			label: "App Dart Format",
			description: "Format explicit app-flutter Dart files without xargs. Pass existing .dart files under lib/, test/, or tool/.",
			command: "dart format",
			accepts: (file: string) => /^(?:lib|test|tool)\//.test(file) && file.endsWith(".dart"),
		},
	];
	for (const { name, label, description, command, accepts } of tools) {
		pi.registerTool({
			name, label, description,
			parameters: { type: "object", properties: { files: FILES_SCHEMA }, required: ["files"], additionalProperties: false },
			reachesTools: () => ["bash"],
			async execute(_id, input: unknown, signal, onUpdate, ctx) {
				const root = ctx.isProjectTrusted() && flutterScope(ctx.cwd);
				if (!root) throw new Error("Run from the trusted app-flutter checkout or a registered worktree root.");
				if (!input || typeof input !== "object" || Object.keys(input).some((key) => key !== "files")) {
					throw new Error("Only files are accepted.");
				}
				const files = projectFiles((input as { files: unknown }).files, root, accepts);
				return runBash(ctx, `${command} ${files.join(" ")}`, { signal, onUpdate });
			},
		});
	}
}

export default function kaliosFileTools(pi: ExtensionAPI) {
	pi.on("session_start", (_event, session) => {
		if (!session.isProjectTrusted()) return;
		if (flutterScope(session.cwd)) {
			registerFlutterTools(pi);
			return;
		}
		if (!apiScope(session.cwd)) return;
		pi.registerTool({
			name: "app_nextjs_vitest",
			label: "App Next.js Vitest",
			description: "Run selected app-nextjs API Vitest unit tests without xargs. Pass existing test/ or apps/api/test/ files.",
			parameters: {
				type: "object",
				properties: {
					files: { ...FILES_SCHEMA, items: { type: "string", maxLength: MAX_PATH + API.length + 1 } },
					workers: { type: "integer", enum: [2, 3], default: 2 },
				},
				required: ["files"],
				additionalProperties: false,
			},
			reachesTools: () => ["bash"],
			async execute(_id, input: unknown, signal, onUpdate, ctx) {
				const workdir = ctx.isProjectTrusted() && apiScope(ctx.cwd);
				if (!workdir) throw new Error("Run from the trusted app-nextjs checkout or a registered worktree.");
				if (!input || typeof input !== "object" || Object.keys(input).some((key) => key !== "files" && key !== "workers")) {
					throw new Error("Only files and workers are accepted.");
				}
				const { files, workers = 2 } = input as { files: unknown; workers?: unknown };
				if (workers !== 2 && workers !== 3) throw new Error("Workers must be 2 or 3.");
				const tests = projectFiles(files, workdir.api, (file) => file.startsWith("test/") && file.endsWith(".test.ts"), `${API}/`);
				const cd = workdir.inApi ? "" : `cd ${API} && `;
				const command = `${cd}./node_modules/.bin/vitest run --project unit --maxWorkers=${workers} ${tests.join(" ")}`;
				return runBash(ctx, command, { signal, onUpdate });
			},
		});
	});
}
