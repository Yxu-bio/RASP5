"""Independent Windows supervisor for the frozen 100-tip campaigns."""
import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from infrastructure.process_launch import no_console_creationflags
from infrastructure.task_cancellation import (CancellationToken, cancellation_scope,
    cancellable_popen)


def save(path, data):
    temporary = path.with_suffix(".pending")
    temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(str(path))


@contextmanager
def single_supervisor(root):
    with (root / "background.lock").open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def wait_for_handoff(pid, root, state):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x100000, False, pid)
    if not handle:
        if ctypes.get_last_error() == 87:
            return
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        while True:
            if (root / "BACKGROUND_STOP").exists():
                raise InterruptedError("Background stop requested during handoff")
            result = kernel.WaitForSingleObject(handle, 1000)
            if result == 0:
                return
            if result != 258:
                raise ctypes.WinError(ctypes.get_last_error())
            state["heartbeat_unix"] = time.time()
            save(root / "background-state.json", state)
    finally:
        kernel.CloseHandle(handle)


def execute(command, root, state, token, log_name):
    if (root / "BACKGROUND_STOP").exists():
        token.cancel()
    token.check()
    with (root / log_name).open("ab") as log:
        with cancellable_popen(command, cwd=str(ROOT), stdin=subprocess.DEVNULL,
                stdout=log, stderr=subprocess.STDOUT,
                creationflags=no_console_creationflags()) as process:
            state.update(status="running", child_pid=process.pid, command=command)
            while process.poll() is None:
                state["heartbeat_unix"] = time.time()
                save(root / "background-state.json", state)
                if (root / "BACKGROUND_STOP").exists():
                    token.cancel()
                token.check()
                time.sleep(1)
            if (root / "BACKGROUND_STOP").exists():
                token.cancel()
            token.check()
            return process.returncode


def run(root, python, wait_pid, probe):
    root.mkdir(parents=True, exist_ok=True)
    state = dict(format="rasp5-weave-background-v1", pid=os.getpid(),
                 parent_pid=os.getppid(), started_unix=time.time(), status="starting")
    with single_supervisor(root):
        save(root / "background-state.json", state)
        token = CancellationToken()
        try:
            if wait_pid:
                state.update(status="waiting_for_handoff", previous_shell_pid=wait_pid)
                save(root / "background-state.json", state)
                wait_for_handoff(wait_pid, root, state)
            with cancellation_scope(token):
                if probe:
                    code = execute([str(python), "-B", "-c",
                        "import time; time.sleep(3); print('detached probe passed')"],
                        root, state, token, "probe.log")
                    if code:
                        raise RuntimeError("Detached child probe failed")
                else:
                    for name, multiplier in (("m1", "1"), ("m3", "3"), ("m0p3", "0.3")):
                        campaign = root / ("n100-" + name + "-final")
                        manifest = campaign / "campaign.json"
                        state.update(group=name)
                        if manifest.exists():
                            data = json.loads(manifest.read_text(encoding="utf-8"))
                            if (data.get("status") == "complete" and
                                    data.get("summary", {}).get("processed") == 100):
                                continue
                            cancel = campaign / "CANCEL"
                            if cancel.exists():
                                if not wait_pid or name != "m3":
                                    raise ValueError("Campaign cancellation needs explicit acknowledgement")
                                cancel.rename(campaign / ("CANCEL.handoff-%d" % int(time.time())))
                        command = [str(python), "-B", str(ROOT / "tools/run_weave_study_campaign.py"),
                            "--output", str(campaign), "--multiplier", multiplier]
                        if manifest.exists():
                            command.append("--resume")
                        code = execute(command, root, state, token, "background-" + name + ".log")
                        if code:
                            raise RuntimeError("Campaign %s stopped with exit %d; evidence retained" % (name, code))
                if (root / "BACKGROUND_STOP").exists():
                    token.cancel()
                token.check()
                state.update(status="complete", finished_unix=time.time())
                save(root / "background-state.json", state)
                return 0
        except BaseException as exc:
            token.cancel()
            state.update(status="cancelled" if isinstance(exc, (KeyboardInterrupt, InterruptedError)) else "failed",
                         error=str(exc), finished_unix=time.time())
            save(root / "background-state.json", state)
            return 130 if state["status"] == "cancelled" else 1
        finally:
            token.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--python", required=True)
    parser.add_argument("--wait-pid", type=int)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    root = Path(args.output).resolve()
    if root.drive.upper() != "D:":
        parser.error("All study evidence must stay on D:")
    python = Path(args.python).resolve()
    if python.name.lower() != "python.exe" or not python.is_file():
        parser.error("Supply the same console Python executable used by the frozen campaign")
    return run(root, python, args.wait_pid, args.probe)


if __name__ == "__main__":
    sys.exit(main())
