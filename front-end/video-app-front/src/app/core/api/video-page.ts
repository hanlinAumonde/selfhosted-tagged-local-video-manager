import { DeepPartial } from '@apollo/client/utilities';
import { withoutUndefined } from '@core/graphql/result-state';
import { SearchVideosDetail } from './catalog/catalog-api.model';

/** One page of videos, in the shape every paged list of them shares; empty when there is no result. */
export function toVideoPage(result: DeepPartial<SearchVideosDetail> | undefined): SearchVideosDetail {
  return {
    pagination: result?.pagination ?? { size: 0, currentPageNumber: 0, totalCount: 0 },
    videos: withoutUndefined(result?.videos ?? []),
  } as SearchVideosDetail;
}
