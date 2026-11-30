import { TestBed } from '@angular/core/testing';
import { ApolloTestingController } from 'apollo-angular/testing';

import { AuthService } from '../app/services/auth-service/auth.service';
import { AuthUser, MeDocument, Role } from '../app/core/graphql/generated/graphql';

export const anAdmin = (username = 'alice'): AuthUser => ({ __typename: 'AuthUser', id: 'u-admin', username, role: Role.Admin });
export const aUser = (username = 'bob'): AuthUser => ({ __typename: 'AuthUser', id: 'u-user', username, role: Role.User });

/**
 * Makes `user` the current user (null: nobody) the way the app does at startup, through
 * the real AuthService. Call after apolloAsInTheApp().
 */
export async function logInAs(user: AuthUser | null): Promise<void> {
  const loaded = TestBed.inject(AuthService).load();
  TestBed.inject(ApolloTestingController).expectOne(MeDocument).flush({ data: { me: user } });
  await loaded;
}
