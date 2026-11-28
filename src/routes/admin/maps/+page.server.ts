import { get_index } from '$lib/server/admin_index';
import type { PageServerLoad } from './$types';

export const load = (async () => ({ entries: (await get_index()).entries })) satisfies PageServerLoad;
