"""Processes, the same way on Linux and Windows: is a process still running, which boot of the computer this is,
is a program running, a lower priority for test starts, and starting a process that carries on on its own.

Linux keeps the ways Insert Coin has always used (/proc, os.kill(pid, 0), pgrep, os.nice, a new session).
Windows has none of them: os.kill(pid, 0) there sends a Ctrl+C (signal 0 is CTRL_C_EVENT) rather than asking,
so Windows asks the system itself through ctypes (kernel32: OpenProcess, GetExitCodeProcess, GetProcessTimes,
CreateToolhelp32Snapshot, SetPriorityClass; the boot counter Windows keeps in the registry)."""
import os, subprocess, sys

WINDOWS = sys.platform == "win32"
STILL_ACTIVE = 259                              # GetExitCodeProcess: the process hasn't ended
QUERY_LIMITED = 0x1000                          # PROCESS_QUERY_LIMITED_INFORMATION: enough to ask, for any process
BELOW_NORMAL = 0x4000                           # BELOW_NORMAL_PRIORITY_CLASS
NEW_GROUP, NO_WINDOW = 0x200, 0x08000000        # CREATE_NEW_PROCESS_GROUP, CREATE_NO_WINDOW
EPOCH = 116444736000000000                      # 1970-01-01 in FILETIME units (100 ns since 1601)
REUSED_SLACK = 2.0                              # s: a process made this much after the run started isn't the run


def _k32():
    import ctypes
    from ctypes import wintypes as W
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = W.HANDLE; k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    k.GetExitCodeProcess.argtypes = [W.HANDLE, ctypes.POINTER(W.DWORD)]
    k.GetProcessTimes.argtypes = [W.HANDLE] + [ctypes.POINTER(W.FILETIME)] * 4
    k.CloseHandle.argtypes = [W.HANDLE]
    k.CreateToolhelp32Snapshot.restype = W.HANDLE; k.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    k.GetCurrentProcess.restype = W.HANDLE
    k.SetPriorityClass.argtypes = [W.HANDLE, W.DWORD]; k.GetPriorityClass.argtypes = [W.HANDLE]
    return k


def alive(pid, started=None):
    """Windows: is process pid running, and (started = when the run it should be began, time.time()) is it that run
    rather than a later process given the same number? Windows hands out numbers again quickly."""
    import ctypes
    from ctypes import wintypes as W
    try: pid = int(pid)
    except (TypeError, ValueError): return False
    if pid <= 0: return False
    k = _k32()
    h = k.OpenProcess(QUERY_LIMITED, False, pid)
    if not h: return False                                   # no such process (or one we may not even ask about)
    try:
        code = W.DWORD()
        if not k.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != STILL_ACTIVE: return False
        if started is not None:
            made, t = W.FILETIME(), [W.FILETIME() for _ in range(3)]
            if k.GetProcessTimes(h, ctypes.byref(made), *map(ctypes.byref, t)):
                when = ((made.dwHighDateTime << 32 | made.dwLowDateTime) - EPOCH) / 1e7
                if when > float(started) + REUSED_SLACK: return False   # made after the run began: another process
        return True
    finally: k.CloseHandle(h)


def boot_id():
    """This boot of the computer, or None. Linux: the kernel's boot id. Windows: its boot counter."""
    if WINDOWS:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters") as k:
                return f"windows-{winreg.QueryValueEx(k, 'BootId')[0]}"
        except (OSError, ImportError): return None
    try:
        with open("/proc/sys/kernel/random/boot_id") as f: return f.read().strip()
    except OSError: return None


def program_running(name):
    """Is a program called name running (Linux: pgrep -x name; Windows: name.exe, in any case)?"""
    if not WINDOWS:
        try: return subprocess.run(["pgrep", "-x", name], capture_output=True).returncode == 0
        except OSError: return False
    want = name.lower() + ".exe"
    return any(exe.lower() == want for _, exe in _processes())


def _processes():
    """Windows: (process number, .exe name) of every process (a Toolhelp32 snapshot)."""
    import ctypes
    from ctypes import wintypes as W

    class Entry(ctypes.Structure):                           # PROCESSENTRY32W
        _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                    ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", W.LONG), ("dwFlags", W.DWORD),
                    ("szExeFile", W.WCHAR * 260)]
    k = _k32()
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(Entry)]
    snap = k.CreateToolhelp32Snapshot(2, 0)                  # TH32CS_SNAPPROCESS
    if not snap or snap == W.HANDLE(-1).value: return []
    found = []
    try:
        e = Entry(); e.dwSize = ctypes.sizeof(Entry)
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            found.append((e.th32ProcessID, e.szExeFile))
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally: k.CloseHandle(snap)
    return found


