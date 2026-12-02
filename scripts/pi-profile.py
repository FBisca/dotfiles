"""Switch the Pi default, planning model and orchestrator routes together."""

import argparse
import base64
import fcntl
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PI_SOURCE = ROOT / "agents/.pi"
BUILTIN_PROFILES = PI_SOURCE / "profiles"
SHARED_INSTRUCTIONS = ROOT / "agents/.agents/AGENTS.md"
ROLES = ("default", "planning", "implementer", "reviewer")
ROUTE_EFFORTS = {"low", "medium", "high", "xhigh", "max"}
CLASSES = ("small", "medium", "large")
PROFILE_NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
MODEL_NAME = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._:@+/-]+")
PI_ROW = re.compile(r"(?m)^(\| (small|medium|large) \|[^|\n]*\|[^|\n]*\|)[^|\n]+\|(?=\r?$)")


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()


def json_object(data, path):
    try:
        value = json.loads(data)
    except (UnicodeError, ValueError) as error:
        raise ValueError(f"{path}: {error}") from error
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def read_profile(name, user_profiles):
    if not PROFILE_NAME.fullmatch(name):
        raise ValueError(f"invalid profile name {name!r}")
    path = user_profiles / f"{name}.json"
    if not path.exists() and not path.is_symlink():
        path = BUILTIN_PROFILES / path.name
    if not path.is_file():
        raise ValueError(f"unknown or unreadable profile {name!r}; run pi-profile list")
    profile = json_object(path.read_bytes(), path)
    if profile.keys() != set(ROLES):
        raise ValueError(f"{path} must define default, planning, implementer and reviewer")
    for role, selection in profile.items():
        efforts = ROUTE_EFFORTS | {"off", "minimal"} if role == "default" else ROUTE_EFFORTS
        if (
            not isinstance(selection, dict)
            or selection.keys() != {"model", "effort"}
            or not isinstance(selection["model"], str)
            or not MODEL_NAME.fullmatch(selection["model"])
            or not isinstance(selection["effort"], str)
            or selection["effort"] not in efforts
        ):
            raise ValueError(f"{path}: {role} needs a provider/model and one of {', '.join(sorted(efforts))}")
    return profile


def source_instructions():
    shared = SHARED_INSTRUCTIONS.read_text()
    shared = "".join(line for line in shared.splitlines(keepends=True) if line.rstrip("\n") != "@RTK.md")
    return shared + "\n" + (PI_SOURCE / "AGENTS.md").read_text()


def with_planning(instructions, planning):
    model, effort = planning["model"], planning["effort"]
    cell = f"`{model}` (default effort `{effort}`)"
    for row in PI_ROW.finditer(instructions):
        if row[2] == "medium":
            return instructions[:row.start()] + f"{row[1]} {cell} |" + instructions[row.end():]
    section = f"## Pi model classes\n\nUse {cell} for the medium class."
    previous = re.compile(r"(?m)^## Pi model classes\n\nUse `[^`]+` \(default effort `[^`]+`\) for the medium class\.$")
    if previous.search(instructions):
        return previous.sub(lambda _: section, instructions, count=1)
    return instructions.rstrip("\n") + f"\n\n{section}\n"


def read_config(path, default):
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise ValueError(f"{path} must resolve to a regular file")
        return path.read_bytes()
    except FileNotFoundError:
        if path.is_symlink():
            raise
        return default


def thinking_levels(profile):
    return {profile[role]["model"]: profile[role]["effort"] for role in ("planning", "default")}


def pi_settings(path, profile, active):
    settings = json_object(read_config(path, b"{}"), path)
    default = profile["default"]
    settings["defaultProvider"], settings["defaultModel"] = default["model"].split("/", 1)
    settings["defaultThinkingLevel"] = default["effort"]
    levels = settings.setdefault("modelThinkingLevels", {})
    if not isinstance(levels, dict):
        raise ValueError(f"{path}: modelThinkingLevels must be an object")
    if active:
        prior_levels = active["prior_levels"]
        for model, effort in thinking_levels(active["profile"]).items():
            if levels.get(model) != effort:
                continue
            if model in prior_levels:
                levels[model] = prior_levels[model]
            else:
                del levels[model]
    overrides = thinking_levels(profile)
    displaced = {model: levels[model] for model in overrides if model in levels}
    levels.update(overrides)
    return json_bytes(settings), displaced


def routes_config(path, profile):
    routes = json_object(read_config(path, b'{"version":1,"routes":[]}'), path)
    if routes.get("version") != 1:
        raise ValueError(f"{path}: expected route version 1")

    def index(field, key, allowed):
        entries = routes.get(field, [])
        if not isinstance(entries, list):
            raise ValueError(f"{path}: {field} must be an array")
        indexed = {}
        for entry in entries:
            if not isinstance(entry, dict) or entry.get(key) not in allowed or entry[key] in indexed:
                raise ValueError(f"{path}: invalid or duplicate {field} entry")
            indexed[entry[key]] = entry
        return indexed

    def pi_route(key, name, selection):
        return {key: name, "backend": "pi", **selection}

    classes = index("routes", "class", CLASSES)
    classes["medium"] = pi_route("class", "medium", profile["planning"])
    if classes.keys() != set(CLASSES):
        for row in PI_ROW.finditer(SHARED_INSTRUCTIONS.read_text()):
            klass = row[2]
            if klass not in classes:
                model, = re.findall(r"`([^`]+)`", row[0].rsplit("|", 2)[1])
                classes[klass] = pi_route("class", klass, {"model": model})
        if classes.keys() != set(CLASSES):
            raise ValueError(f"{SHARED_INSTRUCTIONS} must supply defaults for missing route classes")
    steps = index("steps", "step", ROLES[2:])
    for role in ROLES[2:]:
        steps[role] = pi_route("step", role, profile[role])
    routes["routes"] = [classes[klass] for klass in CLASSES]
    routes["steps"] = list(steps.values())
    return json_bytes(routes)


