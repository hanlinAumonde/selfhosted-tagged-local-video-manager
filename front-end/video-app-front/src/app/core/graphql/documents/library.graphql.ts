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
