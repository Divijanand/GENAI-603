"""Guard rails for running code we did not write: no network, no new programs,
no ctypes, and no files outside the temporary folder (Python's own libraries
may be read). Copied into that folder and switched on before the code is loaded.

This stops accidents and simple snooping. It runs inside the same Python, so it
is NOT a sandbox and a determined attacker can get around it.
"""
import os
import site
import sys


def install(folder):
    def real(path):
        return os.path.normcase(os.path.realpath(path))

    inside = real(folder)
    libraries = tuple({real(p) for p in
                       [sys.prefix, sys.base_prefix, sys.exec_prefix, site.getusersitepackages()]})
    devices = {os.path.normcase(os.devnull), "nul", r"\\.\nul"}

    def within(path, root):
        return path == root or path.startswith(root + os.sep)

    def check(path, writing):
        if path is None or isinstance(path, int):  # already-open file descriptor
            return
        path = os.fsdecode(path)
        if os.path.normcase(path) in devices:
            return
        full = real(path)
        if within(full, inside) or (not writing and any(within(full, r) for r in libraries)):
            return
        raise PermissionError(f"blocked: this code may not {'change' if writing else 'read'} {path}")

    banned = ("socket.", "subprocess.", "os.system", "os.exec", "os.spawn", "os.posix_spawn",
              "os.startfile", "os.fork", "os.kill", "ctypes.", "winreg.", "_winapi.CreateProcess",
              "webbrowser.")
    changes = ("os.remove", "os.rmdir", "os.rename", "os.mkdir", "os.chmod", "os.truncate",
               "shutil.rmtree", "os.link", "os.symlink")
    write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    busy = [False]

    def hook(event, args):
        if busy[0]:
            return
        busy[0] = True
        try:
            if event == "open":
                path, mode, flags = args
                writing = (any(c in mode for c in "wax+") if isinstance(mode, str)
                           else bool((flags or 0) & write_flags))
                check(path, writing)
            elif event.startswith(banned):
                raise PermissionError(f"blocked: this code may not use {event}")
            elif event in changes:
                check(args[0], True)
                if event in ("os.rename", "os.link", "os.symlink"):
                    check(args[1], True)
            elif event == "import" and args[0].split(".")[0] in ("ctypes", "_ctypes"):
                raise PermissionError("blocked: this code may not import ctypes")
        finally:
            busy[0] = False

    sys.addaudithook(hook)
