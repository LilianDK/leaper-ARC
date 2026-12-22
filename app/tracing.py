"""Optionales Langfuse-Tracing. Ohne Keys ist alles ein No-Op, die App läuft unverändert."""
import logging
from contextlib import contextmanager

import config

log = logging.getLogger("leaper.tracing")
_client = None

if config.TRACING_ENABLED:
    try:
        from langfuse import Langfuse

        _client = Langfuse(
            public_key=config.LANGFUSE_PUBLIC_KEY,
            secret_key=config.LANGFUSE_SECRET_KEY,
            base_url=config.LANGFUSE_BASE_URL,
            environment=config.LANGFUSE_ENVIRONMENT,
            release="leaper-ARC",
        )
    except Exception as exc:  # Tracing darf die App nie blockieren
        log.warning("Langfuse konnte nicht initialisiert werden: %s", exc)
        _client = None


def enabled() -> bool:
    return _client is not None


def visible(value):
    """Inhalte nur übertragen, wenn LANGFUSE_LOG_CONTENT=true."""
    return value if config.LANGFUSE_LOG_CONTENT else "[ausgeblendet]"


class _NoOp:
    def update(self, **_):
        return self


@contextmanager
def as_user(name: str):
    """Alles darin in Langfuse diesem Nutzer zuordnen (Ansicht „Users“)."""
    if _client is None:
        yield
        return
    from langfuse import propagate_attributes

    with propagate_attributes(user_id=name):
        yield


@contextmanager
def observe(name: str, as_type: str = "span", **kwargs):
    if _client is None:
        yield _NoOp()
        return
    try:
        cm = _client.start_as_current_observation(name=name, as_type=as_type, **kwargs)
        obs = cm.__enter__()
    except Exception as exc:
        log.warning("Langfuse-Span '%s' fehlgeschlagen: %s", name, exc)
        yield _NoOp()
        return
    try:
        yield obs
    except BaseException as exc:
        try:
            # Fehlertexte können eingegebene Werte enthalten. Die Ausnahme selbst nicht weitergeben,
            # sonst schreibt der Tracer Text und Stacktrace trotzdem mit.
            obs.update(level="ERROR", status_message=str(exc)[:500] if config.LANGFUSE_LOG_CONTENT else type(exc).__name__)
        finally:
            cm.__exit__(None, None, None)
        raise
    else:
        cm.__exit__(None, None, None)


@contextmanager
def traced(name: str, user, **metadata):
    """Ein Trace je Aktion: wer, was, wie lange, Fehler. Werte nur mit LANGFUSE_LOG_CONTENT=true."""
    content = metadata.pop("content", None)
    with (as_user(user.name),
          observe(name, input=visible(content) if content is not None else None,
                          metadata={"role": user.role, **metadata}) as span):
        yield span


def flush():
    if _client is not None:
        try:
            _client.flush()
        except Exception as exc:
            log.warning("Langfuse-Flush fehlgeschlagen: %s", exc)
