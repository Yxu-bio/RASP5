"""Cancellation shared by one analysis worker and its engine subprocesses."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import threading

from infrastructure.process_launch import no_console_creationflags


class AnalysisCancelled(InterruptedError):
    pass


_local = threading.local()


def check_cancelled():
    token = getattr(_local, "token", None)
    if token is not None:
        token.check()


@contextmanager
def cancellation_scope(token):
    previous = getattr(_local, "token", None)
    _local.token = token
    try:
        yield
    finally:
        _local.token = previous


def terminate_process_tree(process):
    job = getattr(process, "_rasp_job", None)
    if job is not None:
        job.terminate()
        process.wait()
        return
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            [str(Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"),
             "/PID", str(process.pid), "/T", "/F"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=no_console_creationflags(), timeout=15, check=False)
    if process.poll() is None:
        process.kill()
    process.wait()


class CancellationToken:
    def __init__(self):
        self.event = threading.Event()
        self._lock = threading.Lock()
        self._processes = []
        self._reaper = None
        self._closed = False

    def check(self):
        if self.event.is_set():
            raise AnalysisCancelled("Analysis cancelled by the user. Partial files and logs were kept.")

    def popen(self, *args, **kwargs):
        with self._lock:
            self.check()
            job = None
            process = None
            try:
                flags = kwargs.pop("creationflags", 0)
                if os.name == "nt":
                    from infrastructure.windows_process_job import WindowsProcessJob
                    job = WindowsProcessJob()
                    flags |= 0x4  # CREATE_SUSPENDED until assigned to the job
                process = subprocess.Popen(*args, creationflags=no_console_creationflags(flags), **kwargs)
                if job is not None:
                    process._rasp_job = job
                    job.attach_and_resume(process)
            except BaseException:
                if job is not None:
                    job.close()
                if process is not None:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
                raise
            # Exited parents may still own running descendants in their job.
            self._processes.append(process)
            return process

    def cancel(self):
        # Process-tree termination may take time; never block the GUI thread.
        with self._lock:
            if self.event.is_set():
                return
            self.event.set()
            if self._closed:
                return
            self._reaper = threading.Thread(target=self._stop_processes, daemon=True)
            self._reaper.start()

    def _stop_processes(self):
        with self._lock:
            processes = list(self._processes)
        for process in processes:
            try:
                terminate_process_tree(process)
            except (OSError, subprocess.TimeoutExpired):
                job = getattr(process, "_rasp_job", None)
                if job is not None:
                    job.close()
                if process.poll() is None:
                    process.kill()
                    process.wait()

    def wait_for_cleanup(self):
        with self._lock:
            reaper = self._reaper
        if reaper is not None:
            reaper.join()

    def close(self):
        with self._lock:
            self._closed = True
        self.wait_for_cleanup()
        for process in self._processes:
            job = getattr(process, "_rasp_job", None)
            if job is not None:
                job.close()


def cancellable_popen(*args, **kwargs):
    token = getattr(_local, "token", None)
    if token is not None:
        return token.popen(*args, **kwargs)
    return subprocess.Popen(*args, creationflags=no_console_creationflags(kwargs.pop("creationflags", 0)), **kwargs)


def cancellable_run(*args, input=None, timeout=None, check=False, capture_output=False, **kwargs):
    if input is not None:
        if kwargs.get("stdin") is not None:
            raise ValueError("stdin and input cannot both be supplied")
        kwargs["stdin"] = subprocess.PIPE
    if capture_output:
        if kwargs.get("stdout") is not None or kwargs.get("stderr") is not None:
            raise ValueError("capture_output cannot be combined with stdout/stderr")
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with cancellable_popen(*args, **kwargs) as process:
        try:
            stdout, stderr = process.communicate(input=input, timeout=timeout)
        except BaseException:
            terminate_process_tree(process)
            process.communicate()
            raise
        # Return captured output so engine adapters can retain partial logs.
        result = subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)
        if check:
            result.check_returncode()
        return result


class CancellableThreadPoolExecutor(ThreadPoolExecutor):
    """Carry the owning worker's cancellation into its existing parallel jobs."""
    def submit(self, fn, *args, **kwargs):
        token = getattr(_local, "token", None)

        def invoke():
            with cancellation_scope(token):
                check_cancelled()
                result = fn(*args, **kwargs)
                check_cancelled()
                return result

        check_cancelled()
        return super().submit(invoke)
