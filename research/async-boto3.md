# Async-first patterns over plain boto3

Research for [#23](https://github.com/hslev/aws-learning-journey/issues/23), part of map [#20](https://github.com/hslev/aws-learning-journey/issues/20).
Constraint: plain boto3 only. No aioboto3, aiobotocore or similar wrappers.
Sources: official docs and the libraries' own source code, read 2026-12-17.

## TL;DR

1. **Use async at the edges, with sync boto3 in worker threads.** The domain and application layers use `async def` ports. Infrastructure adapters hold one long-lived boto3 **client** each and call it with `asyncio.to_thread` (or `anyio.to_thread.run_sync`). AWS's own Strands SDK does exactly this for Bedrock ([S10](#s10), [S11](#s11)).
2. **Share clients. Never share sessions or resources.** Clients are "generally thread-safe". Sessions and resources are not ([S1](#s1), [S2](#s2), [S3](#s3)). Build clients from an explicit `boto3.session.Session()` at startup, never from `boto3.client()` inside concurrent code ([S1](#s1)). Don't use `boto3.resource` in async code.
3. **Use an explicit concurrency limit.** The default executor's thread count is `min(32, cpu+4)` ([S5](#s5)). botocore's pool keeps 10 connections and doesn't block when it runs out: it opens extra connections and throws them away afterwards ([S6](#s6), [S7](#s7)). So set `max_pool_connections` to at least your concurrency limit, and limit fan-out with an `asyncio.Semaphore`, not by relying on pool size.
4. **Lambda handlers can't be `async def`** ([S8](#s8)). Use a sync handler that runs a coroutine on **one event loop per execution environment**, reused across warm invocations. Powertools does this itself, for the "Event loop is closed" reason ([S13](#s13)).
5. **AgentCore Runtime is an ASGI (Starlette/uvicorn) server.** Sync entrypoints run in a threadpool. A blocking call in an async entrypoint blocks `/ping`, and the session can be killed after 15 min ([S15](#s15), [S16](#s16)).

## 1. Wrapping blocking boto3 calls

### `asyncio.to_thread`

- Signature `async asyncio.to_thread(func, /, *args, **kwargs)`, added in 3.9. "The current `contextvars.Context` is propagated" into the worker thread ([S4](#s4)).
- Its implementation is `loop.run_in_executor(None, functools.partial(ctx.run, func, ...))`, so it **always uses the loop's default executor** ([S4a](#s4a)).
- The default executor is a lazily created `ThreadPoolExecutor`. You can replace it with `loop.set_default_executor()`, which must be given a `ThreadPoolExecutor` since 3.11 ([S5a](#s5a)). `ThreadPoolExecutor()` with no size uses `max_workers = min(32, (os.process_cpu_count() or 1) + 4)` ([S5](#s5)). On a 2-vCPU Lambda that is 6 threads.
- Python's docs warn that the default executor also serves `getaddrinfo`/`getnameinfo`: "When this executor is saturated, these methods may experience delays… consider using a custom executor for other user tasks, or setting a default executor with a larger number of workers" ([S5a](#s5a)).
- Cancelling the awaiting task does **not** stop the thread. The Python docs say nothing about cancelling `to_thread` ([S4](#s4)). AnyIO says so explicitly: threads keep running, and `abandon_on_cancel=True` only drops the result ([S12](#s12)). Use botocore `read_timeout`/`connect_timeout` as the real deadline.

### anyio equivalent

- `anyio.to_thread.run_sync(func, *args)` has a default limiter of **40** threads. Adjust it with `to_thread.current_default_thread_limiter().total_tokens = N`. A worker thread can call back into the loop with `from_thread.run` ([S12](#s12)).
- Starlette's `run_in_threadpool` (used by AgentCore, see section 4) is built on this, so in an AgentCore container the same 40-token limiter covers sync entrypoints.

### Recommended executor and back-pressure policy

- Set a **dedicated default executor** sized to your concurrency budget at loop start: `loop.set_default_executor(ThreadPoolExecutor(max_workers=N, thread_name_prefix="aws"))`. Then `to_thread` everywhere uses it. In Lambda this happens once per environment (see section 3).
- **Back-pressure belongs in async code.** Wrap fan-out in an `asyncio.Semaphore(N)` or a bounded `TaskGroup` loop, so excess work waits as cheap coroutines instead of filling the executor queue.
- Set **`botocore.config.Config(max_pool_connections >= N)`** on every client used concurrently. The default is 10 ([S6](#s6)). botocore passes it to urllib3 as `maxsize` and doesn't set `block` ([S6](#s6) source, `httpsession.py`). With `block=False`, "more connections will be created but they will not be saved once they've been used" ([S7](#s7)). Exceeding the pool therefore causes connection churn and urllib3 "Connection pool is full" warnings, not throttling.
- Set explicit `connect_timeout`/`read_timeout` (both default to 60 s) and `retries` ([S6](#s6)). They are the only reliable way to cancel a call running in a thread.

## 2. Thread-safety: clients vs sessions vs resources

| Object | Thread-safe? | Source |
|---|---|---|
| Client | "generally thread-safe" | [S1](#s1) |
| Session | "not thread safe and should not be shared across threads and processes" | [S2](#s2) |
| Resource | "**not** thread safe and should not be shared across threads or processes" | [S3](#s3) |

Caveats on clients ([S1](#s1)):

- **Not across processes**: sharing one "may lead to incorrect response ordering". Create clients after any fork.
- **Shared metadata**: reading `meta`, `exceptions` and `waiter_names` is safe. Mutating them isn't.
- **Custom botocore event hooks** make a client no longer safe to treat as thread-safe "without careful review". Register hooks (including `Stubber`) before the client is shared.
- `boto3.client()` uses the shared default session: "Invoking `boto3.client()` inside of a concurrent context may result in response ordering issues or interpreter failures from underlying SSL modules."

Credential refresh is guarded internally: `RefreshableCredentials` holds a `threading.Lock` ([S6b](#s6b)). One client shared by many threads still refreshes STS/role credentials safely.

**Rule:** create one `Session` per process at composition root, build every client from it once with an explicit `Config`, and pass the clients into adapters. Use clients only: they cover pagination and waiters, and resources aren't thread-safe.

## 3. Lambda

### Async handlers

- "You can't use the Python `async` function type for your handler function" ([S8](#s8)). Powertools agrees: "We do not support asynchronous Lambda handler" ([S13](#s13)).
- Initialize SDK clients outside the handler to reuse them across warm invocations. "Lambda purges idle connections over time", so expect occasional connection errors on reuse ([S8](#s8)). botocore retries cover these, and `tcp_keepalive=True` in `Config` helps.

### Event-loop lifecycle

- `asyncio.run()` creates a new loop, shuts down the default executor and **closes the loop** on every call. The docs say it "should ideally only be called once" ([S9](#s9)). Calling it per invocation means a new executor and new loop-bound objects each time.
- Powertools' `AsyncBatchProcessor` deliberately avoids `asyncio.run` in Lambda "due to Lambda container thaws/freeze, otherwise we might get 'Event Loop is closed'". It reuses or creates a loop with `get_event_loop()`/`new_event_loop()` + `run_until_complete` ([S13a](#s13a)).
- The cleanest stdlib option is a module-level **`asyncio.Runner`** (3.11+). It runs "several top-level async functions… in the same event loop and `contextvars.Context`", creates the loop lazily on first `run()`, and finalizes everything on `close()` ([S9](#s9)). You call `runner.run(main(event, context))` from the sync handler and never close the runner (the environment's shutdown ends it).
  - Caveat: a Runner shares **one** `contextvars.Context` across `run()` calls by default ([S9](#s9)). Request-scoped context vars (e.g. Powertools Logger thread-safe keys) can therefore leak between invocations. Pass `context=contextvars.copy_context()` per call, or clear keys at handler start.
- Lambda Managed Instances' Python runtime uses **multiple processes**, one request at a time each. Init runs per process, and "You do not need to apply coding practices for in-memory concurrency safety" ([S14](#s14)). Per-process client and loop setup is therefore correct there too.
- Per-request deadlines: "The boto3 SDK does not support per-request timeouts on an existing client". Either create a client with a deadline-derived timeout or keep a fixed init-time timeout ([S14](#s14)).

### Powertools compatibility (async code inside a sync handler)

| Utility | Async status | Source |
|---|---|---|
| Logger | Works. `thread_safe_append_keys` is backed by a `ContextVar` (despite the name), so keys follow `to_thread` (context is copied) and stay isolated per asyncio task. `append_keys` is "not thread-safe". | [S13b](#s13b), [S13c](#s13c) |
| Tracer | `capture_method` supports `async def` and generators. `capture_lambda_handler` must wrap a sync handler. **Concurrent** traced coroutines (`gather`) make the X-Ray SDK raise. Use `tracer.provider.in_subsegment_async` for those. | [S13](#s13) |
| Batch | `AsyncBatchProcessor` + `async_process_partial_response`: the handler stays sync, records run via `asyncio.gather` (same Tracer caveat). Record handlers may `await asyncio.to_thread(boto3_call)`. | [S13a](#s13a), [S13d](#s13d) |
| Idempotency | `idempotent_function` is documented for "any synchronous Python function". No async variant is documented, and the DynamoDB persistence layer uses sync boto3. Apply it at the sync boundary (handler or a sync function called via `to_thread`), not on a coroutine. | [S13e](#s13e) |
| Event Handler | `resolve_async()` gives "native async handler support"; call it from a sync handler. | [S13f](#s13f) |

## 4. Strands Agents and AgentCore Runtime

### Strands (Python SDK, read from `main`)

- The core is async: `invoke_async`, `stream_async`. Sync `Agent.__call__` is a bridge: `run_async()` runs the coroutine on a **fresh loop in a separate thread** via `ThreadPoolExecutor` "to avoid event loop conflicts" ([S10](#s10)). In an async host (AgentCore async entrypoint, FastAPI), call `await agent.invoke_async(...)` / `async for e in agent.stream_async(...)` directly.
- Tools: `async def` and async-generator tools are awaited. **Sync tools are run with `asyncio.to_thread`** ([S10a](#s10a)). A sync tool calling boto3 directly is therefore already off-loop. An async tool calling boto3 must wrap the call itself.
- The default `ConcurrentToolExecutor` runs tool calls as concurrent tasks (`create_task` + `gather`) ([S10b](#s10b)). Several boto3-backed tools can hit the same client in parallel, so size `max_pool_connections` for this.
- **`BedrockModel` is the reference implementation of "sync boto3 inside an async stream"**. It starts `asyncio.to_thread(self._stream, callback, ...)`. The worker thread iterates the botocore `converse_stream` event stream and pushes each event to an `asyncio.Queue` via `loop.call_soon_threadsafe(queue.put_nowait, event)`, with `None` as the end sentinel. The async generator `await queue.get()`s and yields, and supports a cancel signal that the worker checks between chunks ([S11](#s11)).

### AgentCore Runtime (`bedrock-agentcore` Python SDK)

- `BedrockAgentCoreApp` extends Starlette and runs under uvicorn ([S16](#s16)). Handler dispatch:
  - async-gen and async handlers are awaited on the loop.
  - **sync handlers run via `starlette.concurrency.run_in_threadpool(ctx.run, handler, ...)`**, i.e. the anyio 40-thread limiter.
  - sync generators are iterated via `iterate_in_threadpool` ([S16](#s16)).
- AWS guidance: "Ensure the invocation handler… does not perform blocking operations, as this might also block the /ping health check endpoint. Use separate threads or async methods for blocking operations". Sessions idle ("Healthy") for 15 min are terminated. A blocked ping loop is the listed cause of "terminated after 15 minutes". Long-running work uses `add_async_task`/`complete_async_task` to report `HealthyBusy` ([S15](#s15)).
- Implication: an **async entrypoint + `await agent.stream_async(...)` + `to_thread` around every boto3 call** keeps `/ping` responsive. A sync entrypoint is also safe (it runs in the threadpool) but uses one of 40 threads per in-flight request.

## 5. Pagination, waiters, streaming

botocore's paginators, waiters and event streams are all sync and blocking: `PageIterator.__iter__`, `Waiter.wait` → `time.sleep`, and `EventStream.__iter__` ([S6c](#s6c)). Patterns:

- **Paginators.**
  - Bounded results: `await to_thread(lambda: list(paginator.paginate(...).search(...)))` or `.build_full_result()`. One hop, simplest.
  - Large or unbounded: keep the iterator in the caller and pull **one page per hop**: `it = iter(pages); page = await to_thread(next, it, None)` in an `async def` generator. This gives an `AsyncIterator[Page]` with natural back-pressure. The iterator is touched by only one thread at a time, so no shared mutable state.
- **Waiters.** `await to_thread(waiter.wait, ..., WaiterConfig={...})` holds an executor thread for the whole wait. For long waits, write an async poll loop instead (`await to_thread(client.describe_x, ...)` + `await asyncio.sleep(delay)`). This keeps threads free and makes cancellation real.
- **Streaming (`converse_stream`, `invoke_model_with_response_stream`, S3 `StreamingBody`).** Use the Strands bridge (thread → `call_soon_threadsafe` → `asyncio.Queue` → async generator) ([S11](#s11)). Use a **bounded** queue if the consumer may be slower than the model. With an unbounded queue a slow consumer buffers the whole response. Close the botocore stream in the worker's `finally`.
- **S3 transfers** (`upload_file`/`download_file`) already use an internal thread pool. Wrap the whole call in one `to_thread`.

## 6. Testing implications

- Adapters stay sync inside, so the **standard sync test tools still work**: `botocore.stub.Stubber` and moto. Activate them before the client is shared across threads, because Stubber registers event hooks; see the client caveat in [S1](#s1).
- Test the async port with `pytest` + an async plugin. anyio ships a pytest plugin, so prefer it if anyio is adopted; otherwise use pytest-asyncio. This is a tooling decision for another ticket.
- The domain is tested against an **in-memory fake of the async port**, with no threads and no AWS. Only adapter contract tests touch boto3, via Stubber, moto, or a local emulator (Floci, per #20's standing preference).
- Test the Lambda loop-reuse wrapper by invoking the handler twice in one process. This catches "Event loop is closed" and executor-shutdown regressions.

## 7. Recommended adapter shape

```python
# ports (core): async, typed, no boto3 imports
class ClaimDocumentStore(Protocol):
    async def put(self, key: str, body: bytes) -> None: ...
    def list_keys(self, prefix: str) -> AsyncIterator[str]: ...

# infrastructure: sync boto3 inside, async surface outside
@dataclass(frozen=True, slots=True)
class S3ClaimDocumentStore:
    client: S3Client           # built once at composition root, shared
    bucket: str
    limit: asyncio.Semaphore   # back-pressure, <= max_pool_connections

    async def put(self, key: str, body: bytes) -> None:
        async with self.limit:
            await asyncio.to_thread(self.client.put_object, Bucket=self.bucket, Key=key, Body=body)

    async def list_keys(self, prefix: str) -> AsyncIterator[str]:
        pages = iter(self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix))
        while (page := await asyncio.to_thread(next, pages, None)) is not None:
            for obj in page.get("Contents", []):
                yield obj["Key"]

# composition root (once per process)
CONCURRENCY = 16
session = boto3.session.Session()
cfg = Config(max_pool_connections=CONCURRENCY, connect_timeout=5, read_timeout=30,
             retries={"mode": "standard", "max_attempts": 3}, tcp_keepalive=True)
s3 = session.client("s3", config=cfg)

# Lambda entry: sync handler, one loop per execution environment
_runner = asyncio.Runner()

def handler(event, context):
    return _runner.run(_main(event, context), context=contextvars.copy_context())

async def _main(event, context):
    asyncio.get_running_loop().set_default_executor(...)  # idempotent guard in real code
    ...
```

Rules to put in `CODING_STANDARDS.md`:

1. Core and application code depend on `async def` ports. boto3 is imported only in `infrastructure/` adapters. *Why: keeps the event loop non-blocking and the core testable without AWS.*
2. Every boto3 call in async code goes through `asyncio.to_thread` (or the project's single helper). Direct calls are a lint/review failure. *Why: one blocked call stalls every coroutine, including AgentCore `/ping`.*
3. Clients only, built once per process from an explicit `Session` with an explicit `Config` (pool size, timeouts, retries). No `boto3.resource`, no `boto3.client()` in request paths. *Why: sessions and resources aren't thread-safe; the default pool is 10.*
4. Concurrency is bounded by a semaphore ≤ `max_pool_connections` ≤ executor size. *Why: unbounded `gather` causes connection churn and executor queueing.*
5. Lambda handlers are sync and reuse one event loop per execution environment (`asyncio.Runner` at module scope). *Why: async handlers are unsupported, and per-invocation `asyncio.run` closes loop-bound state.*
6. Streams go through a thread → bounded `asyncio.Queue` → async-generator bridge. *Why: botocore event streams are blocking iterators; this is the pattern Strands' own `BedrockModel` uses.*
7. Timeouts live in botocore `Config`, not in `asyncio.wait_for`. *Why: cancelling a coroutine doesn't stop its thread.*

## Open questions surfaced

- **asyncio vs anyio as the house async API**: AgentCore/Starlette already bring anyio, while Strands and Powertools use asyncio. This choice affects the test plugin and the `to_thread` helper.
- **Tracing under concurrency**: the X-Ray SDK raises on concurrently traced coroutines ([S13](#s13)), and Powertools Tracer has no OTLP output yet. This feeds the observability decision (X-Ray SDK vs ADOT/OTel).
- **Idempotency in async flows**: Powertools documents no async `idempotent_function`. Decide whether idempotency sits at the sync handler boundary only.

## Sources

- <a id="s1"></a>S1. boto3 guide, Low-level clients, "Multithreading or multiprocessing with clients": https://docs.aws.amazon.com/boto3/latest/guide/clients.html
- <a id="s2"></a>S2. boto3 guide, Session, "Multithreading or multiprocessing with sessions": https://docs.aws.amazon.com/boto3/latest/guide/session.html
- <a id="s3"></a>S3. boto3 guide, Resources, "Multithreading or multiprocessing with resources": https://docs.aws.amazon.com/boto3/latest/guide/resources.html
- <a id="s4"></a>S4. Python docs, Coroutines and Tasks (`to_thread`, `TaskGroup`): https://docs.python.org/3/library/asyncio-task.html
- <a id="s4a"></a>S4a. CPython source `Lib/asyncio/threads.py`: https://github.com/python/cpython/blob/main/Lib/asyncio/threads.py
- <a id="s5"></a>S5. CPython source `Lib/concurrent/futures/thread.py` (default `max_workers`): https://github.com/python/cpython/blob/main/Lib/concurrent/futures/thread.py
- <a id="s5a"></a>S5a. Python docs, Event Loop (`run_in_executor`, `set_default_executor`, getaddrinfo note): https://docs.python.org/3/library/asyncio-eventloop.html
- <a id="s6"></a>S6. botocore source `botocore/config.py` (`max_pool_connections` default 10, timeouts 60 s) and `botocore/httpsession.py` (`maxsize`): https://github.com/boto/botocore/blob/develop/botocore/config.py, https://github.com/boto/botocore/blob/develop/botocore/httpsession.py
- <a id="s6b"></a>S6b. botocore source `botocore/credentials.py` (`_refresh_lock`): https://github.com/boto/botocore/blob/develop/botocore/credentials.py
- <a id="s6c"></a>S6c. botocore source `paginate.py`, `waiter.py` (`time.sleep`), `eventstream.py`: https://github.com/boto/botocore/tree/develop/botocore
- <a id="s7"></a>S7. urllib3 `HTTPConnectionPool` (`maxsize`, `block`): https://urllib3.readthedocs.io/en/stable/reference/urllib3.connectionpool.html
- <a id="s8"></a>S8. AWS Lambda, Define Lambda function handler in Python: https://docs.aws.amazon.com/lambda/latest/dg/python-handler.html
- <a id="s9"></a>S9. Python docs, Runners (`asyncio.run`, `asyncio.Runner`): https://docs.python.org/3/library/asyncio-runner.html
- <a id="s10"></a>S10. Strands SDK source `strands/_async.py`, `strands/agent/agent.py`: https://github.com/strands-agents/sdk-python/tree/main/strands-py/src/strands
- <a id="s10a"></a>S10a. Strands SDK source `strands/tools/decorator.py` (sync tools → `asyncio.to_thread`): https://github.com/strands-agents/sdk-python/blob/main/strands-py/src/strands/tools/decorator.py
- <a id="s10b"></a>S10b. Strands SDK source `strands/tools/executors/concurrent.py`: https://github.com/strands-agents/sdk-python/blob/main/strands-py/src/strands/tools/executors/concurrent.py
- <a id="s11"></a>S11. Strands SDK source `strands/models/bedrock.py` (`stream` / `_stream`, queue bridge): https://github.com/strands-agents/sdk-python/blob/main/strands-py/src/strands/models/bedrock.py ; Strands docs, Async iterators: https://strandsagents.com/latest/documentation/docs/user-guide/concepts/streaming/async-iterators/
- <a id="s12"></a>S12. AnyIO docs, Working with threads: https://anyio.readthedocs.io/en/stable/threads.html
- <a id="s13"></a>S13. Powertools for AWS Lambda (Python), Tracer: https://docs.aws.amazon.com/powertools/python/latest/core/tracer/
- <a id="s13a"></a>S13a. Powertools source `utilities/batch/base.py` (`async_process`): https://github.com/aws-powertools/powertools-lambda-python/blob/develop/aws_lambda_powertools/utilities/batch/base.py
- <a id="s13b"></a>S13b. Powertools, Logger (thread-safe keys): https://docs.aws.amazon.com/powertools/python/latest/core/logger/
- <a id="s13c"></a>S13c. Powertools source `logging/formatter.py` (`THREAD_LOCAL_KEYS: ContextVar`): https://github.com/aws-powertools/powertools-lambda-python/blob/develop/aws_lambda_powertools/logging/formatter.py
- <a id="s13d"></a>S13d. Powertools, Batch processing, "Processing messages asynchronously": https://docs.aws.amazon.com/powertools/python/latest/utilities/batch/
- <a id="s13e"></a>S13e. Powertools, Idempotency: https://docs.aws.amazon.com/powertools/python/latest/utilities/idempotency/
- <a id="s13f"></a>S13f. Powertools, Event Handler REST API: https://docs.aws.amazon.com/powertools/python/latest/core/event_handler/api_gateway/
- <a id="s14"></a>S14. AWS Lambda, Python runtime for Lambda Managed Instances: https://docs.aws.amazon.com/lambda/latest/dg/lambda-managed-instances-python-runtime.html
- <a id="s15"></a>S15. Amazon Bedrock AgentCore, Handle asynchronous and long running agents: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-long-run.html
- <a id="s16"></a>S16. bedrock-agentcore SDK source `runtime/app.py` (Starlette, `run_in_threadpool`, `iterate_in_threadpool`): https://github.com/aws/bedrock-agentcore-sdk-python/blob/main/src/bedrock_agentcore/runtime/app.py
