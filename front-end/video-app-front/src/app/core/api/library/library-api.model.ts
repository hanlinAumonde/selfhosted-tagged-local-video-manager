import { RecordVideoViewMutation, SetVideoLovedMutation } from '@core/graphql/generated/graphql';

export type VideoRecordViewDetail = RecordVideoViewMutation['recordVideoView'];
export type VideoLovedDetail = SetVideoLovedMutation['setVideoLoved'];

/** The two lists of the profile page that hold videos: the user's own, not a search. */
export type LibraryListKind = 'loved' | 'history';
