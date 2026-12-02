import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { SessionManager, type ExtensionAPI } from "@earendil-works/pi-coding-agent";

type HerdrLayout = {
	spaces: {
		id: string;
		machine: string | null;
		tabs: { terminals: { terminal: string }[] }[];
	}[];
};

export default function (pi: ExtensionAPI) {
	async function herdr(args: string[]) {
		const { code, stdout, stderr } = await pi.exec("herdr-app", args, { timeout: 10000 });
		if (code !== 0) throw new Error(stderr.trim() || stdout.trim() || `herdr-app exited with code ${code}`);
		return stdout;
	}

	pi.registerCommand("fork-tab", {
		description: "Fork the current branch into a Herdr Desktop tab. Use /tree to pick a different point first.",
		handler: async (args, ctx) => {
			if (args.trim()) {
				ctx.ui.notify("Usage: /fork-tab. Use /tree to change the fork point.", "warning");
				return;
			}
			const terminal = process.env.HC_TERMINAL_ID;
			if (!terminal) {
				ctx.ui.notify("Run /fork-tab from a Pi terminal inside Herdr Desktop.", "warning");
				return;
			}
			try {
				await ctx.waitForIdle();
				const source = ctx.sessionManager.getSessionFile();
				if (!source || !existsSync(source)) throw new Error("No saved session to fork. Finish a turn in a persistent session first.");
				const entryId = ctx.sessionManager.getLeafId();
				if (!entryId) throw new Error("There is no active branch to fork.");

				// Resolve the calling terminal, not the focused tab: the user may have switched spaces.
				const { spaces } = JSON.parse(await herdr(["ls"])) as HerdrLayout;
				const space = spaces.find(({ machine, tabs }) => machine === null &&
					tabs.some(({ terminals }) => terminals.some((pane) => pane.terminal === terminal)));
				if (!space) throw new Error("This terminal isn't in a local Herdr Desktop space.");

				// Use the live leaf selected by /tree, but clone with a separate manager so Pi stays put.
				const clone = SessionManager.open(source).createBranchedSession(entryId);
				if (!clone || !existsSync(clone)) throw new Error("That branch does not contain a saved conversation.");

				const installRoot = process.env.PI_MANAGED_INSTALL_ROOT;
				const executable = installRoot ? resolve(installRoot, "..", "bin", "pi") : "pi";
				const name = ctx.sessionManager.getSessionName();
				await herdr(["do", "tab.new", JSON.stringify({
					space: space.id,
					folder: ctx.cwd,
					name: name ? `Fork: ${name}` : "Pi fork",
					argv: [executable, "--session", clone],
				})]);
				ctx.ui.notify("Opened a fork in a new Herdr tab.", "info");
			} catch (error) {
				ctx.ui.notify(`/fork-tab: ${error instanceof Error ? error.message : String(error)}`, "error");
			}
		},
	});
}
