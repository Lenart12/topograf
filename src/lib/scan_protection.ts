import { error, type RequestEvent } from "@sveltejs/kit";
import { RateLimiter } from "sveltekit-rate-limiter/server";
import { SESSION_COOKIE, session_ok } from "$lib/server/admin_auth";

// A logged-in admin browses missing thumbnails and unfinished runs, never counted or refused
const is_admin = (event: RequestEvent) => session_ok(event.cookies.get(SESSION_COOKIE));

const notFoundLimiter = new RateLimiter({
  IP: [5, '5m'] // 5 not-found responses per 5 minutes per IP, then every request is refused until the window passes
})


const scan_protection = {
  _timedOut: new Set<string>(),

  async isLimited(event: RequestEvent) {
    if (is_admin(event)) return false;
    if (this._timedOut.has(event.getClientAddress())) {
      const limited = await notFoundLimiter.isLimited(event);
      if (limited) {
        return true;
      } else {
        this._timedOut.delete(event.getClientAddress());
      }
    }

    return false;
  },

  async check(event: RequestEvent) {
    if (is_admin(event)) return false;
    const limited = await notFoundLimiter.isLimited(event);
    if (limited) {
      this._timedOut.add(event.getClientAddress());
    }
    return limited;
  },
}

export default scan_protection;

// A missing map or file counts against the address, refused once it has asked for too many (scanners)
export async function refuse_scanner(event: RequestEvent) {
  if (await scan_protection.check(event)) {
    console.error('Rate limit exceeded [404]:', event.getClientAddress(), event.url.pathname);
    error(429, 'Preveč zahtev');
  }
}
