#: Second key segment, after the configured prefix, of each kind of thing kept in Redis.
#: Each kind has its own, so a scan over one can never reach another.
CACHE_NAMESPACE = "cache"
TASK_NAMESPACE = "task"
QUEUE_NAMESPACE = "queue"
SESSION_NAMESPACE = "session"
#: A set per user listing their session keys, so they can all be revoked at once.
USER_SESSIONS_NAMESPACE = "user-sessions"

#: Last segment of a task's progress channel.
PROGRESS_CHANNEL = "progress"

#: Appended to a queue's name to name the consumer group its worker reads with.
#: Deployed names: changing it strands the messages already queued.
CONSUMER_GROUP_SUFFIX = "-worker"
