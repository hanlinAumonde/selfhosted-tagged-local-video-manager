import { gql } from 'apollo-angular';

export const SEARCH_VIDEOS = gql`
  query SearchVideos($input: VideoSearchInput!) {
    SearchVideos(input: $input) {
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

export const RELATED_TAGS = gql`
  query RelatedTags($input: RelatedTagsInput!) {
    relatedTags(input: $input) {
      name
      count
    }
  }
`;

export const SEARCH_AUTHORS = gql`
  query SearchAuthors($input: AuthorSearchInput!) {
    searchAuthors(input: $input) {
      pagination {
        size
        totalCount
        currentPageNumber
      }
      authors {
        name
        videoCount
      }
    }
  }
`;

// The same video fields as SearchVideos: the author page draws them with VideoCard.
export const AUTHOR_VIDEOS = gql`
  query AuthorVideos($input: AuthorVideosInput!) {
    authorVideos(input: $input) {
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

// The same card fields as SearchVideos' videos, so a pick renders with VideoCard as-is.
export const RANDOM_VIDEOS = gql`
  query RandomVideos($input: RandomVideosInput!) {
    randomVideos(input: $input) {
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
`;

export const GET_TOP_TAGS = gql`
  query GetTopTags {
    getTopTags {
      name
      count
    }
  }
`;

export const GET_VIDEO_BY_ID = gql`
  query GetVideoById($videoId: ID!) {
    getVideoById(videoId: $videoId) {
      id
      name
      tags {
        name
      }
      author
      viewCount
      loved
      lovedCount
      lastModifyTime
      introduction
      duration
      seriesName
      seriesOrder
      isLocked
    }
  }
`;

export const SEARCH_SERIES_BY_PREFIX = gql`
  query SearchSeriesByPrefix($prefix: String!, $limit: Int!) {
    searchSeriesByPrefix(prefix: $prefix, limit: $limit)
  }
`;

export const GET_SERIES_VIDEOS = gql`
  query GetSeriesVideos($name: String!) {
    getSeriesVideos(name: $name) {
      id
      name
      seriesOrder
      thumbnail
      duration
      isLocked
    }
  }
`;

export const GET_SUGGESTIONS = gql`
  query GetSuggestions($input: SuggestionInput!) {
    getSuggestions(input: $input)
  }
`;

export const UPDATE_VIDEO_METADATA = gql`
  mutation UpdateVideoMetadata($input: UpdateVideoMetadataInput!) {
    updateVideoMetadata(input: $input) {
      success
      video {
        id
        name
        tags {
          name
        }
        author
        introduction
        seriesName
        seriesOrder
      }
    }
  }
`;

export const DELETE_VIDEO = gql`
  mutation DeleteVideo($videoId: ID!) {
    deleteVideo(videoId: $videoId) {
      success
      video {
        id
      }
    }
  }
`;
