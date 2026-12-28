"""Exercise the installer's public runner contract without access to other hosts."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import threading
import unittest
import zipfile

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/install.sh"
VERSION = "0.11.0"


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="lwpt setup ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = {
            "PATH": str(self.root) + os.pathsep + os.environ["PATH"],
            "RUNNER_TEMP": str(self.root),
            "RUNNER_OS": "Linux",
            "SYSTEMROOT": str(self.root),
            "RUNNER_ARCH": "X64",
            "INPUT_VERSION": VERSION,
            "GITHUB_PATH": str(self.root / "paths"),
            "GITHUB_ENV": str(self.root / "environment"),
        }
        self.paths = self.root / "paths"
        self.environment = self.root / "environment"
        self.checksums = self.root / f"lwpt-{VERSION}-checksums.txt"
        self.calls = self.root / "requests"
        self.tool("curl", """\
while [ "$1" != -o ]; do shift; done
echo "$3" >> "$RUNNER_TEMP/requests"
cp "$RUNNER_TEMP/${3##*/}" "$2"
""")
        self.tool("cygpath", """\
case $2 in
  'C:/FPC tools') echo "$RUNNER_TEMP/FPC tools" ;;
  *) echo "$2" ;;
esac
""")

        (self.root / "System32").mkdir()
        self.tool("System32/tar.exe", r"""
# Check the native ZIP invocation independently of the host's tar version.
case $1 in
  -tf) unzip -Z1 "$2" | awk '{printf "%s\r\n", $0}' ;;
  -xf) test "$3" = -C && unzip -qq "$2" "$5" -d "$4" ;;
  *) exit 2 ;;
esac
""")

    def tool(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/bash\nset -eu\n" + body)
        path.chmod(0o755)

    def install(self, success=True, **env):
        result = subprocess.run(
            ["bash", SCRIPT], cwd=self.root, text=True,
            env={**self.env, **env}, capture_output=True, timeout=10,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(self.paths.exists())
            self.assertFalse(self.environment.exists())
        return result.stderr

    def release(self, platform="linux-x64", reported=VERSION, member=None, code=0):
        base = f"lwpt-{VERSION}-{platform}"
        windows = platform.startswith("windows")
        name = "lwpt.exe" if windows else "lwpt"
        archive = self.root / (base + (".zip" if windows else ".tar.gz"))
        binary = (f'#!/bin/bash\n[ "$1" = --version ] || exit 3\n'
                  f'echo "lwpt {reported}"\nexit {code}\n').encode()
        path = member or f"{base}/{name}"
        if windows:
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr(path, binary)
                z.writestr(f"{base}/README.md", "other content")
        else:
            with tarfile.open(archive, "w:gz") as tar:
                info = tarfile.TarInfo(path)
                info.size = len(binary)
                tar.addfile(info, io.BytesIO(binary))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        self.checksums.write_bytes(
            f"{'0'*64}  unused.zip\r\n{digest}  {archive.name}\r\n".encode()
        )
        return archive

    def test_runner_mapping_and_downloads(self):
        for system, arch, target, platform in [
            ("Linux", "X64", "", "linux-x64"),
            ("Linux", "ARM64", "", "linux-arm64"),
            ("macOS", "X64", "", "macos-x64"),
            ("macOS", "ARM64", "", "macos-arm64"),
            ("Windows", "X64", "", "windows-x64"),
            ("Windows", "X64", "i386-win32", "windows-x86"),
            ("Windows", "X86", "", "windows-x86"),
        ]:
            with self.subTest(os=system, arch=arch, target=target):
                archive = self.release(platform)
                self.install(RUNNER_OS=system, RUNNER_ARCH=arch, INPUT_WINDOWS_TARGET=target)
                url = f"https://github.com/frostney/lwpt/releases/download/{VERSION}/"
                self.assertEqual(self.calls.read_text().splitlines(),
                                 [url + self.checksums.name, url + archive.name])
                self.calls.unlink()
                binary = "lwpt.exe" if system == "Windows" else "lwpt"
                directory = Path(self.paths.read_text().strip())
                self.assertEqual(list(directory.iterdir()), [directory / binary])
                self.assertFalse(self.environment.exists())
                self.paths.unlink()

    def test_download_that_breaks_off_is_tried_again(self):
        self.release()
        root, requests = self.root, []

        class Server(BaseHTTPRequestHandler):
            def do_GET(self):
                content = (root / self.path[1:]).read_bytes()
                first = self.path not in requests
                requests.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                # the connection closes in the middle of each file's first answer
                self.wfile.write(content[:20] if first else content)

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Server)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        # curl itself, with the release's files on the server above
        self.tool("curl", f"""\
