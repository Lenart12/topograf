import { error, redirect, type Handle, type HandleServerError } from "@sveltejs/kit";
import notFoundLimiter from "$lib/scan_protection";
import { SESSION_COOKIE, session_ok } from "$lib/server/admin_auth";
import { rebuild_index, start_index } from "$lib/server/admin_index";
import { runPrunePy } from "$lib/api/execute";

start_index().catch((e) => console.error('Admin index', e));

// Every night at 03:00: expire old caches and map PDFs, then rebuild the admin index so it shows the result
function schedule_nightly() {
  const next = new Date();
  next.setHours(3, 0, 0, 0);
  if (next.getTime() <= Date.now()) next.setDate(next.getDate() + 1);
  setTimeout(async () => {
    await runPrunePy().catch((e) => console.error('Cache pruning', e));
    await rebuild_index().catch((e) => console.error('Admin index rebuild', e));
    schedule_nightly();
  }, next.getTime() - Date.now()).unref(); // A pending timer would keep the server from exiting on SIGTERM
}
schedule_nightly();

export const handle: Handle = async ({ event, resolve }) => {
  if (await notFoundLimiter.isLimited(event)) {
    console.error('Rate limit exceeded [404]:', event.getClientAddress(), event.url.pathname);
    return error(429, 'Preveč zahtev');
  }

  // By the matched route, which covers every encoding of the path the router accepts
  const route = event.route.id ?? '';
  if ((route === '/admin' || route.startsWith('/admin/')) && route !== '/admin/login' && !session_ok(event.cookies.get(SESSION_COOKIE))) {
    redirect(303, '/admin/login');
  }

  const response = await resolve(event);
  // Kept out of search results but still fetchable, so link previews keep their thumbnail
  if (route.startsWith('/maps/')) response.headers.set('X-Robots-Tag', 'noindex');
  response.headers.set('X-Content-Type-Options', 'nosniff');
  response.headers.set('Content-Security-Policy', "frame-ancestors 'self'");
  return response;
}

export const handleError: HandleServerError = async ({ error, event, status, message }) => {
  if (status === 404) {
    if (await notFoundLimiter.check(event)) {
      console.error("Rate limit exceeded for IP:", event.getClientAddress());
    }
    console.error('404', event.url.pathname);
    return;
  }
  console.error(error)
}
