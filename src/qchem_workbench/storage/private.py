"""Files that only the current user can read or change.

`write_private_file` creates the file under a temporary name with an access list that admits
only the current user (mode 0600 on POSIX; on Windows an access list that grants the user alone
full control, with no inherited entries), fills it, flushes it to disk and renames it into
place, so the content is private from its first byte. `read_private_file` checks, on the same
open handle that it reads, that the file is a regular file that only the current user owns and
can access, so the file cannot be swapped between the check and the read.

The service's token and sign-in page (service/auth.py, service/signin.py) and the workbench's
known_hosts file (remote/hostkeys.py) use these helpers.
"""

import errno
import os
import re
import secrets
import stat
import sys
from pathlib import Path

DEFAULT_ADVICE = ". Check the file, then delete it so the workbench can make a private one."


class UnsafePrivateFile(Exception):
    """A private file that others could read or replace, or that the user does not own."""


if sys.platform == "win32":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _PVOID = ctypes.c_void_p

    class _SecurityAttributes(ctypes.Structure):
        _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", _PVOID),
                    ("bInheritHandle", wintypes.BOOL)]

    _kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    _kernel32.LocalFree.argtypes = [_PVOID]
    _kernel32.LocalFree.restype = _PVOID
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      ctypes.POINTER(_SecurityAttributes), wintypes.DWORD,
                                      wintypes.DWORD, wintypes.HANDLE]
    _kernel32.CreateFileW.restype = wintypes.HANDLE
    _advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                           ctypes.POINTER(wintypes.HANDLE)]
    _advapi32.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, _PVOID,
                                              wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    _advapi32.ConvertSidToStringSidW.argtypes = [_PVOID, ctypes.POINTER(wintypes.LPWSTR)]
    _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_PVOID), _PVOID]
    _advapi32.GetSecurityInfo.argtypes = [
        wintypes.HANDLE, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(_PVOID), _PVOID,
        ctypes.POINTER(_PVOID), _PVOID, ctypes.POINTER(_PVOID)]
    _advapi32.GetSecurityInfo.restype = wintypes.DWORD
    _advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        _PVOID, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(wintypes.LPWSTR), _PVOID]

    _TOKEN_QUERY = 0x0008
    _TOKEN_USER = 1
    _SDDL_REVISION_1 = 1
    _SE_FILE_OBJECT = 1
    _OWNER_AND_DACL = 0x1 | 0x4
    _GENERIC_WRITE = 0x40000000
    _CREATE_NEW = 1
    _FILE_ATTRIBUTE_NORMAL = 0x80
    _INVALID_HANDLE = _PVOID(-1).value

    def _current_sid() -> str:
        """The current user's SID in string form, such as S-1-5-21-..."""
        process_token = wintypes.HANDLE()
        if not _advapi32.OpenProcessToken(_kernel32.GetCurrentProcess(), _TOKEN_QUERY,
                                          ctypes.byref(process_token)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            size = wintypes.DWORD()
            _advapi32.GetTokenInformation(process_token, _TOKEN_USER, None, 0,
                                          ctypes.byref(size))
            buffer = ctypes.create_string_buffer(size.value)
            if not _advapi32.GetTokenInformation(process_token, _TOKEN_USER, buffer, size,
                                                 ctypes.byref(size)):
                raise ctypes.WinError(ctypes.get_last_error())
            sid = ctypes.cast(buffer, ctypes.POINTER(_PVOID))[0]
            text = wintypes.LPWSTR()
            if not _advapi32.ConvertSidToStringSidW(sid, ctypes.byref(text)):
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                return text.value
            finally:
                _kernel32.LocalFree(ctypes.cast(text, _PVOID))
        finally:
            _kernel32.CloseHandle(process_token)

    def _create_exclusive(path: Path):
        """Create `path` for writing, failing if it exists, with an access list that grants
        full control to the current user alone and no inherited entries (SDDL "P")."""
        sid = _current_sid()
        descriptor = _PVOID()
        if not _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                f"O:{sid}D:P(A;;FA;;;{sid})", _SDDL_REVISION_1, ctypes.byref(descriptor), None):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor,
                                             False)
            handle = _kernel32.CreateFileW(str(path), _GENERIC_WRITE, 0, ctypes.byref(attributes),
                                           _CREATE_NEW, _FILE_ATTRIBUTE_NORMAL, None)
            if handle in (None, _INVALID_HANDLE):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            _kernel32.LocalFree(descriptor)
        return os.fdopen(msvcrt.open_osfhandle(handle, os.O_WRONLY), "wb")

    def _open_file_security(handle: int) -> tuple[str, bool]:
        """The SDDL text of the owner and access list of an open file, and whether the file has
        an access list at all (a null access list grants everyone access)."""
        owner, dacl, descriptor = _PVOID(), _PVOID(), _PVOID()
        status = _advapi32.GetSecurityInfo(
            handle, _SE_FILE_OBJECT, _OWNER_AND_DACL, ctypes.byref(owner), None,
            ctypes.byref(dacl), None, ctypes.byref(descriptor))
        if status:
            raise ctypes.WinError(status)
        try:
            text = wintypes.LPWSTR()
            if not _advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                    descriptor, _SDDL_REVISION_1, _OWNER_AND_DACL, ctypes.byref(text), None):
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                return text.value, dacl.value is not None
            finally:
                _kernel32.LocalFree(ctypes.cast(text, _PVOID))
        finally:
            _kernel32.LocalFree(descriptor)

    def _check_open_file(fd: int, path: Path) -> None:
        sddl, has_dacl = _open_file_security(msvcrt.get_osfhandle(fd))
        if not has_dacl:
            raise UnsafePrivateFile(f"{path} has no access list, which grants everyone access")
        check_windows_sddl(sddl, _current_sid(), path)
