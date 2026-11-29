import { fail, redirect } from '@sveltejs/kit';
import { RateLimiter } from 'sveltekit-rate-limiter/server';
import { SESSION_COOKIE, SESSION_MAX_AGE_S, new_session, password_ok } from '$lib/server/admin_auth';
import type { Actions } from './$types';

const limiter = new RateLimiter({ IP: [5, '15m'] });
// The whole site: scan protection exempts an admin also on the map files the admin pages load
const cookie_options = { path: '/', httpOnly: true, sameSite: 'strict', secure: true } as const;

export const actions = {
  login: async (event) => {
    if (await limiter.isLimited(event)) return fail(429, { message: 'Preveč poskusov, poskusi čez 15 minut' });
    const password = (await event.request.formData()).get('password');
    if (typeof password !== 'string' || !password_ok(password)) {
      console.error('Admin login failed:', event.getClientAddress());
      return fail(403, { message: 'Napačno geslo' });
    }
    event.cookies.set(SESSION_COOKIE, new_session(), { ...cookie_options, maxAge: SESSION_MAX_AGE_S });
    redirect(303, '/admin');
  },
  logout: async ({ cookies }) => {
    cookies.delete(SESSION_COOKIE, cookie_options);
    redirect(303, '/admin/login');
  }
} satisfies Actions;
