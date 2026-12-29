#: Bytes read or written per step when a file is streamed rather than loaded whole.
STREAM_CHUNK_SIZE = 1024 * 1024

#: Characters that would make a new directory name address something other than a single
#: child of the directory the user is looking at.
NAME_SEPARATORS = ("/", "\\")

#: Folders the operating system, a NAS or a tool keeps for itself. Never offered as a place
#: to move files to, and never created by a user. Compared casefolded: Windows itself is
#: not consistent about the case of its recycle bin.
SYSTEM_DIRECTORY_NAMES = frozenset({
    "system volume information",
    "$recycle.bin",
    "recycler",
    "lost+found",
    "@eadir",
    "#recycle",
    ".git",
    ".trash",
})

#: First characters that mark a folder as hidden by convention. Ordinary folders use them
#: too, so unlike the names above ``hidden_directory_exceptions`` can let one through.
HIDDEN_DIRECTORY_PREFIXES = (".", "$", "@")

#: Top-level folder of stored thumbnails inside the thumbnail storage.
THUMBNAIL_KEY_PREFIX = "thumbnails"
