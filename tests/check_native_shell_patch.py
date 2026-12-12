"""Validate nested Chromium patches and upstream DevTools guard against the selected source tag."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import uuid

from chromium_source import read_chromium_source

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("brave", type=Path)
args = parser.parse_args()
version = json.loads((args.brave / "package.json").read_text())["config"]["projects"]["chrome"]["tag"]
fixture = ROOT / "work" / ("native-shell-patch-" + uuid.uuid4().hex)
try:
    for target, patch_name in [
        ("chrome/installer/util/shell_util.cc", "chrome-installer-util-shell_util.cc.patch"),
        ("chrome/browser/first_run/BUILD.gn", "chrome-browser-first_run-BUILD.gn.patch"),
    ]:
        source = fixture / target
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(read_chromium_source(version, target))
    subprocess.run(["git", "init", "--quiet", str(fixture)], check=True)
    for patch_name in [
        "chrome-installer-util-shell_util.cc.patch",
        "chrome-browser-first_run-BUILD.gn.patch",
    ]:
        patch = (args.brave / "patches" / patch_name).read_bytes()
        subprocess.run(["git", "apply", "--check", "-"], input=patch, check=True, cwd=fixture)
        subprocess.run(["git", "apply", "-"], input=patch, check=True, cwd=fixture)
    content = (fixture / "chrome/installer/util/shell_util.cc").read_text()
    for hook in ["BRAVE_PROBE_CURRENT_DEFAULT_HANDLERS", "BRAVE_REGISTER_CHROME_BROWSER_IMPL",
                 "BRAVE_SHOW_MAKE_CHROME_DEFAULT_SYSTEM_UI", "BRAVE_REGISTER_CHROME_FOR_PROTOCOLS"]:
        if content.count(hook) != 1:
            raise ValueError(f"Missing or duplicated native registration hook: {hook}")
    devtools = read_chromium_source(
        version, "content/browser/devtools/web_contents_devtools_agent_host.cc"
    ).decode("utf-8")
    match = re.search(
        r"BrowserContext\*\s+WebContentsDevToolsAgentHost::GetBrowserContext\(\)\s*\{([^}]*)\}",
        devtools,
    )
    if not match or "web_contents() ?" not in match.group(1):
        raise ValueError("Upstream DevTools GetBrowserContext() no longer guards detached web_contents()")
finally:
    shutil.rmtree(fixture, ignore_errors=True)
print(f"Native Windows shell, first-run, and DevTools checks pass on Chromium {version}")
