import { extractApiErrorMessage } from "./apiErrorMessages";

/** Statuses from the backend AsyncTaskStatus enum (servers/fastapi/enums/async_task_status.py). */
export const ASYNC_TASK_STATUS = {
    PENDING: "pending",
    COMPLETED: "completed",
    ERROR: "error",
} as const;

export interface PolledAsyncTask {
    id: string;
    status: string;
    message?: string | null;
    error?: unknown;
    data?: unknown;
}

export interface PollAsyncTaskOptions<T extends PolledAsyncTask> {
    /** Reads the current task state. Receives the abort signal so the request can be cancelled. */
    getTask: (taskId: string, signal?: AbortSignal) => Promise<T>;
    /** Waits between polls. Defaults to an abortable setTimeout. */
    sleep?: (ms: number, signal?: AbortSignal) => Promise<void>;
    /** Clock used for the overall timeout. Defaults to Date.now. */
    now?: () => number;
    signal?: AbortSignal;
    /** Delay before each poll, including retries after a failed poll. */
    intervalMs?: number;
    /** Overall client-side cap for the whole poll loop. */
    timeoutMs?: number;
    /** Failed polls retried in a row before giving up. */
    maxRetries?: number;
    /** Whether a failed poll is worth retrying. Defaults to retrying every failure. */
    isRetryableError?: (error: unknown) => boolean;
    /** Called with every task read, including pending ones. */
    onUpdate?: (task: T) => void;
    /** Message used when the task failed without a usable error detail. */
    failureMessage?: string;
    timeoutMessage?: string;
}

export const DEFAULT_POLL_INTERVAL_MS = 2000;
export const DEFAULT_POLL_TIMEOUT_MS = 15 * 60 * 1000;
export const DEFAULT_POLL_MAX_RETRIES = 2;

export class AsyncTaskFailedError extends Error {
    readonly status?: number;
    readonly task: PolledAsyncTask;

    constructor(message: string, task: PolledAsyncTask, status?: number) {
        super(message);
        this.name = "AsyncTaskFailedError";
        this.task = task;
        this.status = status;
    }
}

export class AsyncTaskTimeoutError extends Error {
    constructor(message: string) {
        super(message);
        this.name = "AsyncTaskTimeoutError";
    }
}

function abortError(): Error {
    const error = new Error("Polling was cancelled.");
    error.name = "AbortError";
    return error;
}

function throwIfAborted(signal?: AbortSignal) {
    if (signal?.aborted) throw abortError();
}

export function defaultSleep(ms: number, signal?: AbortSignal): Promise<void> {
    return new Promise((resolve, reject) => {
        if (signal?.aborted) {
            reject(abortError());
            return;
        }
        const onAbort = () => {
            clearTimeout(timer);
            reject(abortError());
        };
        const timer = setTimeout(() => {
            signal?.removeEventListener("abort", onAbort);
            resolve();
        }, ms);
        signal?.addEventListener("abort", onAbort, { once: true });
    });
}

/**
 * Builds the user-facing message for a failed task. The backend stores
 * failures as task.error = {status_code, detail}; fall back to task.message.
 */
export function asyncTaskErrorMessage(task: PolledAsyncTask, fallback: string): string {
    const messageFallback =
        typeof task.message === "string" && task.message.trim() ? task.message.trim() : fallback;
    return extractApiErrorMessage(task.error, messageFallback, asyncTaskErrorStatus(task));
}

function asyncTaskErrorStatus(task: PolledAsyncTask): number | undefined {
    const error = task.error;
    if (!error || typeof error !== "object") return undefined;
    const status = (error as { status_code?: unknown }).status_code;
    return typeof status === "number" ? status : undefined;
}

/**
 * Polls an async task until it completes, fails, times out, or is aborted.
 * Resolves with the completed task; rejects with AsyncTaskFailedError,
 * AsyncTaskTimeoutError, an AbortError, or the last poll error once retries
 * are exhausted.
 */
export async function pollAsyncTask<T extends PolledAsyncTask>(
    taskId: string,
    options: PollAsyncTaskOptions<T>,
): Promise<T> {
    const {
        getTask,
        sleep = defaultSleep,
        now = Date.now,
        signal,
        intervalMs = DEFAULT_POLL_INTERVAL_MS,
        timeoutMs = DEFAULT_POLL_TIMEOUT_MS,
        maxRetries = DEFAULT_POLL_MAX_RETRIES,
        isRetryableError = () => true,
        onUpdate,
        failureMessage = "The task failed.",
        timeoutMessage = "The task is taking too long. Please try again.",
    } = options;

    const deadline = now() + timeoutMs;
    let consecutiveFailures = 0;

    for (;;) {
        throwIfAborted(signal);
        if (now() >= deadline) throw new AsyncTaskTimeoutError(timeoutMessage);
        await sleep(intervalMs, signal);
        throwIfAborted(signal);

        let task: T;
        try {
            task = await getTask(taskId, signal);
        } catch (error) {
            throwIfAborted(signal);
            if (error instanceof Error && error.name === "AbortError") throw error;
            consecutiveFailures += 1;
            if (consecutiveFailures > maxRetries || !isRetryableError(error)) throw error;
            continue;
        }
        throwIfAborted(signal);
        consecutiveFailures = 0;
        onUpdate?.(task);

        if (task.status === ASYNC_TASK_STATUS.COMPLETED) return task;
        if (task.status === ASYNC_TASK_STATUS.ERROR) {
            throw new AsyncTaskFailedError(
                asyncTaskErrorMessage(task, failureMessage),
                task,
                asyncTaskErrorStatus(task),
            );
        }
    }
}
