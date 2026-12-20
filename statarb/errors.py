"""Domain exceptions."""


class DataFetchError(RuntimeError):
    """A remote source returned an error or unusable payload."""


class InvalidPnLError(ValueError):
    """A daily PnL series passed to the trial logger does not follow ``docs/trials.md``."""


class EngineError(RuntimeError):
    """The C++ engine failed, or ran a config other than the one asked for."""


class MatrixError(ValueError):
    """The trial matrix of one data_hash has misaligned dates, gaps or trials without PnL."""
