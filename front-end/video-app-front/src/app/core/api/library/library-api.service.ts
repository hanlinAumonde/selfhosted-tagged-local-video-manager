import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import {
  MyLovedVideosGQL,
  MyViewHistoryGQL,
  RecordVideoViewGQL,
  SetVideoLovedGQL,
} from '@core/graphql/generated/graphql';
import { ResultState } from '@core/graphql/result-state';
import { GraphqlResultService } from '@core/graphql/graphql-result.service';
import { SearchVideosDetail } from '@core/api/catalog/catalog-api.model';
import { VideoLovedDetail, VideoRecordViewDetail, LibraryListKind } from './library-api.model';
import { toVideoPage } from '@core/api/video-page';

@Injectable({ providedIn: 'root' })
export class LibraryApiService {
  private results = inject(GraphqlResultService);
  private myLovedVideosGQL = inject(MyLovedVideosGQL);
  private myViewHistoryGQL = inject(MyViewHistoryGQL);
  private recordVideoViewGQL = inject(RecordVideoViewGQL);
  private setVideoLovedGQL = inject(SetVideoLovedGQL);

  /** One page of the current user's loved videos or watch history, in a search result's shape. */
  myLibraryQuery(list: LibraryListKind, page: number): Observable<ResultState<SearchVideosDetail>> {
    const variables = { input: { page } };
    return list === 'loved'
      ? this.results.toResultState(this.myLovedVideosGQL.watch({ variables }).valueChanges, data => toVideoPage(data.myLovedVideos))
      : this.results.toResultState(this.myViewHistoryGQL.watch({ variables }).valueChanges, data => toVideoPage(data.myViewHistory));
  }

  recordVideoViewMutation(videoId: string): Observable<ResultState<VideoRecordViewDetail>> {
    return this.results.toResultState(
      this.recordVideoViewGQL.mutate({ variables: { videoId } }),
      (data) => ({
        success: data.recordVideoView?.success ?? false,
        video: data.recordVideoView?.video
      } as VideoRecordViewDetail)
    )
  }

  setVideoLovedMutation(videoId: string, loved: boolean): Observable<ResultState<VideoLovedDetail>> {
    return this.results.toResultState(
      this.setVideoLovedGQL.mutate({ variables: { videoId, loved } }),
      (data) => (data.setVideoLoved ?? null) as VideoLovedDetail | null,
      false
    )
  }
}
