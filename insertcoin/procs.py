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


def ends_with_me():
    """Popen arguments, Linux: the program is asked to stop (SIGTERM) when Insert Coin ends in any way, even killed
    (prctl PR_SET_PDEATHSIG, Linux's own). Windows ties it once it runs: tie_to_me."""
    if WINDOWS: return {}
    import ctypes, signal
    prctl = ctypes.CDLL(None).prctl                          # looked up here: the child may only make the call
    return {"preexec_fn": lambda: prctl(1, int(signal.SIGTERM), 0, 0, 0)}


def tie_to_me(proc):
    """Windows: that one process, and what it starts from now on, ends when Insert Coin ends in any way (also with
    End task in Task Manager): a job object that Windows closes with its last handle, which only Insert Coin holds.
    Nothing else is touched: a program the player opened is never in the job. Returns the job for untie(), or None
    (Linux, or Windows refused: then the program just stays open, as before)."""
    if not WINDOWS: return None
    import ctypes
    from ctypes import wintypes as W

    class Basic(ctypes.Structure):                           # JOBOBJECT_BASIC_LIMIT_INFORMATION
        _fields_ = [("times", ctypes.c_int64 * 2), ("LimitFlags", W.DWORD), ("sizes", ctypes.c_size_t * 2),
                    ("ActiveProcessLimit", W.DWORD), ("Affinity", ctypes.c_size_t), ("PriorityClass", W.DWORD),
                    ("SchedulingClass", W.DWORD)]

    class Extended(ctypes.Structure):                        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]
    k = _k32()
    k.CreateJobObjectW.restype = W.HANDLE; k.CreateJobObjectW.argtypes = [ctypes.c_void_p, W.LPCWSTR]
    k.SetInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
    k.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
    job = k.CreateJobObjectW(None, None)
    if not job: return None
    limits = Extended(); limits.basic.LimitFlags = 0x2000    # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) \
            and k.AssignProcessToJobObject(job, int(proc._handle)): return job
    k.CloseHandle(job); return None


def untie(job):
    """Give the job back once its program has ended (anything of it still running ends too)."""
    if job: _k32().CloseHandle(job)


def ask_to_close(pid):
    """Windows: ask the visible windows of that one process to close (WM_CLOSE, what Alt + F4 sends). How many."""
    import ctypes
    from ctypes import wintypes as W
    u = ctypes.WinDLL("user32"); asked = []
    Each = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    u.EnumWindows.argtypes = [Each, W.LPARAM]; u.IsWindowVisible.argtypes = [W.HWND]
    u.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
    u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]

    def each(hwnd, _):
        owner = W.DWORD(); u.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and u.IsWindowVisible(hwnd) and u.PostMessageW(hwnd, 0x10, 0, 0): asked.append(hwnd)
        return True
    u.EnumWindows(Each(each), 0)
    return len(asked)
