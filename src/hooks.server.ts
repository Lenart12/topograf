import { error, redirect, type Handle, type HandleServerError } from "@sveltejs/kit";
import notFoundLimiter from "$lib/scan_protection";
import { SESSION_COOKIE, session_ok } from "$lib/server/admin_auth";
import { refresh_index } from "$lib/server/admin_index";

// The first scan of the map folders is slow on a cold disk, start it with the server
refresh_index().catch((e) => console.error('Admin index', e));

export const handle: Handle = async ({ event, resolve }) => {
  if (await notFoundLimiter.isLimited(event)) {
    console.error('Rate limit exceeded [404]:', event.getClientAddress(), event.url.pathname);
    return error(429, 'Preveč zahtev');
  }

  const path = event.url.pathname;
  if ((path === '/admin' || path.startsWith('/admin/')) && path !== '/admin/login' && !session_ok(event.cookies.get(SESSION_COOKIE))) {
    redirect(303, '/admin/login');
  }

  return await resolve(event);
}

export const handleError: HandleServerError = async ({ error, event, status, message }) => {
  if (status === 404) {
    if (await notFoundLimiter.check(event)) {
      console.error("Rate limit exceeded for IP:", event.getClientAddress());
    }
  }
  console.error(error)
}
