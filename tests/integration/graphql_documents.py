# -----------------------------------------------------------------------
# GraphQL documents
# -----------------------------------------------------------------------

BROWSE_DIRECTORY = """
query BrowseDirectory($input: RelativePathInput!) {
  browseDirectory(input: $input) {
    node { id name isDir size lastModifyTime duration author tags { name count } isLocked }
  }
}
"""

SEARCH_VIDEOS = """
query SearchVideos($input: VideoSearchInput!) {
  SearchVideos(input: $input) {
    pagination { size totalCount currentPageNumber }
    videos { id name author loved lovedCount duration tags { name count } seriesName seriesOrder }
  }
}
"""

GET_VIDEO_BY_ID = """
query GetVideoById($videoId: ID!) {
  getVideoById(videoId: $videoId) {
    id name author loved lovedCount introduction tags { name count }
    viewCount duration seriesName seriesOrder isLocked
  }
}
"""

UPDATE_VIDEO_METADATA = """
mutation UpdateVideoMetadata($input: UpdateVideoMetadataInput!) {
  updateVideoMetadata(input: $input) {
    success
    video { id name author loved introduction tags { name count } seriesName seriesOrder }
  }
}
"""

RECORD_VIDEO_VIEW = """
mutation RecordVideoView($videoId: ID!) {
  recordVideoView(videoId: $videoId) {
    success
    video { id viewCount }
  }
}
"""

SET_VIDEO_LOVED = """
mutation SetVideoLoved($videoId: ID!, $loved: Boolean!) {
  setVideoLoved(videoId: $videoId, loved: $loved) { id loved lovedCount }
}
"""

_LIBRARY_PAGE_FIELDS = "pagination { totalCount currentPageNumber } videos { name loved }"

MY_LOVED_VIDEOS = f"""
query MyLovedVideos($input: LibraryPageInput!) {{
  myLovedVideos(input: $input) {{ {_LIBRARY_PAGE_FIELDS} }}
}}
"""

MY_VIEW_HISTORY = f"""
query MyViewHistory($input: LibraryPageInput!) {{
  myViewHistory(input: $input) {{ {_LIBRARY_PAGE_FIELDS} }}
}}
"""

DELETE_VIDEO = """
mutation DeleteVideo($videoId: ID!) {
  deleteVideo(videoId: $videoId) {
    success
    video { id }
  }
}
"""

RANDOM_VIDEOS = """
query RandomVideos($input: RandomVideosInput!) {
  randomVideos(input: $input) { name isLocked }
}
"""

SEARCH_AUTHORS = """
query SearchAuthors($input: AuthorSearchInput!) {
  searchAuthors(input: $input) { pagination { totalCount } authors { name videoCount } }
}
"""

AUTHOR_VIDEOS = """
query AuthorVideos($input: AuthorVideosInput!) {
  authorVideos(input: $input) { pagination { totalCount } videos { id name author } }
}
"""

GET_TOP_TAGS = """
query GetTopTags {
  getTopTags { name count }
}
"""

SEARCH_SERIES_BY_PREFIX = """
query SearchSeries($prefix: String!, $limit: Int!) {
  searchSeriesByPrefix(prefix: $prefix, limit: $limit)
}
"""

GET_SERIES_VIDEOS = """
query GetSeriesVideos($name: String!) {
  getSeriesVideos(name: $name) { id name seriesName seriesOrder }
}
"""

BATCH_UPDATE_SUBSCRIPTION = """
subscription BatchUpdate($input: VideosBatchOperationInput!) {
  batchUpdateSubscription(input: $input) {
    status
    result { resultType message }
  }
}
"""

BATCH_DELETE_SUBSCRIPTION = """
subscription BatchDelete($input: VideosBatchOperationInput!) {
  batchDeleteSubscription(input: $input) {
    status
    result { resultType message }
  }
}
"""

# -----------------------------------------------------------------------
# Migration
# -----------------------------------------------------------------------

CREATE_MIGRATION = """
mutation CreateMigration($input: CreateMigrationInput!) {
  createMigration(input: $input) {
    migrationId
    tasks { id fileName status migrationId }
    skipped { sourceVideoId reason }
  }
}
"""

_MIGRATION_SUMMARY_FIELDS = "migrationId total active completed failed cancelled"

CANCEL_MIGRATION = f"""
mutation CancelMigration($input: MigrationActionInput!) {{
  cancelMigration(input: $input) {{ {_MIGRATION_SUMMARY_FIELDS} }}
}}
"""

CANCEL_MIGRATION_TASK = """
mutation CancelMigrationTask($input: MigrationTaskActionInput!) {
  cancelMigrationTask(input: $input) {
    success
    task { id status }
  }
}
"""

RETRY_MIGRATION_TASK = """
mutation RetryMigrationTask($input: MigrationTaskActionInput!) {
  retryMigrationTask(input: $input) {
    success
    task { id status }
  }
}
"""

GET_MIGRATION_TASKS = """
query GetMigrationTasks($input: MigrationTaskQueryInput!) {
  getMigrationTasks(input: $input) {
    tasks { id fileName status migrationId }
    totalCount
  }
}
"""

MIGRATION_PROGRESS = f"""
subscription MigrationProgress($input: MigrationActionInput!) {{
  migrationProgress(input: $input) {{
    summary {{ {_MIGRATION_SUMMARY_FIELDS} }}
    task {{ taskId status bytesTransferred totalBytes }}
  }}
}}
"""


# -----------------------------------------------------------------------
# Browsing: folders and search inside a directory
# -----------------------------------------------------------------------

LIST_SUBDIRECTORIES = """
query ListSubdirectories($input: RelativePathInput!) {
  listSubdirectories(input: $input)
}
"""

CREATE_DIRECTORY = """
mutation CreateDirectory($input: CreateDirectoryInput!) {
  createDirectory(input: $input) { success name path }
}
"""

SEARCH_IN_DIRECTORY = """
query SearchInDirectory($input: SearchInDirectoryInput!) {
  searchInDirectory(input: $input) {
    node { id name isDir relativePath }
  }
}
"""


# -----------------------------------------------------------------------
# Accounts
# -----------------------------------------------------------------------

ME = """
query Me { me { id username role } }
"""

LOGIN = """
mutation Login($username: String!, $password: String!, $rememberMe: Boolean!) {
  login(username: $username, password: $password, rememberMe: $rememberMe) { id username role }
}
"""

LOGOUT = """
mutation Logout { logout }
"""

CHANGE_PASSWORD = """
mutation ChangePassword($currentPassword: String!, $newPassword: String!) {
  changePassword(currentPassword: $currentPassword, newPassword: $newPassword)
}
"""
