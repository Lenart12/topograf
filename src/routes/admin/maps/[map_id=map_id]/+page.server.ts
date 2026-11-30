import fs from 'node:fs/promises';
import path from 'node:path';
import { error } from '@sveltejs/kit';
import { TEMP_FOLDER } from '$env/static/private';
import { get_index } from '$lib/server/admin_index';
import { map_dir } from '$lib/api/map_conf';
import type { PageServerLoad } from './$types';

export const load = (async ({ params }) => {
  const { map_id } = params;
  const entry = (await get_index()).entries.find((e) => e.id === map_id);
  if (!entry) error(404, `Karta z ID ${map_id} ne obstaja`);

  const dir = map_dir(map_id);
  const read = (file: string) => fs.readFile(file, 'utf8').catch(() => undefined);
  const listing = await fs.readdir(dir, { recursive: true, withFileTypes: true }).catch(() => []);
  const files = await Promise.all(
    listing
      .filter((f) => f.isFile())
      .map(async (f) => {
        const st = await fs.stat(`${f.parentPath}/${f.name}`);
        return { name: path.relative(dir, `${f.parentPath}/${f.name}`), bytes: st.size, modified: st.mtimeMs };
      })
  );
  return {
    entry,
    files: files.sort((a, b) => a.name.localeCompare(b.name)),
    conf: await read(`${dir}/conf.json`),
    error_json: await read(`${TEMP_FOLDER}/errors/${map_id}.json`),
    error_log: await read(`${TEMP_FOLDER}/errors/${map_id}.log`)
  };
}) satisfies PageServerLoad;
