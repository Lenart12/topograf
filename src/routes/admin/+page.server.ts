import fs from 'node:fs/promises';
import { TEMP_FOLDER } from '$env/static/private';
import { get_index } from '$lib/server/admin_index';
import { queue_stats } from '$lib/api/execute';
import type { PageServerLoad } from './$types';

export const load = (async () => {
  const disk = await fs.statfs(TEMP_FOLDER);
  return {
    ...(await get_index()),
    queue: queue_stats(),
    disk: { free: disk.bavail * disk.bsize, total: disk.blocks * disk.bsize }
  };
}) satisfies PageServerLoad;
