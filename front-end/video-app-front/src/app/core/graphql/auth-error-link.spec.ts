import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { ApolloClient, ApolloLink, CombinedGraphQLErrors, InMemoryCache } from '@apollo/client';
import { ApolloTestingModule } from 'apollo-angular/testing';
import { firstValueFrom, Observable, of, throwError } from 'rxjs';
import { MockInstance } from 'vitest';

import { authErrorCode, authErrorLink } from './auth-error-link';
import { GRAPHQL_WS_CLIENT } from './ws-client';
import { APOLLO_DEFAULT_OPTIONS } from './apollo-default-options';
import { BatchUpdateSubscriptionDocument, MeDocument, LogoutDocument } from './generated/graphql';
import { ToastService } from '../../services/toast-service/toast.service';
import { ToastType } from '../../shared/models/toast.model';

@Component({ template: '' })
class Blank {}

const coded = (code: string) => ({ message: `failed: ${code}`, extensions: { code } });

describe('authErrorLink', () => {
  let router: Router;
  let toast: MockInstance<ToastService['emitNewToast']>;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([{ path: '**', component: Blank }]),
        { provide: GRAPHQL_WS_CLIENT, useValue: { terminate: vi.fn() } },
      ],
    });
    router = TestBed.inject(Router);
    toast = vi.spyOn(TestBed.inject(ToastService), 'emitNewToast').mockImplementation(() => {});
    await router.navigateByUrl('/search?title=cat');
  });

  /** A client whose backend answers every operation with `answer`, behind the link under test. */
  function clientAnswering(answer: () => Observable<ApolloLink.Result>) {
    const link = TestBed.runInInjectionContext(() => authErrorLink());
    return new ApolloClient({
      cache: new InMemoryCache(),
      link: link.concat(new ApolloLink(() => answer())),
      defaultOptions: APOLLO_DEFAULT_OPTIONS,
    });
  }

  const query = (client: ApolloClient) =>
    client.query({ query: MeDocument });

  /** Lets the redirect the link started finish. */
  const settle = () => new Promise<void>(resolve => setTimeout(resolve));

  const path = () => router.url.split('?')[0];

  it('sends the user to log in when a request is unauthenticated, without a toast', async () => {
    /*
      Given a query that fails with code UNAUTHENTICATED
      When it is sent through the link
      Then the auth service is told to redirect to the login page
      And no toast is shown
    */
    await query(clientAnswering(() => of({ errors: [coded('UNAUTHENTICATED')] })));
    await settle();

    expect(path()).toBe('/login');
    expect(router.parseUrl(router.url).queryParams['returnUrl']).toBe('/search?title=cat');
    expect(toast).not.toHaveBeenCalled();
  });

  it('tells the user when they lack the role for a request', async () => {
    /*
      Given a mutation that fails with code FORBIDDEN
      When it is sent through the link
      Then an error toast says the user is not allowed to do that
      And no redirect to the login page happens
    */
    const client = clientAnswering(() => of({ errors: [coded('FORBIDDEN')] }));
    await client.mutate({ mutation: LogoutDocument });
    await settle();

    expect(toast).toHaveBeenCalledExactlyOnceWith(expect.stringMatching(/not allowed/i), ToastType.Error);
    expect(path()).toBe('/search');
  });

  it('tells the user when the login service is unreachable, without leaving the page', async () => {
    /*
      Given a query that fails with code AUTH_UNAVAILABLE
      When it is sent through the link
      Then an error toast says the login service is unavailable
      And no redirect to the login page happens
    */
    await query(clientAnswering(() => of({ errors: [coded('AUTH_UNAVAILABLE')] })));
    await settle();

    expect(toast).toHaveBeenCalledExactlyOnceWith(expect.stringMatching(/unavailable/i), ToastType.Error);
    expect(path()).toBe('/search');
  });

  it('lets any other failure pass to the caller untouched', async () => {
    /*
      Given a query that fails with an error without an auth code
      When it is sent through the link
      Then no toast is shown and no redirect happens
      And the caller still receives the error
    */
    const result = await query(clientAnswering(() => of({ errors: [{ message: 'Video not found' }] })));
    await settle();

    expect(result.error?.message).toBe('Video not found');
    expect(toast).not.toHaveBeenCalled();
    expect(path()).toBe('/search');
  });

  it('reacts to an unauthenticated subscription as to a query', async () => {
    /*
      Given a subscription that fails with code UNAUTHENTICATED
      When it is sent through the link
      Then the auth service is told to redirect to the login page
    */
    // What GraphQLWsLink delivers when the server rejects a subscribe with GraphQL errors.
    const client = clientAnswering(() =>
      throwError(() => new CombinedGraphQLErrors({ errors: [coded('UNAUTHENTICATED')] })),
    );
    await firstValueFrom(
      client.subscribe({ query: BatchUpdateSubscriptionDocument, variables: {} as never }),
      { defaultValue: null },
    );
    await settle();

    expect(path()).toBe('/login');
  });
});

describe('authErrorCode', () => {
  it('finds the auth code among the errors of a failed result', () => {
    /*
      Given a GraphQL error result whose second error has code FORBIDDEN
      Then its auth code is FORBIDDEN
    */
    const error = new CombinedGraphQLErrors({ errors: [{ message: 'other' }, coded('FORBIDDEN')] });

    expect(authErrorCode(error)).toBe('FORBIDDEN');
  });

  it('finds no auth code on a network failure or an uncoded error', () => {
    /*
      Given a network error, and a GraphQL error without extensions.code
      Then neither has an auth code
    */
    expect(authErrorCode(new Error('Failed to fetch'))).toBeNull();
    expect(authErrorCode(new CombinedGraphQLErrors({ errors: [{ message: 'nope', extensions: { code: 'OTHER' } }] }))).toBeNull();
  });
});
