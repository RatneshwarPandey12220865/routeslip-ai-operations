class StepError(RuntimeError):
    """A step failed and repeating it would fail the same way."""


class TransientError(StepError):
    """A step failed for a reason that may pass: a timeout, a rate limit, a dropped connection."""


class RunCancelled(RuntimeError):
    pass
