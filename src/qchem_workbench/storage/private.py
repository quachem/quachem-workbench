"""Files that only the current user can read or change.

`write_private_file` creates the file under a temporary name with an access list that admits
only the current user (mode 0600 on POSIX; on Windows an access list that grants the user alone
full control, with no inherited entries), fills it, flushes it to disk and renames it into
place, so the content is private from its first byte. `read_private_file` checks, on the same
open handle that it reads, that the file is a regular file that the current user owns and that
only the current user can access, so the file cannot be swapped between the check and the read.

On Windows the check reads the owner and every access-list entry as binary SIDs and turns each
into its numeric text form (S-1-...). It never compares SDDL text, because SDDL writes some SIDs
as two-letter aliases: the built-in Administrator account (RID 500), which GitHub's Windows
runners and many single-user machines use, is written `LA` rather than its SID.
`check_windows_security` holds the rule and runs on every platform with literal SIDs.

The service's token and sign-in page (service/auth.py, service/signin.py), the workbench's
known_hosts file (remote/hostkeys.py) and the PubChem cache use these helpers.
"""

import errno
import os
import secrets
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ADVICE = ". Check the file, then delete it so the workbench can make a private one."


class UnsafePrivateFile(Exception):
    """A private file that others could read or replace, or that the user does not own."""


@dataclass(frozen=True)
class AccessEntry:
    """One entry of a Windows access list: `kind` is "allow", "deny" or "other" (an object,
    callback or audit entry), and `sid` is the trustee's SID in S-1-... form ("" for "other")."""

    kind: str
    sid: str


@dataclass(frozen=True)
class WindowsSecurity:
    """The owner and access list of a Windows file. `entries` is None for a null access list,
    which grants everyone full access."""

    owner: str
    entries: tuple[AccessEntry, ...] | None