else:
    def _create_exclusive(path: Path):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        return os.fdopen(fd, "wb")

    def _check_open_file(fd: int, path: Path) -> None:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise UnsafePrivateFile(f"{path} is not a regular file")
        if info.st_uid != os.geteuid():
            raise UnsafePrivateFile(f"{path} is not owned by the current user")
        if info.st_mode & 0o077:
            raise UnsafePrivateFile(f"{path} can be read or changed by other users")


def check_windows_sddl(sddl: str, sid: str, path: Path) -> None:
    """Accept a security descriptor only when `sid` owns the file and its access list holds at
    least one entry and nothing but allow entries for `sid`. A null access list ("NO_ACCESS_
    CONTROL"), an empty one and any other trustee or a deny entry are refused. Pure text, so it is
    tested on every platform."""
    owner = re.match(r"O:([^G:D]+)", sddl)
    if owner is None or owner.group(1) != sid:
        raise UnsafePrivateFile(f"{path} is not owned by the current user")
    dacl = sddl.partition("D:")[2]
    if not dacl or "NO_ACCESS_CONTROL" in dacl:
        raise UnsafePrivateFile(f"{path} has no access list, which grants everyone access")
    entries = re.findall(r"\(([^)]*)\)", dacl)
    if not entries:
        raise UnsafePrivateFile(f"{path} has an empty access list")
    for entry in entries:
        kind, _, _, _, _, trustee = (entry.split(";") + [""] * 6)[:6]
        if kind != "A" or trustee != sid:
            raise UnsafePrivateFile(f"{path} grants access to more than the current user")


def write_private_file(path: Path, content: str) -> None:
    """Write `content` to `path`, readable by the current user only from its first byte. The file
    is made under a temporary name next to `path`, flushed to disk, and renamed into place."""
    path = Path(path)
    temporary = path.with_name(f"{path.name}.{secrets.token_hex(8)}.tmp")
    try:
        with _create_exclusive(temporary) as fh:
            fh.write(content.encode("utf-8"))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def read_private_file(path: Path, advice: str = DEFAULT_ADVICE) -> str:
    """Read a secret file after checking, on the same open handle that is read, that it is a
    regular file that only the current user owns and can access. Nothing is opened twice, so the
    file cannot be swapped between the check and the read. `advice` follows the reason in the
    message of an UnsafePrivateFile error."""
    path = Path(path)
    if path.is_symlink():
        raise UnsafePrivateFile(f"{path} is a symbolic link" + advice)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise UnsafePrivateFile(f"{path} is a symbolic link" + advice) from None
        raise
    with os.fdopen(fd, "rb") as fh:
        try:
            _check_open_file(fh.fileno(), path)
        except UnsafePrivateFile as error:
            raise UnsafePrivateFile(f"{error}" + advice) from None
        return fh.read().decode("utf-8")


def check_private_file(path: Path) -> None:
    """Raise UnsafePrivateFile unless path is a private file (see read_private_file)."""
    read_private_file(path)
