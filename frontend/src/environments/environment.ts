// Production uses a same-origin API. Configure the deployment reverse proxy.
// This file is bundled into the browser: never put secrets here.
export const environment = {
  production: true,
  apiBaseUrl: '/api/v1',
};
