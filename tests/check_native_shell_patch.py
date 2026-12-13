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
        ("components/sync/base/features.h", "components-sync-base-features.h.patch"),
        ("components/sync/base/features.cc", "components-sync-base-features.cc.patch"),
    ]:
        source = fixture / target
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(read_chromium_source(version, target))
    subprocess.run(["git", "init", "--quiet", str(fixture)], check=True)
    for patch_name in [
        "chrome-installer-util-shell_util.cc.patch",
        "chrome-browser-first_run-BUILD.gn.patch",
        "components-sync-base-features.h.patch",
        "components-sync-base-features.cc.patch",
    ]:
        patch_path = args.brave / "patches" / patch_name
        if not patch_path.exists():
            continue
        patch = patch_path.read_bytes()
        subprocess.run(["git", "apply", "--check", "-"], input=patch, check=True, cwd=fixture)
        subprocess.run(["git", "apply", "-"], input=patch, check=True, cwd=fixture)
    content = (fixture / "chrome/installer/util/shell_util.cc").read_text()
    for hook in ["BRAVE_PROBE_CURRENT_DEFAULT_HANDLERS", "BRAVE_REGISTER_CHROME_BROWSER_IMPL",
                 "BRAVE_SHOW_MAKE_CHROME_DEFAULT_SYSTEM_UI", "BRAVE_REGISTER_CHROME_FOR_PROTOCOLS"]:
        if content.count(hook) != 1:
            raise ValueError(f"Missing or duplicated native registration hook: {hook}")
    # Ensure patches/ and rewrite/ stay in sync across our maintained patch series.
    touched = set()
    for name in (ROOT / "patches/series").read_text().splitlines():
        name = name.strip()
        if not name or name.startswith("#"):
            continue
        text = (ROOT / "patches" / name).read_text(encoding="utf-8", errors="replace")
        touched.update(re.findall(r"(?m)^diff --git a/(\S+) b/\S+$", text))
    for rel in sorted(touched):
        if rel.startswith("rewrite/") and rel.endswith(".yaml"):
            patch_rel = "patches/" + rel.removeprefix("rewrite/").removesuffix(".yaml").replace("/", "-") + ".patch"
            if (args.brave / patch_rel).exists() and patch_rel not in touched:
                raise ValueError(f"Patch series modifies {rel} without matching {patch_rel}")
    # Ensure features.h and features.cc agree on country-restricted vs plain feature declarations.
    features_h = (fixture / "components/sync/base/features.h").read_text()
    features_cc = (fixture / "components/sync/base/features.cc").read_text()
    if (("BASE_DECLARE_FEATURE_WITH_COUNTRY_RESTRICTIONS(kSyncAutofillEntitySuppression)" in features_h)
            != ("BASE_FEATURE_WITH_COUNTRY_RESTRICTIONS(kSyncAutofillEntitySuppression," in features_cc)):
        raise ValueError("components/sync/base/features.h and features.cc disagree on kSyncAutofillEntitySuppression")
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
print(f"Native Windows shell, first-run, sync features, and DevTools checks pass on Chromium {version}")