url=${{!#}}
exec '{shutil.which("curl")}' "${{@:1:$#-1}}" "http://127.0.0.1:{server.server_port}/${{url##*/}}"
""")
        self.install()
        self.assertEqual(len(requests), 4)

    def test_bad_input_never_downloads(self):
        for version in ["", "latest", "v1.2.3", "1.2", "1.2.3\n", "1.02.3"]:
            self.install(False, INPUT_VERSION=version)
        self.install(False, RUNNER_ARCH="ARM")
        self.install(False, INPUT_WINDOWS_TARGET="i386-win32")
        for target in ["other", "i386-win32:extra"]:
            self.install(False, RUNNER_OS="Windows", INPUT_WINDOWS_TARGET=target)
        self.install(False, RUNNER_OS="Windows", RUNNER_ARCH="X86",
                     INPUT_WINDOWS_TARGET="x86_64-win64")
        self.assertFalse(self.calls.exists())

    def test_missing_duplicate_and_malformed_checksums(self):
        archive = self.release()
        lines = self.checksums.read_text()
        for content in ["", lines + lines, f"abc  {archive.name}", lines + "  ".join(
                ["hash", "unexpected", archive.name])]:
            self.checksums.write_text(content)
            self.install(False)
            self.assertNotIn(str(archive.name), self.calls.read_text())

    def test_bad_download_does_not_run(self):
        self.release().write_bytes(b"changed")
        self.assertIn("checksum mismatch", self.install(False))

    def test_archive_layout_and_version(self):
        self.release(member="elsewhere/lwpt")
        self.assertIn("expected one", self.install(False))
        archive = self.release(code=37)
        self.assertIn(f"version check failed for {archive.name} (exit 37)",
                      self.install(False))
        self.release(reported="0.10.1")
        self.assertIn("expected lwpt", self.install(False))

    def windows_fpc(self, target):
        root = self.root / "FPC tools"
        host = root / "bin/i386-win32"
        host.mkdir(parents=True, exist_ok=True)
        for tool in ("fpc.exe", "ppcrossx64.exe", "instantfpc.exe"):
            (host / tool).touch()
        units = root / "units" / target
        for name in ("rtl rtl-objpas rtl-generics rtl-extra fcl-base fcl-process "
                     "fcl-json fcl-net fcl-web paszlib hash").split():
            (units / name).mkdir(parents=True)
        return units

    def test_windows_compilers(self):
        host = self.root / "FPC tools/bin/i386-win32"
        for target in ("i386-win32", "x86_64-win64"):
            self.windows_fpc(target)
        for target, asset, compiler in [
            ("i386-win32", "windows-x86", "fpc.exe"),
            ("x86_64-win64", "windows-x64", "ppcrossx64.exe"),
        ]:
            with self.subTest(target=target):
                self.release(asset)
                self.install(RUNNER_OS="Windows", INPUT_WINDOWS_TARGET=target,
                             INPUT_WINDOWS_FPC_ROOT="C:/FPC tools")
                lines = self.environment.read_text().splitlines()
                self.assertEqual(len(lines), 3)
                values = dict(x.split("=", 1) for x in lines)
                self.assertEqual(values["LWPT_FPC"], str(host / compiler))
                self.assertEqual(values["LWPT_INSTANTFPC"], str(host / "instantfpc.exe"))
                self.assertEqual(self.paths.read_text().splitlines()[0], str(host))
                units = self.root / "FPC tools/units" / target
                self.assertCountEqual(values["LWPT_FPC_UNIT_PATHS"].split(";"),
                                      [str(path) for path in units.iterdir()])
                self.paths.unlink()
                self.environment.unlink()

    def test_no_mixed_target_fallback(self):
        self.release("windows-x64")
        self.windows_fpc("i386-win32")
        (self.windows_fpc("x86_64-win64") / "fcl-json").rmdir()
        error = self.install(False, RUNNER_OS="Windows", INPUT_WINDOWS_FPC_ROOT="C:/FPC tools")
        self.assertIn("missing x86_64-win64 unit directory", error)
        self.assertIn("x86_64-win64/fcl-json", error)

    def test_invalid_windows_root(self):
        for root in ["relative", "C:/FPC tools\nnew", "C:/FPC;tools", "C:/FPC\rtools"]:
            error = self.install(False, RUNNER_OS="Windows", INPUT_WINDOWS_FPC_ROOT=root)
            self.assertIn("windows-fpc-root must be an absolute Windows drive path", error)
        self.assertFalse(self.calls.exists())

    def test_only_win64_requires_the_cross_compiler(self):
        self.release("windows-x86")
        self.windows_fpc("i386-win32")
        self.windows_fpc("x86_64-win64")
        tool = self.root / "FPC tools/bin/i386-win32/ppcrossx64.exe"
        tool.unlink()
        self.install(RUNNER_OS="Windows", INPUT_WINDOWS_TARGET="i386-win32",
                     INPUT_WINDOWS_FPC_ROOT="C:/FPC tools")
        self.assertIn("fpc.exe", self.environment.read_text())
        self.paths.unlink()
        self.environment.unlink()
        self.release("windows-x64")
        error = self.install(False, RUNNER_OS="Windows", INPUT_WINDOWS_TARGET="x86_64-win64",
                             INPUT_WINDOWS_FPC_ROOT="C:/FPC tools")
        self.assertIn(f"missing {tool}", error)

    def test_missing_compiler_tools(self):
        self.release("windows-x86")
        self.windows_fpc("i386-win32")
        host = self.root / "FPC tools/bin/i386-win32"
        for tool in ["instantfpc.exe", "fpc.exe"]:
            (host / tool).unlink()
            error = self.install(False, RUNNER_OS="Windows", INPUT_WINDOWS_TARGET="i386-win32",
                                 INPUT_WINDOWS_FPC_ROOT="C:/FPC tools")
            self.assertIn(f"missing {host / tool}", error)
            (host / tool).touch()
