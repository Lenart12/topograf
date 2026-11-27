import fs from 'node:fs';
import { Readable } from 'node:stream';
import { TEMP_FOLDER } from '$env/static/private';
import { error } from '@sveltejs/kit';
import notFoundLimiter from '$lib/scan_protection';

const MAP_FILES = ['map.pdf', 'cp_report.pdf', 'thumbnail.webp', 'conf.json'];

export async function GET(event) {
  const { map_id, file_name } = event.params;

  // Only the files a finished map has; map_id is checked as hex by the param matcher, so no path tricks are possible
  const file_path_abs = `${TEMP_FOLDER}/maps/${map_id}/${file_name}`;
  if (!MAP_FILES.includes(file_name) || !fs.existsSync(file_path_abs) || !fs.statSync(file_path_abs).isFile()) {
    if (await notFoundLimiter.check(event)) {
      console.error('Rate limit exceeded [404]:', event.getClientAddress(), event.url.pathname);
      throw error(429, 'Preveč zahtev');
    }
    return new Response('File not found', { status: 404 });
  }

  const file_stream = fs.createReadStream(file_path_abs);
  const content_type = (() => {
    if (file_name.endsWith('.pdf')) return 'application/pdf';
    if (file_name.endsWith('.json')) return 'application/json';
    if (file_name.endsWith('.png')) return 'image/png';
    if (file_name.endsWith('.webp')) return 'image/webp';
    return 'application/octet-stream';
  })();

  const readable = Readable.toWeb(file_stream) as ReadableStream;
  return new Response(readable, {
    headers: {
      'Content-Type': content_type,
    },
  });
}

