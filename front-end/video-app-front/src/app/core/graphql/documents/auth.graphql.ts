import { gql } from 'apollo-angular';

export const ME = gql`
  query Me {
    me {
      id
      username
      role
    }
  }
`;

export const LOGIN = gql`
  mutation Login($username: String!, $password: String!, $rememberMe: Boolean!) {
    login(username: $username, password: $password, rememberMe: $rememberMe) {
      id
      username
      role
    }
  }
`;

export const LOGOUT = gql`
  mutation Logout {
    logout
  }
`;