def replace_file(path, data, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def capture(path):
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(mode):
        return {"link": os.readlink(path)}
    if not stat.S_ISREG(mode):
        raise ValueError(f"{path} must be a regular file or symlink")
    return {"data": base64.b64encode(path.read_bytes()).decode(), "mode": stat.S_IMODE(mode)}


def restore(path, previous):
    if previous is None:
        path.unlink(missing_ok=True)
    elif "link" in previous:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            link = Path(temp) / path.name
            link.symlink_to(previous["link"])
            os.replace(link, path)
    else:
        replace_file(path, base64.b64decode(previous["data"]), previous["mode"])


def save_state(path, state):
    replace_file(path, json_bytes(state), 0o600)


def recover(path, state, files):
    previous = state["pending"]
    for target, snapshot in zip(files, previous):
        if capture(target) != snapshot:
            restore(target, snapshot)
    del state["pending"]
    save_state(path, state)


def switch(command, name, files, state_path, user_profiles):
    state_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock_path = state_path.with_suffix(".lock")
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json_object(read_config(state_path, b"{}"), state_path)
        paths = [str(path) for path in files]
        if state and state.get("paths") != paths:
            raise ValueError(f"{state_path} records a different Pi agent directory")
        if state.get("pending") is not None:
            recover(state_path, state, files)
        before = [capture(path) for path in files]
        if command == "rollback":
            if not state:
                raise ValueError("no original configuration has been saved")
            after = state["baseline"]
            active = None
        else:
            profile = read_profile(name, user_profiles)
            settings, instructions, routes = files
            updated_settings, prior_levels = pi_settings(settings, profile, state.get("active"))
            generated = (
                updated_settings,
                with_planning(
                    read_config(instructions, source_instructions().encode()).decode(),
                    profile["planning"],
                ).encode(),
                routes_config(routes, profile),
            )
            after = [
                {
                    "data": base64.b64encode(data).decode(),
                    "mode": stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600,
                }
                for path, data in zip(files, generated)
            ]
            active = {"name": name, "profile": profile, "prior_levels": prior_levels}

        # Journal the pre-switch files before any write. The next invocation can
        # recover them even if the previous process was interrupted.
        journal = state or {"paths": paths, "baseline": before, "active": None}
        journal = {**journal, "pending": before}
        save_state(state_path, journal)
        try:
            for path, old, new in zip(files, before, after):
                if old != new:
                    restore(path, new)
            save_state(state_path, {**journal, "active": active, "pending": None})
        except (OSError, ValueError, KeyboardInterrupt):
            recover(state_path, journal, files)
            raise


def main():
    parser = argparse.ArgumentParser(prog="pi-profile", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    select = commands.add_parser("use", help="activate a named profile")
    select.add_argument("profile")
    commands.add_parser("rollback", help="restore the original configuration")
    commands.add_parser("list", help="list available profiles")
    commands.add_parser("render-instructions", help="generate Pi instructions for the installer")
    args = parser.parse_args()
    home = Path.home()
    agent = Path(os.environ.get("PI_CODING_AGENT_DIR") or home / ".pi/agent").expanduser().resolve()
    routes = (home / ".config/orchestrate").resolve() / "routes-pi.json"
    state_dir = Path(os.environ.get("XDG_STATE_HOME") or home / ".local/state").expanduser()
    state = state_dir / "pi-profile/state.json"
    config_dir = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config").expanduser()
    user_profiles = config_dir / "pi-profile/profiles"
    try:
        if args.command == "list":
            names = {
                path.stem
                for directory in (user_profiles, BUILTIN_PROFILES)
                for path in directory.glob("*.json")
                if path.is_file() and PROFILE_NAME.fullmatch(path.stem)
            }
            for name in sorted(names):
                print(name)
        elif args.command == "render-instructions":
            instructions = source_instructions()
            saved = json_object(read_config(state, b"{}"), state)
            if saved.get("paths", [None])[0] == str(agent / "settings.json"):
                if saved.get("pending") is not None:
                    raise ValueError("an interrupted switch is pending; run pi-profile use or rollback")
                if active := saved.get("active"):
                    instructions = with_planning(instructions, active["profile"]["planning"])
            sys.stdout.write(instructions)
        else:
            switch(args.command, getattr(args, "profile", None),
                   (agent / "settings.json", agent / "AGENTS.md", routes), state, user_profiles)
    except (OSError, ValueError) as error:
        parser.exit(1, f"pi-profile: {error}\n")


if __name__ == "__main__":
    main()
