import { ResultState } from './GQL-result.model';

/** The two lists of the profile page that hold videos: the user's own, not a search. */
export type LibraryListKind = 'loved' | 'history';

/** What a video search matches on; an empty value leaves that part out. */
export interface VideoFilters {
  tags: string[];
  author: string;
  title: string;
}

/** A tag on offer; the count, where known, is how many videos adding it would leave. */
export interface TagSuggestion {
  name: string;
  count?: number;
}

/**
 * Tag suggestions with the text they answer: they trail the typing, so the ones on show may
 * still be those of an earlier text.
 */
export interface TagSuggestions extends ResultState<TagSuggestion[]> {
  keyword: string;
}
