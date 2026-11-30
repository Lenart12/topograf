import { platform } from 'os';
import fs from 'node:fs';
import { CREATE_MAP_PY_FOLDER } from '$env/static/private';
import { MAX_MAPPERS, TEMP_FOLDER } from '$env/static/private';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { ProgressError } from '$lib/api/progress_tracker';
import pLimit from 'p-limit';
import { update_index } from '$lib/server/admin_index';

function getPythonBin(venv_folder: string) {
  if (platform() === 'win32') {
    return `${venv_folder}/Scripts/python.exe`;
  } else {
    return `${venv_folder}/bin/python`;
  }
}

const python_bin = getPythonBin(`${CREATE_MAP_PY_FOLDER}/.venv`);
const script_path = `${CREATE_MAP_PY_FOLDER}/create_map.py`;

if (!fs.existsSync(script_path)) {
  console.error(`Script not found: ${script_path}`);
  process.exit(1);
}

const concurrent_execution_limit = pLimit(parseInt(MAX_MAPPERS) || 2);
// A hung job would hold its worker forever. Five A3 sheets take about 5 minutes, an A2 sheet about 2
const JOB_TIMEOUT_MS = 10 * 60 * 1000;
const EXTRA_SHEET_TIMEOUT_MS = 5 * 60 * 1000;
// A preview, a map and a reambulation at once from one client, and a queue that clears within the hour
const MAX_JOBS_PER_CLIENT = 3;
const MAX_QUEUED = 20;
const client_jobs = new Map<string, number>();

// client: the address the job is counted against
export async function runCreateMapPy(request: { id: string; extra_sheets?: unknown[] }, client: string, on_progress: (progress: number) => void, on_message: (message: string) => void, on_error: (error: string) => void) {
  const refuse = (message: string, status: number) => {
    on_error(message);
    throw new ProgressError(message, status);
  };
  if (concurrent_execution_limit.pendingCount >= MAX_QUEUED) refuse('Strežnik je zaseden, poskusi čez nekaj minut', 503);
  const jobs = client_jobs.get(client) ?? 0;
  if (jobs >= MAX_JOBS_PER_CLIENT) refuse('Počakaj, da se prejšnja obdelava konča', 429);
  client_jobs.set(client, jobs + 1);

  const with_limit = concurrent_execution_limit(() => new Promise((resolve, reject) => {
    on_message('Zagon obdelave');
    const timeout = JOB_TIMEOUT_MS + EXTRA_SHEET_TIMEOUT_MS * (request.extra_sheets?.length ?? 0);
    const child = spawn(python_bin, [script_path, '--emit-progress'], { timeout, killSignal: 'SIGKILL' });
    // Python may exit before reading all of stdin, an unhandled EPIPE would crash the server
    child.stdin.on('error', (error) => console.error('create_map stdin', error));
    child.stdin.end(JSON.stringify(request));

    child.stdout.on('data', (data) => {
      const output = data.toString().trim();
      console.log(output);
    });

    let last_error = 'Interna napaka';
    createInterface({ input: child.stderr }).on('line', (line) => {
      if (line.length === 0) return;
      // The lines create_map.py prints with --emit-progress
      const [kind, ...rest] = line.split(': ');
      const value = rest.join(': ');
      if (kind === 'PROGRESS') on_progress(parseFloat(value));
      else if (kind === 'MESSAGE') on_message(value);
      else if (kind === 'ERROR') {
        last_error = value;
        on_error(last_error);
      }
      else console.error(line);
    });

    child.on('error', (error) => {
      console.error(error);
      reject(error);
    });

    child.on('close', (code, signal) => {
      if (code === 0) {
        resolve(code);
      } else {
        if (signal) {
          console.error(`[${request.id}] create_map killed by ${signal}`);
          if (child.killed) last_error = 'Obdelava je trajala predolgo';
        }
        reject(new ProgressError(last_error));
      }
    });
  }))
  on_message('Čakanje na vrsto');
  // Not awaited, the response does not wait for the admin index
  return with_limit.finally(() => {
    const left = client_jobs.get(client)! - 1;
    if (left) client_jobs.set(client, left);
    else client_jobs.delete(client);
    update_index(request.id).catch((e) => console.error('Admin index update', e));
  });
}
// Expires old cache files and map PDFs (prune_caches in create_map/raster.py); run nightly, outside the job queue
export function runPrunePy() {
  return new Promise<void>((resolve, reject) => {
    const child = spawn(python_bin, [script_path, '--prune', TEMP_FOLDER], { stdio: 'inherit' });
    child.on('error', reject);
    child.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`create_map.py --prune exited with ${code}`))));
  });
}

export const queue_stats = () => ({
  running: concurrent_execution_limit.activeCount,
  waiting: concurrent_execution_limit.pendingCount,
  limit: concurrent_execution_limit.concurrency
});