def command_lines(skip=()):
    """(process number, its arguments) of every process this user may read, except those in skip.
    Linux: /proc/N/cmdline. Windows: each process's command line (NtQueryInformationProcess, class 60,
    ProcessCommandLineInformation, from Windows 8.1), split the way programs themselves do (CommandLineToArgvW)."""
    if not WINDOWS:
        for d in os.listdir("/proc"):
            if not d.isdigit() or int(d) in skip: continue
            try:
                with open(f"/proc/{d}/cmdline", "rb") as f: args = f.read().decode(errors="replace").split("\0")
            except OSError: continue
            yield int(d), args
        return
    import ctypes
    from ctypes import wintypes as W
    k = _k32()
    nt = ctypes.WinDLL("ntdll")
    nt.NtQueryInformationProcess.restype = ctypes.c_long
    nt.NtQueryInformationProcess.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.ULONG, ctypes.POINTER(W.ULONG)]
    sh = ctypes.WinDLL("shell32")
    sh.CommandLineToArgvW.restype = ctypes.POINTER(W.LPWSTR)
    sh.CommandLineToArgvW.argtypes = [W.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    k.LocalFree.argtypes = [ctypes.c_void_p]

    class Text(ctypes.Structure):                            # UNICODE_STRING
        _fields_ = [("Length", W.USHORT), ("MaximumLength", W.USHORT), ("Buffer", ctypes.c_void_p)]
    for pid, _ in _processes():
        if pid in skip or pid == 0: continue
        h = k.OpenProcess(QUERY_LIMITED, False, pid)
        if not h: continue                                   # another user's or the system's
        try:
            need = W.ULONG(0)
            nt.NtQueryInformationProcess(h, 60, None, 0, ctypes.byref(need))
            if not need.value: continue
            buf = ctypes.create_string_buffer(need.value)
            if nt.NtQueryInformationProcess(h, 60, buf, need, ctypes.byref(need)) != 0: continue
            t = Text.from_buffer(buf)
            if not t.Buffer or not t.Length: continue
            line = ctypes.wstring_at(t.Buffer, t.Length // 2)
        finally: k.CloseHandle(h)
        n = ctypes.c_int(0)
        argv = sh.CommandLineToArgvW(line, ctypes.byref(n))
        if not argv: continue
        try: yield pid, [argv[i] for i in range(n.value)]
        finally: k.LocalFree(argv)


def lower_priority():
    """Windows: this process below normal priority (what os.nice(10) does on Linux). False if it couldn't."""
    k = _k32()
    return bool(k.SetPriorityClass(k.GetCurrentProcess(), BELOW_NORMAL))


def priority_class():
    """Windows: this process's priority class (for the tests)."""
    k = _k32()
    return k.GetPriorityClass(k.GetCurrentProcess())


CONTROL_C_EXIT = 0xC000013A                    # Windows: closed with Ctrl+C or the console's close button, not a crash
WINDOWS_CRASHES = {0xC0000005: "access violation", 0xC000001D: "illegal instruction", 0xC0000094: "divided by zero",
                   0xC00000FD: "stack overflow", 0xC0000374: "heap corruption", 0xC0000409: "stopped itself",
                   0x80000003: "breakpoint"}


def crashed(rc):
    """Did a program that ended with exit code rc crash? Linux: a signal ended it (a negative code, e.g. -11).
    Windows: an exception code (0xC0000005 an access violation...); Windows has no signals."""
    if rc is None: return False
    if not WINDOWS: return rc < 0
    rc &= 0xFFFFFFFF
    return rc != CONTROL_C_EXIT and (rc >= 0xC0000000 or rc == 0x80000003)


def crash_text(rc):
    """How it crashed, for logs and reasons: "signal 11" (Linux), "0xC0000005, access violation" (Windows)."""
    if not WINDOWS: return f"signal {-rc}"
    rc &= 0xFFFFFFFF
    return f"{rc:#010X}".replace("0X", "0x") + (f", {WINDOWS_CRASHES[rc]}" if rc in WINDOWS_CRASHES else "")


def on_its_own():
    """Popen arguments for a process that carries on by itself: after Insert Coin closes, and untouched by Ctrl+C
    or closing the terminal it was started from. Linux: a new session. Windows: a new process group with its own
    hidden console (none of the windows of the programs it starts shows either)."""
    return {"creationflags": NEW_GROUP | NO_WINDOW} if WINDOWS else {"start_new_session": True}
