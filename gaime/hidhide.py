import os
import re
import subprocess

DEFAULT_CLI = r"C:\Program Files\Nefarius Software Solutions\HidHide\x64\HidHideCLI.exe"
_DEV_LINE = re.compile(r'^--dev-hide\s+"(.+)"\s*$')


class HidHideError(Exception):
    pass


class HidHide:
    def __init__(self, cli_path: str = DEFAULT_CLI, run=subprocess.run):
        self.cli_path = cli_path
        self._run = run

    def _call(self, *args: str) -> str:
        res = self._run([self.cli_path, *args], capture_output=True, text=True,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if res.returncode != 0:
            raise HidHideError(f"HidHideCLI {' '.join(args)} failed ({res.returncode}): {res.stderr.strip()}")
        return res.stdout or ""

    def is_installed(self) -> bool:
        return os.path.isfile(self.cli_path)

    def register_app(self, exe: str) -> None:
        self._call("--app-reg", exe)

    def hidden(self) -> list[str]:
        out = self._call("--dev-list")
        return [m.group(1) for line in out.splitlines() if (m := _DEV_LINE.match(line.strip()))]

    def hide(self, instance_id: str) -> None:
        if instance_id.upper() in (h.upper() for h in self.hidden()):
            return
        self._call("--dev-hide", instance_id)

    def unhide(self, instance_id: str) -> None:
        self._call("--dev-unhide", instance_id)

    def cloak_on(self) -> None:
        self._call("--cloak-on")
