"""Short-lived private reuse of validated analysis within a browser session."""
from collections import OrderedDict
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

COOKIE = "legal_analysis_session"
TTL = 900
_entries = OrderedDict()
_lock = Lock()


def remember(session, question, language, version, result):
    ref = token_urlsafe(24)
    with _lock:
        while len(_entries) >= 64:
            _entries.popitem(last=False)
        _entries[ref] = (monotonic() + TTL, session, question, language, version, result)
    return ref


def recover(ref, session, question, language, version):
    if not ref or not session:
        return None
    with _lock:
        entry = _entries.get(ref)
        if entry is None:
            return None
        expires, owner, original, original_language, original_version, result = entry
        if expires < monotonic():
            del _entries[ref]
            return None
        if (session, question, language, version) == (owner, original, original_language, original_version):
            return result
        return None

