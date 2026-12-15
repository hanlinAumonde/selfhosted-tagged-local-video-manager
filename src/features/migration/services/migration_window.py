class MigrationWindow:
    """
    Which tasks of each migration this worker holds — waiting for a copy slot or running.

    In memory because exactly one worker process drains the migration queue: what it holds
    is all that is held anywhere.
    """
    
    def __init__(self, size: int):
        self._size = size
        self._held: dict[str, set[str]] = {}

    def admit(self, migration_id: str, task_id: str) -> bool:
        """
        Take a place for a task, if the migration has one free.

        :param migration_id: The task's migration.
        :type migration_id: str
        :param task_id: The task being delivered.
        :type task_id: str
        :return: True if the caller now holds the place and must ``release`` it. False if
            the migration is full, or this task is already held — a redelivery, which must
            neither run twice nor free the place its first delivery holds.
        :rtype: bool
        """
        held = self._held.setdefault(migration_id, set())
        if task_id in held or len(held) >= self._size:
            return False
        held.add(task_id)
        return True

    def release(self, migration_id: str, task_id: str) -> None:
        """
        Give back the place a task took with ``admit``. Releasing a task that holds no
        place is a no-op.

        :param migration_id: The task's migration.
        :type migration_id: str
        :param task_id: The task that finished or gave up its place.
        :type task_id: str
        """
        held = self._held.get(migration_id)
        if held is None:
            return
        held.discard(task_id)
        if not held:
            del self._held[migration_id]

    def held(self, migration_id: str) -> set[str]:
        """
        The tasks of a migration holding a place right now.

        :param migration_id: The migration to look at.
        :type migration_id: str
        :return: A copy, so the caller may keep it across later admits and releases.
        :rtype: set[str]
        """
        return set(self._held.get(migration_id, ()))

    def free(self, migration_id: str) -> int:
        """
        How many more tasks of a migration could be admitted now.

        :param migration_id: The migration to look at.
        :type migration_id: str
        :rtype: int
        """
        return self._size - len(self._held.get(migration_id, ()))