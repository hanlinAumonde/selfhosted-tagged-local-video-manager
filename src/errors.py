class VideoNotFoundError(Exception):
    def __init__(self, video_id: str):
        self.video_id = video_id
        super().__init__(f"Video with ID {video_id} not found")


class VideoFileNotFoundError(Exception):
    """The video record exists but its file is no longer in storage."""

    def __init__(self, path: str):
        self.path = path
        super().__init__(f"Video file not found: {path}")


class InvalidRangeError(Exception):
    """A Range request that starts or ends past the end of the file."""

    def __init__(self, file_size: int):
        # A 416 must say how large the file is, so the client can ask again.
        self.file_size = file_size
        super().__init__(f"Requested range is outside a file of {file_size} bytes")


class InvalidPathError(Exception):
    def __init__(self, path: str):
        self.path = path
        super().__init__(f"Invalid path: {path}")


class FileBrowseError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(f"File browse error: {message}")

class DatabaseOperationError(Exception):
    def __init__(self, operation: str, details: str):
        self.operation = operation
        self.details = details
        super().__init__(f"Database operation '{operation}' failed: {details}")

class InputValidationError(Exception):
    def __init__(self, field: str, issue: str):
        self.field = field
        self.issue = issue
        super().__init__(f"Input validation error on field '{field}': {issue}")

class _MigrationCancelled(Exception):
    pass

class AuthenticationFailedError(Exception):
    """A username and password that do not match. Deliberately the same for an unknown
    username, so the answer does not tell which of the two was wrong."""

    def __init__(self):
        super().__init__("Invalid username or password")


class IncorrectPasswordError(Exception):
    """A logged-in user confirming a change with the wrong current password. Unlike a failed
    login it can say which field was wrong: the caller already proved who they are."""

    def __init__(self):
        super().__init__("Current password is incorrect")


class NotAuthenticatedError(Exception):
    """A request that needs a logged-in user and carries no live session."""

    def __init__(self):
        super().__init__("Not logged in")


class PermissionDeniedError(Exception):
    """A logged-in user asking for something their role does not allow."""

    def __init__(self):
        super().__init__("Permission denied")


class AuthUnavailableError(Exception):
    """The session store did not answer, so nobody can be authenticated. Never treated as
    "logged out": that would send a working user to the login page over a Redis blip."""

    def __init__(self):
        super().__init__("Authentication is temporarily unavailable")


class UserNotFoundError(Exception):
    def __init__(self, username: str):
        self.username = username
        super().__init__(f"User '{username}' not found")
