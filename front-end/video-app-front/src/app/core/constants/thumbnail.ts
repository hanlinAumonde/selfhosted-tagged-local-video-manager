// Browsers open at most 6 HTTP/1.1 connections per origin, shared by every tab, and
// thumbnails share the origin with GraphQL and the video stream. A thumbnail that has
// to be generated holds its connection for seconds, so a screenful of them would leave
// every other request stalled in the browser's own queue. Capping thumbnails well below
// 6 — across all tabs, since the connection pool is shared too — keeps the rest usable.
export const THUMBNAIL_SLOTS = 3;