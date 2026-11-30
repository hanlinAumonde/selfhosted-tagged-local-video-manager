import { InjectionToken } from '@angular/core';
import { Client, createClient } from 'graphql-ws';
import { environment } from '../../../environments/environment';

/*
  A token rather than a client built inside provideApollo: AuthService must drop the socket
  on login and logout, so the next subscription handshakes with the new session cookie.
  The client is lazy, so building it opens no connection.
*/
export const GRAPHQL_WS_CLIENT = new InjectionToken<Client>('GRAPHQL_WS_CLIENT', {
  providedIn: 'root',
  factory: () => createClient({ url: environment.backend_ws_api + '/graphql' }),
});
