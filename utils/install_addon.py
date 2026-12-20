"""Install the local Assessment Mode build and reopen Anki on macOS."""

import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from zipfile import ZipFile

from package_addon import ARCHIVE


QUIT_ANKI = """
ObjC.import('AppKit');

function run(argv) {
    const running = () => $.NSRunningApplication.runningApplicationsWithBundleIdentifier(argv[0]);
    const apps = running();
    for (let index = 0; index < Number(apps.count); index++) apps.objectAtIndex(index).terminate;
    for (let attempts = 0; Number(running().count) > 0; attempts++) {
        if (attempts === 120) throw Error('Anki is still open. Close any dialogs and retry.');
        $.NSThread.sleepForTimeInterval(0.25);
    }
}
"""


def quit_anki(bundle_id):
    subprocess.run(
        ["/usr/bin/osascript", "-l", "JavaScript", "-", bundle_id],
        input=QUIT_ANKI, text=True, check=True, timeout=40,
    )


def install_addon(archive, addons, quit_app, launch_app):
    with ZipFile(archive) as package:
        manifest = json.loads(package.read("manifest.json"))
        package_id = manifest["package"]
        if package_id != "anki_exam_mode":
            raise ValueError(f"Expected an Assessment Mode package, got {package_id!r}")
        addons.mkdir(parents=True, exist_ok=True)
        installed = addons / package_id
        staging = Path(mkdtemp(prefix=f".{package_id}-", dir=addons))
        new = staging / "new"
        previous = staging / "previous"
        replaced = False
        try:
            package.extractall(new)
            quit_app()
            try:
                metadata_path = installed / "meta.json"
                metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.is_file() else {}
                metadata["name"] = manifest["name"]
                (new / "meta.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
                if (installed / "user_files").is_dir():
                    shutil.copytree(installed / "user_files", new / "user_files", symlinks=True)
                if installed.exists() or installed.is_symlink():
                    installed.rename(previous)
                try:
                    new.rename(installed)
                    replaced = True
                except OSError:
                    if previous.exists() or previous.is_symlink():
                        previous.rename(installed)
                    raise
            finally:
                launch_app()
        finally:
            if not replaced and (previous.exists() or previous.is_symlink()):
                print(f"Previous installation saved at {previous}", file=sys.stderr)
            else:
                shutil.rmtree(staging)
    return installed


def main():
    if sys.platform != "darwin":
        raise SystemExit("make install-addon is available on macOS.")
    app = Path("/Applications/Anki.app")
    with (app / "Contents" / "Info.plist").open("rb") as plist:
        bundle_id = plistlib.load(plist)["CFBundleIdentifier"]
    addons = Path.home() / "Library" / "Application Support" / "Anki2" / "addons21"
    installed = install_addon(
        ARCHIVE, addons,
        lambda: quit_anki(bundle_id),
        lambda: subprocess.run(["/usr/bin/open", "-a", str(app)], check=True),
    )
    print(f"Installed {installed} and reopened Anki.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Could not install the add-on: {error}") from error
