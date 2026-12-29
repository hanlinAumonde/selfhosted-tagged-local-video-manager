import { gql } from 'apollo-angular';

export const BROWSE_DIRECTORY = gql`
  query BrowseDirectory($input: RelativePathInput!) {
    browseDirectory(input: $input) {
      node {
        id
        isDir
        name
        tags {
          name
        }
        author
        lastModifyTime
        introduction
        size
        duration
        seriesName
        seriesOrder
        isLocked
        relativePath
      }
    }
  }
`;

export const LIST_SUBDIRECTORIES = gql`
  query ListSubdirectories($input: RelativePathInput!) {
    listSubdirectories(input: $input)
  }
`;

export const SEARCH_IN_DIRECTORY = gql`
  query SearchInDirectory($input: SearchInDirectoryInput!) {
    searchInDirectory(input: $input) {
      node {
        id
        isDir
        name
        tags {
          name
        }
        author
        lastModifyTime
        introduction
        size
        duration
        seriesName
        seriesOrder
        isLocked
        relativePath
      }
    }
  }
`;

export const GET_DIRECTORY_METADATA = gql`
  query GetDirectoryMetadata($input: RelativePathInput!) {
    getDirectoryMetadata(input: $input) {
      totalSize
      lastModifiedTime
    }
  }
`;

export const CREATE_DIRECTORY = gql`
  mutation CreateDirectory($input: CreateDirectoryInput!) {
    createDirectory(input: $input) {
      success
      name
      path
    }
  }
`;

export const BATCH_UPDATE = gql`
    subscription BatchUpdateSubscription($input: VideosBatchOperationInput!) {
        batchUpdateSubscription(input: $input) {
            result {
                resultType
                message
            }
            status
        }
    }
`;

export const BATCH_DELETE = gql`
    subscription BatchDeleteSubscription($input: VideosBatchOperationInput!) {
        batchDeleteSubscription(input: $input) {
            result {
                resultType
                message
            }
            status
        }   
    }
`;
