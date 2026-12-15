
from enum import StrEnum


class Queue(StrEnum):
    """
    One queue per worker process.

    A queue is a deployment fact — which process drains it — so the names are written
    down here, once, and both the web process and the workers take them from here.
    """

    MIGRATION = "migration"