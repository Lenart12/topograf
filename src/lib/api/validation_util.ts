import { TEMP_FOLDER } from '$env/static/private';
import { createHash } from "node:crypto";

export class TopoFormData {
  fd: FormData;
  constructor(fd: FormData) {
    this.fd = fd;
  }
  get(key: string): string {
    if (!this.fd.has(key)) throw new Error(`Manjka vrednost za ${key}`);
    return this.fd.get(key) as string;
  }
  get_number(key: string): number {
    const value = parseFloat(this.get(key));
    if (isNaN(value)) throw new Error(`Napačna vrednost za ${key}`);
    return value;
  }
  // Files are only collected here (path -> data), the request writes them later, see MapCreateRequest.write_uploads
  uploads = new Map<string, Uint8Array>();

  async get_file(key: string, required?: boolean): Promise<string> {
    if (!this.fd.has(key)) {
      if (required) throw new Error(`Manjka datoteka za ${key}`);
      return '';
    }

    const file = this.fd.get(key);
    if (!file || !(file instanceof File)) throw new Error(`Napačna datoteka za ${key}`);
    const ext = file.name.split('.').pop() ?? '';
    if (!/^[a-z0-9]{1,5}$/i.test(ext)) throw new Error(`Napačna končnica datoteke za ${key}`);
    if (file.name.includes('/') || file.name.includes('\\')) throw new Error(`Napačno ime datoteke za ${key}`);
    return this.add_upload(file, (hash) => `${hash}-${file.name}`);
  }

  async add_upload(file: File, name: (hash: string) => string): Promise<string> {
    if (file.size > 20 * 1024 * 1024) throw new Error(`Datoteka ${file.name} je prevelika (max 20MiB)`);
    const data = new Uint8Array(await file.arrayBuffer());
    const hash = createHash('md5').update(data).digest('hex');
    const dest = `${TEMP_FOLDER}/uploads/${name(hash)}`;
    this.uploads.set(dest, data);
    return dest;
  }
}

// The same request always gets the same id, so a map made before is found again
export function get_request_id(validated: object) {
  return createHash('md5').update(JSON.stringify(validated)).digest('hex');
}