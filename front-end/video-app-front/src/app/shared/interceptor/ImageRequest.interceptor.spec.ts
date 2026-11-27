import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { ApolloTestingModule } from 'apollo-angular/testing';
import { GRAPHQL_WS_CLIENT } from '../../core/graphql/ws-client';
import { HTTP_INTERCEPTORS, HttpClient, provideHttpClient, withInterceptorsFromDi } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { firstValueFrom } from 'rxjs';
import { MockInstance } from 'vitest';

import { ImageRequestInterceptor } from './ImageRequest.interceptor';
import { ToastService } from '../../services/toast-service/toast.service';
import { ToastType } from '../models/toast.model';

@Component({ template: '' })
class Blank {}

describe('ImageRequestInterceptor', () => {
  let http: HttpClient;
  let backend: HttpTestingController;
  let toast: MockInstance<ToastService['emitNewToast']>;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([{ path: '**', component: Blank }]),
        { provide: GRAPHQL_WS_CLIENT, useValue: { terminate: vi.fn() } },
        provideHttpClient(withInterceptorsFromDi()),
        provideHttpClientTesting(),
        { provide: HTTP_INTERCEPTORS, useClass: ImageRequestInterceptor, multi: true },
      ],
    });
    http = TestBed.inject(HttpClient);
    backend = TestBed.inject(HttpTestingController);
    toast = vi.spyOn(TestBed.inject(ToastService), 'emitNewToast').mockImplementation(() => {});
  });

  afterEach(() => backend.verify());

  async function failingRequest(url: string, params: Record<string, string> = {}, status = 500) {
    const response = firstValueFrom(http.get(url, { params }));
    backend.expectOne(() => true).flush('nope', { status, statusText: 'Failed' });
    return response.then(() => 'succeeded', () => 'failed');
  }

  it('tells the user which video a thumbnail failed to load for', async () => {
    /*
      Given the thumbnail request for video "v1" fails
      Then an error toast names "v1"
      And the caller still sees the failure
    */
    expect(await failingRequest('/video/thumbnail', { video_id: 'v1' })).toBe('failed');

    expect(toast).toHaveBeenCalledWith(expect.stringContaining('video_id: v1'), ToastType.Error);
  });

  it('stays quiet about any other failing request', async () => {
    /*
      Given a request that is not for a thumbnail fails
      Then no toast is shown
      And the caller still sees the failure
    */
    expect(await failingRequest('/graphql')).toBe('failed');

    expect(toast).not.toHaveBeenCalled();
  });

  it('sends the user to log in when a thumbnail is refused for want of a session', async () => {
    /*
      Given the thumbnail request for video "v1" is answered 401
      Then the auth service is told to redirect to the login page
      And no thumbnail error toast is shown
      And the caller still sees the failure
    */
    const router = TestBed.inject(Router);
    await router.navigateByUrl('/home');

    expect(await failingRequest('/video/thumbnail', { video_id: 'v1' }, 401)).toBe('failed');
    await new Promise<void>(resolve => setTimeout(resolve));

    expect(router.url.split('?')[0]).toBe('/login');
    expect(toast).not.toHaveBeenCalled();
  });
});
