"""One-line logs. Never pass arguments, message bodies or tokens to these."""

import time


def log(message: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {message}", flush=True)


def error_name(e: BaseException) -> str:
    """The error types only: messages can echo addresses or tokens."""
    if isinstance(e, BaseExceptionGroup):
        return ", ".join(error_name(x) for x in e.exceptions)
    return type(e).__name__
