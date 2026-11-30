
export interface ProgressProcess {
  progress?: number
  message?: string
  error?: string
}

interface WaitingPromise {
  resolve: (value: ProgressProcess | PromiseLike<ProgressProcess>) => void
  reject: (reason?: any) => void
  timeout: NodeJS.Timeout
  finish_deadline?: number
  finish_timeout?: NodeJS.Timeout
}

export class ProgressError extends Error {
  constructor(message: string, public status = 400) {
    super(message);
    this.name = 'ProgressError';
  }
}

const use_pt_debug = false
const pt_dbg = use_pt_debug ? console.log : () => { }
const pt_err = use_pt_debug ? console.error : () => { }

export class ProgressTracker {
  private _runs: Map<string, ProgressProcess> = new Map()
  // Every poll of a run waits on its own, so a poll the client abandoned never blocks the next one
  private _waiting: Map<string, Set<WaitingPromise>> = new Map()
  // Progress ids the client picked, each following the run of a request id while that request is answered
  private _aliases: Map<string, string> = new Map()

  public static E_WAIT_TIMEOUT = 'Timeout waiting for progress'
  public static E_MISSING_RUN = 'Missing progress run'

  public addRun(id: string): [(progress: number) => void, (message: string) => void, (error: string) => void] {
    const run = { progress: undefined, message: undefined, error: undefined } as ProgressProcess
    this._runs.set(id, run)

    // Returns setters for progress, message and error
    pt_dbg(`Run[${id}]: start`)
    return [
      (progress: number) => {
        pt_dbg(`Progress[${id}]: ${progress}`)
        run.progress = progress
        this._finish_wait_all(id)
      },
      (message: string) => {
        pt_dbg(`Message[${id}]: ${message}`)
        run.message = message
        this._finish_wait_all(id)
      },
      (error: string) => {
        pt_err(`Error[${id}]: ${error}`)
        run.error = error
        this._finish_wait_all(id)
      }
    ]
  }

  public alias(token: string, id: string) {
    this._aliases.set(token, id)
    if (this.hasRun(id)) this._waiting.get(token)?.forEach((w) => this._finish_wait(w, token))
  }

  public unalias(token: string) {
    this._aliases.delete(token)
  }

  // A run id wins over an alias, so a client can't pick another request's id as its own progress id
  private _run_id(key: string) {
    return this._runs.has(key) ? key : this._aliases.get(key) ?? key
  }

  // The run's id and the progress ids following it, the keys its polls wait under
  private _keys(id: string) {
    return [id, ...[...this._aliases].filter(([, v]) => v === id).map(([k]) => k)]
  }

  public hasRun(id: string) {
    return this._runs.has(this._run_id(id))
  }

  public getRun(id: string) {
    return this._runs.get(this._run_id(id))
  }

  public finishRun(id: string) {
    if (!this._runs.has(id)) return
    pt_dbg(`Run[${id}]: finish`)

    const run = this._runs.get(id)!
    for (const key of this._keys(id)) this._waiting.get(key)?.forEach((w) => w.resolve(run))
    this._runs.delete(id)
  }

  private _wait_counter = 0
  public wait(id: string, current?: ProgressProcess): Promise<ProgressProcess> {
    const this_wait = this._wait_counter++
    let immediate_finish = current === undefined && this.hasRun(id)

    if (current !== undefined && !this.hasRun(id)) {
      pt_err(`Waiting[${id}-${this_wait}]: missing run`)
      return new Promise((_, reject) => {
        reject(new Error(ProgressTracker.E_MISSING_RUN))
      })
    }

    pt_dbg(`Waiting[${id}-${this_wait}]: start`)
    return new Promise((resolve, reject) => {
      const waiting_promise = {} as WaitingPromise
      const cleanup = () => {
        pt_dbg(`Waiting[${id}-${this_wait}]: cleanup`)
        clearTimeout(waiting_promise.finish_timeout)
        clearTimeout(waiting_promise.timeout)
        const waiting = this._waiting.get(id)
        waiting?.delete(waiting_promise)
        if (waiting?.size === 0) this._waiting.delete(id)
      }
      waiting_promise.resolve = (value) => {
        pt_dbg(`Waiting[${id}-${this_wait}]: resolve`)
        resolve(value)
        cleanup()
      }
      waiting_promise.reject = (reason) => {
        pt_err(`Waiting[${id}-${this_wait}]: reject`, reason)
        reject(reason)
        cleanup()
      }
      waiting_promise.timeout = setTimeout(() => {
        pt_err(`Waiting[${id}-${this_wait}]: timeout`)
        // No change, or no run yet (its request is still uploading or queued): the client asks again
        waiting_promise.reject(new Error(ProgressTracker.E_WAIT_TIMEOUT))
      }, 30000)
      if (!this._waiting.has(id)) this._waiting.set(id, new Set())
      this._waiting.get(id)!.add(waiting_promise)
      if (immediate_finish) {
        pt_dbg(`Waiting[${id}-${this_wait}]: immediate finish`)
        this._finish_wait(waiting_promise, id)
      }
    })
  }

  private _finish_wait_all(id: string) {
    for (const key of this._keys(id)) this._waiting.get(key)?.forEach((w) => this._finish_wait(w, key))
  }

  private _finish_wait(waiting_promise: WaitingPromise, id: string) {
    if (!waiting_promise.finish_deadline) {
      waiting_promise.finish_deadline = Date.now() + 100
    }

    if (Date.now() < waiting_promise.finish_deadline || !waiting_promise.finish_timeout) {
      clearTimeout(waiting_promise.finish_timeout)
      pt_dbg(`Waiting[${id}]: finish attempt`)
      waiting_promise.finish_timeout = setTimeout(() => {
        pt_dbg(`Waiting[${id}]: finish`)
        waiting_promise.resolve(this.getRun(id)!)
      }, 50)
    } else {
      pt_dbg(`Waiting[${id}]: finish deadline`)
    }
  }

  public async handleProgressUpdateRequest(map_id: string, body: string) {
    let current_progress: ProgressProcess | undefined;
    try {
      if (body.length !== 0) {
        current_progress = JSON.parse(body) as ProgressProcess;
      }
    } catch (error) {
      console.log('Progress with bad format:', error);
    }

    try {
      const new_progress = await this.wait(map_id, current_progress);
      return new Response(JSON.stringify(new_progress), { headers: { 'Content-Type': 'application/json' } });
    } catch (error) {
      if (!(error instanceof Error)) {
        return new Response('Internal error', { status: 500 });
      }

      if (error.message === ProgressTracker.E_MISSING_RUN) {
        return new Response(error.message, { status: 404 });
      } else if (error.message === ProgressTracker.E_WAIT_TIMEOUT) {
        return new Response(error.message, { status: 408 });
      } else {
        return new Response(`${error}`, { status: 400 });
      }
    }
  }
}

export const CreateMapProgress = new ProgressTracker()
export const MapPreviewProgress = new ProgressTracker()
export const MapReambulationProgress = new ProgressTracker()
