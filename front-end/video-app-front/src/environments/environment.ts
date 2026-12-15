/** Only what depends on the deployment. Constants live with their only user, or in core/constants. */
export const environment = {
  production: true,
  backend_api: '',
  backend_ws_api: `ws://${window.location.host}`,
} as const;
