import { createHash, createHmac, timingSafeEqual } from 'node:crypto';
import { env } from '$env/dynamic/private';

export const SESSION_COOKIE = 'topograf_admin';
export const SESSION_MAX_AGE_S = 30 * 24 * 3600;

// Hashing first gives equal lengths, so timingSafeEqual can compare any two strings
const same = (a: string, b: string) =>
  timingSafeEqual(createHash('sha256').update(a).digest(), createHash('sha256').update(b).digest());

// Signed with the password, so changing it logs every session out
const sign = (expires: string) => createHmac('sha256', env.ADMIN_PASSWORD!).update(expires).digest('hex');

// Without ADMIN_PASSWORD the admin panel is disabled
export const password_ok = (password: string) => !!env.ADMIN_PASSWORD && same(password, env.ADMIN_PASSWORD);

export function new_session() {
  const expires = `${Date.now() + SESSION_MAX_AGE_S * 1000}`;
  return `${expires}.${sign(expires)}`;
}

export function session_ok(cookie: string | undefined) {
  if (!env.ADMIN_PASSWORD || !cookie) return false;
  const [expires, signature] = cookie.split('.');
  return Number(expires) > Date.now() && same(signature ?? '', sign(expires));
}
