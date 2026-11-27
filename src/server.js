// @ts-nocheck Runs next to the adapter-node build output, where ./index.js exists
global.httpServer = new Promise((resolve) => {
  import('./index.js').then((index) => resolve(index.server.server));
});
  