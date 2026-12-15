export const environment = {
  production: false,
  // Same origin as in production: ng serve proxies these paths to the backend
  // (proxy.conf.json), so the session cookie behaves exactly as behind nginx.
  backend_api: '',
  backend_ws_api: `ws://${window.location.host}`,
} as const;
