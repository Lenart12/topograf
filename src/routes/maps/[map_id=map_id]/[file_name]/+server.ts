import fs from 'node:fs';
import { Readable } from 'node:stream';
import { refuse_scanner } from '$lib/scan_protection';
import { map_dir } from '$lib/api/map_conf';

const MAP_FILES: Record<string, string> = {
  'map.pdf': 'application/pdf',
  'cp_report.pdf': 'application/pdf',
  'thumbnail.webp': 'image/webp',
  'conf.json': 'application/json'
};

export async function GET(event) {
  const { map_id, file_name } = event.params;

  // Only the files a finished map has; map_id is checked as hex by the param matcher, so no path tricks are possible
  const file = `${map_dir(map_id)}/${file_name}`;
  const st = file_name in MAP_FILES && fs.existsSync(file) ? fs.statSync(file) : undefined;
  if (!st?.isFile()) {
    await refuse_scanner(event);
    return new Response('File not found', { status: 404 });
  }

  // A regenerated map or an added report replaces the file under the same name, so browsers ask again each time
  const headers = {
    'Content-Type': MAP_FILES[file_name],
    ETag: `"${st.size}-${st.mtimeMs}"`,
    'Cache-Control': 'no-cache'
  };
  if (event.request.headers.get('If-None-Match') === headers.ETag) return new Response(null, { status: 304, headers });
  return new Response(Readable.toWeb(fs.createReadStream(file)) as ReadableStream, {
    headers: { ...headers, 'Content-Length': `${st.size}` }
  });
}
