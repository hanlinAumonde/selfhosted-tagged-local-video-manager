import { VideoSortOption } from "../../core/graphql/generated/graphql"

export type SearchPageParam = {
    sortBy?: VideoSortOption,
    tags?: string[],
    title?: string,
    author?: string,
    currentPage?: number
}

/** The two lists of the profile page that hold videos: the user's own, not a search. */
export type LibraryListKind = 'loved' | 'history';