def check_windows_security(security: WindowsSecurity, *, user_sid: str,
                           default_owner_sid: str, path: Path) -> None:
    """Accept a Windows file as private only when the current user or the process's default
    owner owns it, and its access list holds at least one entry and nothing but allow entries
    for the current user.

    `default_owner_sid` is the owner that this process gives to the objects it creates (the
    token's TokenOwner). It is the user's own SID on a normal account and BUILTIN\\Administrators
    in an elevated administrator's process, where Windows makes the group the owner of new
    objects by default. An owner of that kind cannot read the file through ownership alone, since
    the access list still admits only the user, and its members can take any file in any case.
    A null access list, an empty one, a deny entry and any entry for another trustee are refused.
    """
    if security.owner not in (user_sid, default_owner_sid):
        raise UnsafePrivateFile(f"{path} is not owned by the current user")
    if security.entries is None:
        raise UnsafePrivateFile(f"{path} has no access list, which grants everyone access")
    if not security.entries:
        raise UnsafePrivateFile(f"{path} has an empty access list")
    for entry in security.entries:
        if entry.kind != "allow" or entry.sid != user_sid:
            raise UnsafePrivateFile(f"{path} grants access to more than the current user")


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

    class _AceHeader(ctypes.Structure):
        _fields_ = [("AceType", ctypes.c_ubyte), ("AceFlags", ctypes.c_ubyte),
                    ("AceSize", wintypes.WORD)]

    class _AclSizeInformation(ctypes.Structure):
        _fields_ = [("AceCount", wintypes.DWORD), ("AclBytesInUse", wintypes.DWORD),
                    ("AclBytesFree", wintypes.DWORD)]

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
        wintypes.HANDLE, ctypes.c_int, wintypes.DWORD, _PVOID, _PVOID, _PVOID, _PVOID,
        ctypes.POINTER(_PVOID)]
    _advapi32.GetSecurityInfo.restype = wintypes.DWORD
    _advapi32.GetSecurityDescriptorOwner.argtypes = [_PVOID, ctypes.POINTER(_PVOID),
                                                     ctypes.POINTER(wintypes.BOOL)]
    _advapi32.GetSecurityDescriptorDacl.argtypes = [_PVOID, ctypes.POINTER(wintypes.BOOL),
                                                    ctypes.POINTER(_PVOID),
                                                    ctypes.POINTER(wintypes.BOOL)]
    _advapi32.GetAclInformation.argtypes = [_PVOID, _PVOID, wintypes.DWORD, ctypes.c_int]
    _advapi32.GetAce.argtypes = [_PVOID, wintypes.DWORD, ctypes.POINTER(_PVOID)]

    _TOKEN_QUERY = 0x0008
    _TOKEN_USER = 1
    _TOKEN_OWNER = 4
    _SDDL_REVISION_1 = 1
    _SE_FILE_OBJECT = 1
    _OWNER_AND_DACL = 0x1 | 0x4
    _ACL_SIZE_INFORMATION = 2
    _ACCESS_ALLOWED_ACE_TYPE = 0
    _ACCESS_DENIED_ACE_TYPE = 1
    _ACE_SID_OFFSET = 8  # ACE_HEADER (4 bytes) and ACCESS_MASK (4 bytes) precede SidStart
    _GENERIC_WRITE = 0x40000000
    _CREATE_NEW = 1
    _FILE_ATTRIBUTE_NORMAL = 0x80
    _INVALID_HANDLE = _PVOID(-1).value

    def _sid_text(sid) -> str:
        """A binary SID in its numeric text form, such as S-1-5-21-..."""
        text = wintypes.LPWSTR()
        if not _advapi32.ConvertSidToStringSidW(sid, ctypes.byref(text)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return text.value
        finally:
            _kernel32.LocalFree(ctypes.cast(text, _PVOID))

    def _token_sid(information_class: int) -> str:
        """The SID that the process token holds for `information_class` (TokenUser or
        TokenOwner); both structures start with a pointer to the SID."""
        process_token = wintypes.HANDLE()
        if not _advapi32.OpenProcessToken(_kernel32.GetCurrentProcess(), _TOKEN_QUERY,
                                          ctypes.byref(process_token)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            size = wintypes.DWORD()
            _advapi32.GetTokenInformation(process_token, information_class, None, 0,
                                          ctypes.byref(size))
            buffer = ctypes.create_string_buffer(size.value)
            if not _advapi32.GetTokenInformation(process_token, information_class, buffer,
                                                 size, ctypes.byref(size)):
                raise ctypes.WinError(ctypes.get_last_error())
            return _sid_text(ctypes.cast(buffer, ctypes.POINTER(_PVOID))[0])
        finally:
            _kernel32.CloseHandle(process_token)

    def _current_sid() -> str:
        """The current user's SID in string form, such as S-1-5-21-..."""
        return _token_sid(_TOKEN_USER)

    def _default_owner_sid() -> str:
        """The SID that this process makes the owner of the objects it creates."""
        return _token_sid(_TOKEN_OWNER)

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

    def _descriptor_security(descriptor) -> WindowsSecurity:
        """The owner and access list of a security descriptor, with every SID in S-1-... form."""
        owner, defaulted = _PVOID(), wintypes.BOOL()
        if not _advapi32.GetSecurityDescriptorOwner(descriptor, ctypes.byref(owner),
                                                    ctypes.byref(defaulted)):
            raise ctypes.WinError(ctypes.get_last_error())
        present, dacl = wintypes.BOOL(), _PVOID()
        if not _advapi32.GetSecurityDescriptorDacl(descriptor, ctypes.byref(present),
                                                   ctypes.byref(dacl), ctypes.byref(defaulted)):
            raise ctypes.WinError(ctypes.get_last_error())
        owner_text = _sid_text(owner) if owner.value else ""
        if not present or not dacl.value:
            return WindowsSecurity(owner_text, None)
        size = _AclSizeInformation()
        if not _advapi32.GetAclInformation(dacl, ctypes.byref(size), ctypes.sizeof(size),
                                           _ACL_SIZE_INFORMATION):
            raise ctypes.WinError(ctypes.get_last_error())
        entries = []
        for index in range(size.AceCount):
            ace = _PVOID()
            if not _advapi32.GetAce(dacl, index, ctypes.byref(ace)):
                raise ctypes.WinError(ctypes.get_last_error())
            kind = ctypes.cast(ace, ctypes.POINTER(_AceHeader))[0].AceType
            if kind in (_ACCESS_ALLOWED_ACE_TYPE, _ACCESS_DENIED_ACE_TYPE):
                sid = _sid_text(_PVOID(ace.value + _ACE_SID_OFFSET))
                entries.append(AccessEntry(
                    "allow" if kind == _ACCESS_ALLOWED_ACE_TYPE else "deny", sid))
            else:
                entries.append(AccessEntry("other", ""))
        return WindowsSecurity(owner_text, tuple(entries))

    def _sddl_security(sddl: str) -> WindowsSecurity:
        """The owner and access list that an SDDL string describes, read through the same code
        as a file's (used by the tests to show that aliases such as BA come back as SIDs)."""
        descriptor = _PVOID()
        if not _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                sddl, _SDDL_REVISION_1, ctypes.byref(descriptor), None):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return _descriptor_security(descriptor)
        finally:
            _kernel32.LocalFree(descriptor)

    def _open_file_security(handle: int) -> WindowsSecurity:
        """The owner and access list of an open file."""
        descriptor = _PVOID()
        status = _advapi32.GetSecurityInfo(handle, _SE_FILE_OBJECT, _OWNER_AND_DACL, None, None,
                                           None, None, ctypes.byref(descriptor))
        if status:
            raise ctypes.WinError(status)
        try:
            return _descriptor_security(descriptor)
        finally:
            _kernel32.LocalFree(descriptor)

    def _check_open_file(fd: int, path: Path) -> None:
        security = _open_file_security(msvcrt.get_osfhandle(fd))
        check_windows_security(security, user_sid=_current_sid(),
                               default_owner_sid=_default_owner_sid(), path=path)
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
    regular file that the current user owns and that only the current user can access. Nothing
    is opened twice, so the file cannot be swapped between the check and the read. `advice`
    follows the reason in the message of an UnsafePrivateFile error."""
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
