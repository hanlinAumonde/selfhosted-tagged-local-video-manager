import { gql } from 'apollo-angular';

// The same video fields as SearchVideos: both lists are drawn with VideoCard.
export const MY_LOVED_VIDEOS = gql`
  query MyLovedVideos($input: LibraryPageInput!) {
    myLovedVideos(input: $input) {
      pagination {
        size
        totalCount
        currentPageNumber
      }
      videos {
        id
        name
        author
        viewCount
        lovedCount
        lastModifyTime
        thumbnail
        duration
        isLocked
      }
    }
  }
`;

export const MY_VIEW_HISTORY = gql`
  query MyViewHistory($input: LibraryPageInput!) {
    myViewHistory(input: $input) {
      pagination {
        size
        totalCount
        currentPageNumber
      }
      videos {
        id
        name
        author
        viewCount
        lovedCount
        lastModifyTime
        thumbnail
        duration
        isLocked
      }
    }
  }
`;

export const RECORD_VIDEO_VIEW = gql`
  mutation RecordVideoView($videoId: ID!) {
    recordVideoView(videoId: $videoId) {
      success
      video {
        id
        viewCount
      }
    }
  }
`;

export const SET_VIDEO_LOVED = gql`
  mutation SetVideoLoved($videoId: ID!, $loved: Boolean!) {
    setVideoLoved(videoId: $videoId, loved: $loved) {
      id
      loved
      lovedCount
    }
  }
`;
