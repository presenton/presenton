import { ApiError } from '@/api/errors'
import { getTask, type AsyncTask } from '@/api/tasks'

/** Longer than a template import takes, presenter phase included. */
const WAIT_LIMIT_MS = 20 * 60 * 1000

/** Polls until the task completes (resolves) or fails (rejects); a backend restarting or a network blip is waited out. */
export async function waitForTask(id: string, onProgress?: (task: AsyncTask) => void): Promise<AsyncTask> {
  const until = Date.now() + WAIT_LIMIT_MS
  for (let attempt = 0; Date.now() < until; attempt++) {
    let task: AsyncTask | null = null
    try {
      task = await getTask(id)
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) throw e
    }
    if (task?.status === 'completed') return task
    if (task?.status === 'error') throw new Error(task.message || 'task failed')
    if (task) onProgress?.(task)
    await new Promise((resolve) => setTimeout(resolve, [1000, 2000, 3000][attempt] ?? 5000))
  }
  throw new Error('task timed out')
}
