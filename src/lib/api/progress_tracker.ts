export interface ProgressProcess {
  progress?: number
  message?: string
  error?: string
}

export class ProgressError extends Error {
  constructor(message: string, public status = 400) {
    super(message);
    this.name = 'ProgressError';
  }
}

// Sent while nothing changes (e.g. waiting in the queue), so proxies don't close an idle stream
const KEEPALIVE_MS = 15000

type Listener = (run: ProgressProcess | undefined) => void

export class ProgressTracker {
  private _runs: Map<string, ProgressProcess> = new Map()
  // Open progress streams by the id they follow, told each change and undefined when the run ends
  private _listeners: Map<string, Set<Listener>> = new Map()
  // Progress ids the client picked, each following the run of a request id while that request is answered
  private _aliases: Map<string, string> = new Map()

  public addRun(id: string): [(progress: number) => void, (message: string) => void, (error: string) => void] {
    const run = { progress: undefined, message: undefined, error: undefined } as ProgressProcess
    this._runs.set(id, run)
    const set = (change: ProgressProcess) => {
      Object.assign(run, change)
      this._tell(id, run)
    }
    // Returns setters for progress, message and error
    return [(progress) => set({ progress }), (message) => set({ message }), (error) => set({ error })]
  }

  public finishRun(id: string) {
    if (!this._runs.has(id)) return
    this._tell(id, undefined)
    this._runs.delete(id)
  }

  public alias(token: string, id: string) {
    this._aliases.set(token, id)
    const run = this._runs.get(id)
    if (run) this._listeners.get(token)?.forEach((l) => l(run))
  }

  public unalias(token: string) {
    this._aliases.delete(token)
  }

  // A run id wins over an alias, so a client can't pick another request's id as its own progress id
  private _run(key: string) {
    return this._runs.get(key) ?? this._runs.get(this._aliases.get(key) ?? '')
  }

  // The run's id and the progress ids following it
  private _keys(id: string) {
    return [id, ...[...this._aliases].filter(([, v]) => v === id).map(([k]) => k)]
  }

  private _tell(id: string, run: ProgressProcess | undefined) {
    for (const key of this._keys(id)) this._listeners.get(key)?.forEach((l) => l(run))
  }

  // Server-sent events for the run of key: its state now and at each change, then 'end' when it finishes
  public stream(key: string) {
    const encoder = new TextEncoder()
    let stop = () => { }
    const body = new ReadableStream<Uint8Array>({
      start: (controller) => {
        const send = (text: string) => controller.enqueue(encoder.encode(text))
        const listener: Listener = (run) => {
          if (run) return send(`data: ${JSON.stringify(run)}\n\n`)
          send('event: end\ndata:\n\n')
          stop()
          controller.close()
        }
        // Written at once, so a proxy passes the headers on and the client's EventSource opens before any progress
        send(': open\n\n')
        const keepalive = setInterval(() => send(': keepalive\n\n'), KEEPALIVE_MS)
        if (!this._listeners.has(key)) this._listeners.set(key, new Set())
        this._listeners.get(key)!.add(listener)
        stop = () => {
          clearInterval(keepalive)
          const listeners = this._listeners.get(key)
          listeners?.delete(listener)
          if (listeners?.size === 0) this._listeners.delete(key)
        }
        const run = this._run(key)
        if (run) listener(run)
      },
      cancel: () => stop()
    })
    // Caddy's reverse_proxy flushes each event of exactly text/event-stream (no charset), and no-transform keeps its
    // encode from compressing the stream, which would hold events back
    return new Response(body, {
      headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache, no-transform' }
    })
  }
}

export const CreateMapProgress = new ProgressTracker()
export const MapPreviewProgress = new ProgressTracker()
export const MapReambulationProgress = new ProgressTracker()
