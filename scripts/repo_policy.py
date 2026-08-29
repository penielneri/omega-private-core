from __future__ import annotations


def publication_allowed(state: dict) -> bool:
    """Publication is allowed only while the lock is on and privacy is true."""
    return state.get('publication_lock') is True and state.get('private') is True
