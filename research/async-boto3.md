# Async-first patterns over plain boto3

Research for [#23](https://github.com/hslev/aws-learning-journey/issues/23), a child of map [#20](https://github.com/hslev/aws-learning-journey/issues/20).

**Constraint:** plain boto3/botocore only. No aioboto3, aiobotocore or any other third-party async wrapper.

**Question:** How do we write async-first Python on AWS (Lambda, Step Functions tasks, Strands agents on AgentCore Runtime) when every AWS call is a blocking boto3 call?

## TL;DR

1. boto3 is blocking. "Async-first" means an **async port** (a `Protocol` with `async def` methods) implemented by an **adapter that offloads each blocking boto3 call to a worker thread**: `asyncio.to_thread`, or `anyio.to_thread.run_sync`. This is the same pattern Strands' own `BedrockModel` uses for `converse_stream` ([source](#strands-agents)).
2. **Share clients, never sessions or resources.** Build one `boto3.session.Session()` at module or composition-root scope, create the clients from it once, and share those clients across threads. Clients are thread-safe. Sessions and resources are not ([boto3 clients guide](https://docs.aws.amazon.com/boto3/latest/guide/clients.html), [session guide](https://docs.aws.amazon.com/boto3/latest/guide/session.html), [resources guide](https://docs.aws.amazon.com/boto3/latest/guide/resources.html)). Never call `boto3.client(...)` inside concurrent code.
3. **Bound concurrency explicitly** with a semaphore or limiter, and size `max_pool_connections` (default 10) to match. Otherwise urllib3 opens connections past the pool size and then discards them.
4. **Lambda handlers must stay sync**, because `async def` handlers are not supported. Bridge with one event loop per execution environment, reused across warm invocations (`asyncio.Runner` at module scope). Don't use a fresh `asyncio.run()` per invocation if anything loop-bound is cached.
5. **Powertools:** Logger and Metrics are fine. Tracer works on async methods but not on concurrently gathered ones (use `in_subsegment_async`). Batch has `AsyncBatchProcessor`. Idempotency `@idempotent_function` is sync-only, so put it at the sync edge.
6. **Strands and AgentCore are async-native.** They already run sync tools and sync entrypoints in thread pools. Write tools as `async def` that call the async port. Don't call blocking boto3 directly inside an `async def` tool or entrypoint.

## 1. Offloading blocking boto3 calls

### `asyncio.to_thread` (the default choice)

- Signature `async asyncio.to_thread(func, /, *args, **kwargs)`, added in 3.9. It copies the current `contextvars.Context` into the worker thread ([asyncio tasks docs](https://docs.python.org/3/library/asyncio-task.html#asyncio.to_thread)).
- Implementation: `loop.run_in_executor(None, functools.partial(ctx.run, func, ...))`, so it uses the loop's **default executor** ([CPython `Lib/asyncio/threads.py`](https://github.com/python/cpython/blob/main/Lib/asyncio/threads.py)).
- If no default executor is set, `run_in_executor` lazily creates a `ThreadPoolExecutor` ([event loop docs](https://docs.python.org/3/library/asyncio-eventloop.html#asyncio.loop.run_in_executor)). Its default `max_workers` is `min(32, process_cpu_count() + 4)` ([CPython `concurrent/futures/thread.py`](https://github.com/python/cpython/blob/main/Lib/concurrent/futures/thread.py)). On a 1-2 vCPU Lambda that is about 5-6 threads.
- The default executor is shared with `getaddrinfo`/`getnameinfo`. The docs warn that when it is saturated, DNS resolution is delayed, and suggest "using a custom executor for other user tasks, or setting a default executor with a larger number of workers" ([event loop docs](https://docs.python.org/3/library/asyncio-eventloop.html#dns)).
- `loop.set_default_executor(ThreadPoolExecutor(max_workers=N))` resizes it. Since 3.11 the argument must be a `ThreadPoolExecutor` ([event loop docs](https://docs.python.org/3/library/asyncio-eventloop.html#asyncio.loop.set_default_executor)).
- With the GIL, a CPU-bound function in a thread slows the event loop ([asyncio tasks docs](https://docs.python.org/3/library/asyncio-task.html#asyncio.to_thread)). boto3 calls are I/O-bound apart from (de)serialization, so this is acceptable.
- Cancellation: cancelling the awaiting task does **not** stop the thread. The boto3 call runs to completion and its result is dropped. So treat any mutating call as "may have happened" after a cancel or timeout. This pairs with idempotency.

Because `to_thread` propagates contextvars, Powertools Logger's `thread_safe_append_keys` (a `ContextVar` under the hood, [source](https://github.com/aws-powertools/powertools-lambda-python/blob/develop/aws_lambda_powertools/logging/formatter.py)) and other context such as correlation IDs reach the worker thread.

### anyio equivalent

`await anyio.to_thread.run_sync(fn, *args)` uses a default `CapacityLimiter` of **40** tokens. You can adjust it with `to_thread.current_default_thread_limiter().total_tokens = N` or pass `limiter=` per call ([anyio threads docs](https://anyio.readthedocs.io/en/stable/threads.html)). By default the awaiting task is shielded from cancellation until the thread finishes. `abandon_on_cancel=True` lets it cancel, but the thread keeps running. Starlette (and therefore the AgentCore SDK) uses anyio's `run_in_threadpool`. anyio is only worth adopting if we want its structured cancellation semantics. Plain asyncio plus `TaskGroup` (3.11+) covers our needs.

### Back-pressure and sizing

- Unbounded `gather`/`TaskGroup` over N items queues N thread jobs. Put an `asyncio.Semaphore(k)` (or anyio `CapacityLimiter`) **inside the adapter**, so callers can't overrun AWS quotas or the pool.
- Keep `k ≤ executor max_workers ≤ max_pool_connections`. botocore's `max_pool_connections` defaults to **10** ([botocore `config.py`](https://github.com/boto/botocore/blob/develop/botocore/config.py)) and is passed as urllib3 `maxsize` ([botocore `httpsession.py`](https://github.com/boto/botocore/blob/develop/botocore/httpsession.py)). urllib3 pools are non-blocking (`block=False`). Extra concurrent requests open new connections that are then discarded with the warning "Connection pool is full, discarding connection" ([urllib3 `connectionpool.py`](https://github.com/urllib3/urllib3/blob/main/src/urllib3/connectionpool.py)). The result is wasted TLS handshakes, not a deadlock.
- Use a dedicated `ThreadPoolExecutor` per adapter (or a single "aws-io" pool) rather than the default executor when fan-out is large, to avoid starving DNS.
- Retries: standard mode is the boto3 default (3 total attempts, 4 for DynamoDB). `adaptive` adds client-side rate limiting but is marked experimental ([boto3 retries guide](https://docs.aws.amazon.com/boto3/latest/guide/retries.html)). Set `retries={"mode": "standard", "total_max_attempts": n}` explicitly in a shared `botocore.config.Config`, together with explicit `connect_timeout` and `read_timeout`. Both default to 60 s ([botocore `config.py`](https://github.com/boto/botocore/blob/develop/botocore/config.py)), which is too long for Lambda.

## 2. Thread safety: clients vs sessions vs resources

| Object | Thread-safe? | Source |
|---|---|---|
| Low-level client | **Yes**, "generally thread-safe". Caveats: not across processes; mutations of `meta`/`exceptions`/`waiter_names` are unsafe; custom botocore event hooks void the guarantee. | [clients guide](https://docs.aws.amazon.com/boto3/latest/guide/clients.html#multithreading-or-multiprocessing-with-clients) |
| `Session` | **No**: "should not be shared across threads and processes" | [session guide](https://docs.aws.amazon.com/boto3/latest/guide/session.html) |
| Resource (`boto3.resource`, `Table`, `Bucket`) | **No**: "contain shared data … can modify this data" | [resources guide](https://docs.aws.amazon.com/boto3/latest/guide/resources.html) |
| `boto3.client()` module alias | Uses the shared default session. "Invoking `boto3.client()` inside of a concurrent context may result in response ordering issues or interpreter failures from underlying SSL modules." | [clients guide](https://docs.aws.amazon.com/boto3/latest/guide/clients.html) |
| Refreshable credentials | Refresh is guarded by a `threading.Lock` | [botocore `credentials.py`](https://github.com/boto/botocore/blob/develop/botocore/credentials.py) |

Rules that follow:

- Create the session and clients **once, in the composition root** (module scope for Lambda, so they are reused across warm invocations, as the [Lambda handler docs](https://docs.aws.amazon.com/lambda/latest/dg/python-handler.html#python-handler-best-practices) recommend). Hand the clients to adapters.
- **Ban `boto3.resource`** in adapters. Use the client API and `boto3.dynamodb.types.TypeSerializer`/`TypeDeserializer` for DynamoDB. The SDK team also "does not intend to add new features to the resources interface" ([resources guide](https://docs.aws.amazon.com/boto3/latest/guide/resources.html)).
- Don't register custom botocore event handlers on shared clients after startup.

## 3. Lambda

### Handler and event-loop lifecycle

- AWS docs: "You can't use the Python `async` function type for your handler function." ([Lambda Python handler](https://docs.aws.amazon.com/lambda/latest/dg/python-handler.html#python-handler-signature))
- The handler stays `def`. It calls into the async core.
- `asyncio.run()` creates a new loop each time and **closes it at the end**, and also shuts down the default executor ([asyncio runner docs](https://docs.python.org/3/library/asyncio-runner.html)). Anything loop-bound that is cached at module scope (an `asyncio.Semaphore`/`Lock` used across invocations, a long-lived task, an async client) breaks on the next warm invocation with "Event loop is closed".
- Powertools hit exactly this. `BasePartialProcessor.async_process` deliberately avoids `asyncio.run` in Lambda because of freeze/thaw, and reuses or creates a loop with `get_event_loop()`/`new_event_loop()` + `run_until_complete` ([Powertools `batch/base.py`](https://github.com/aws-powertools/powertools-lambda-python/blob/develop/aws_lambda_powertools/utilities/batch/base.py)).
- Recommended: a **module-level `asyncio.Runner()`** (3.11+). It keeps one loop and context for "several top-level async functions … in the same event loop" ([asyncio runner docs](https://docs.python.org/3/library/asyncio-runner.html#asyncio.Runner)). Call `runner.run(main(event))` per invocation. The default executor's threads then also survive across warm invocations.
- Create loop-bound primitives (semaphores) **inside** the coroutine for each invocation, or lazily on the runner's loop. Plain thread-safe objects (boto3 clients, a `ThreadPoolExecutor`) can live at module scope.
- Use `context.get_remaining_time_in_millis()` to derive an `asyncio.timeout()` that is shorter than the Lambda timeout. Combine it with the boto3 `read_timeout`, because a cancelled `to_thread` call keeps running.

### Powertools compatibility

| Utility | Async status | Source |
|---|---|---|
| Logger | Works. `append_keys` is not thread-safe; `thread_safe_append_keys` is ContextVar-backed, so it is per-task and propagates via `to_thread`. | [Logger docs](https://docs.aws.amazon.com/powertools/python/latest/core/logger/), [formatter source](https://github.com/aws-powertools/powertools-lambda-python/blob/develop/aws_lambda_powertools/logging/formatter.py) |
| Tracer | "We do not support asynchronous Lambda handler". `capture_method` works on `async def`. Concurrent traced coroutines raise in the X-Ray SDK, so use `tracer.provider.in_subsegment_async(...)` under `gather`/`TaskGroup`. | [Tracer docs](https://docs.aws.amazon.com/powertools/python/latest/core/tracer/#concurrent-asynchronous-functions) |
| Batch | `AsyncBatchProcessor` + `async_process_partial_response`, using `asyncio.gather` internally (same Tracer caveat). The handler stays sync. | [Batch docs](https://docs.aws.amazon.com/powertools/python/latest/utilities/batch/#processing-messages-asynchronously) |
| Event Handler | `resolve_async()` for async routes. The handler stays sync. | [Event Handler docs](https://docs.aws.amazon.com/powertools/python/latest/core/event_handler/api_gateway/) |
| Idempotency | `@idempotent` on the (sync) handler, and `@idempotent_function` "for any synchronous Python function". No async variant is documented. The persistence layer is sync boto3. | [Idempotency docs](https://docs.aws.amazon.com/powertools/python/latest/utilities/idempotency/) |

Consequence: apply idempotency at the **sync edge**, meaning the handler or a sync wrapper around `runner.run(...)`, not on core async functions.

## 4. Strands Agents and AgentCore Runtime

### Strands Agents

- `Agent.__call__` is a sync facade. It calls `run_async(...)`, which runs the async implementation **on a fresh event loop in a separate thread** via `ThreadPoolExecutor` ([Strands `_async.py`](https://github.com/strands-agents/sdk-python/blob/main/strands-py/src/strands/_async.py), [`agent/agent.py`](https://github.com/strands-agents/sdk-python/blob/main/strands-py/src/strands/agent/agent.py)). The native API is `invoke_async` / `stream_async` ([Strands async iterators docs](https://strandsagents.com/latest/documentation/docs/user-guide/concepts/streaming/async-iterators/)).
- `@tool` functions: async generator, coroutine, or sync. **Sync tools are run with `asyncio.to_thread`** ([`tools/decorator.py`](https://github.com/strands-agents/sdk-python/blob/main/strands-py/src/strands/tools/decorator.py)). A sync tool that calls boto3 is therefore safe, but an `async def` tool that calls boto3 directly **blocks the loop**.
- The default `ConcurrentToolExecutor` runs tool calls as concurrent asyncio tasks ([`tools/executors/concurrent.py`](https://github.com/strands-agents/sdk-python/blob/main/strands-py/src/strands/tools/executors/concurrent.py)). Shared adapters must therefore be safe under concurrency, which they are if they share only clients.
- `BedrockModel.stream` is the reference implementation of the threaded-stream bridge. It runs the blocking `converse_stream` loop in `asyncio.to_thread`, has the worker push events via `loop.call_soon_threadsafe(queue.put_nowait, event)`, and the async generator drains the `asyncio.Queue` until a `None` sentinel. It also sets explicit `read_timeout` on its botocore `Config` ([`models/bedrock.py`](https://github.com/strands-agents/sdk-python/blob/main/strands-py/src/strands/models/bedrock.py)).

### Bedrock AgentCore Runtime (`bedrock-agentcore` SDK)

- `BedrockAgentCoreApp` is a Starlette app served by uvicorn. `_dispatch_handler` runs **async entrypoints on a dedicated worker event loop**, **sync entrypoints in a thread pool** (`starlette.concurrency.run_in_threadpool` with a copied context), and bridges async generators for streaming. The docstring says this is so "the main event loop stays responsive for /ping health checks regardless of whether handlers contain blocking operations" ([`runtime/app.py`](https://github.com/aws/bedrock-agentcore-sdk-python/blob/main/src/bedrock_agentcore/runtime/app.py)).
- `@app.async_task` / `add_async_task` drive the `HEALTHY_BUSY` ping status for background work (same source).
- Recommended shape: an `async def` entrypoint (or async generator for streaming) that does `async for ev in agent.stream_async(...)`. Tools are `async def` and call the async ports. Blocking boto3 never runs on the worker loop directly, because it would stall every concurrent session on that loop even though `/ping` survives.

## 5. Pagination, waiters, streaming

All three are blocking iterators or loops in botocore. Treat each as **one unit of work per thread hop** where possible:

- **Paginators** (`PageIterator.__iter__`, `build_full_result`, see [botocore `paginate.py`](https://github.com/boto/botocore/blob/develop/botocore/paginate.py)). If you need everything, use `await to_thread(lambda: paginator.paginate(...).build_full_result())`. To stream pages, write an async generator that does `page = await to_thread(next, it, None)` per page, which costs one hop per page and keeps memory bounded. Never iterate a page iterator directly inside a coroutine, because each `next()` does network I/O.
- **Waiters** call `time.sleep` between polls ([botocore `waiter.py`](https://github.com/boto/botocore/blob/develop/botocore/waiter.py)). Either run `waiter.wait(...)` in a thread, which holds a worker for the entire wait (bad under a small pool), or better, write an async poll loop: `await to_thread(client.describe_x, ...)` followed by `await asyncio.sleep(delay)`. In Step Functions, prefer native `.sync`/wait states over in-code waiters.
- **Event streams** (`converse_stream`, `invoke_model_with_response_stream`, `EventStream.__iter__`, see [botocore `eventstream.py`](https://github.com/boto/botocore/blob/develop/botocore/eventstream.py)) use the **producer-thread → `asyncio.Queue` bridge** described in the Strands section. The pattern is `call_soon_threadsafe(queue.put_nowait, ev)`, a sentinel at the end, errors forwarded as items, and the stream closed (`stream.close()`) on cancel. Use a bounded queue plus `asyncio.run_coroutine_threadsafe(queue.put(ev), loop).result()` if the consumer can be slower than the model.
- **S3 `StreamingBody`**: wrap `read()`/`iter_chunks()` in `to_thread`. For large transfers use `s3transfer` (`client.upload_file`/`download_file`), which already uses its own thread pool, inside a single `to_thread` call.

## 6. Recommended adapter shape

```python
# core (domain/application): pure async port, no boto3 import
class ClaimDocumentStore(Protocol):
    async def put(self, claim_id: ClaimId, body: bytes) -> None: ...
    async def get(self, claim_id: ClaimId) -> bytes | None: ...

# adapters/aws: sync boto3 inside, async outside
@dataclass(frozen=True, slots=True)
class S3ClaimDocumentStore:
    client: S3Client                 # shared, thread-safe; built once in composition root
    bucket: str
    limiter: asyncio.Semaphore | None = None   # created on the running loop

    async def put(self, claim_id: ClaimId, body: bytes) -> None:
        await self._call(self.client.put_object, Bucket=self.bucket, Key=str(claim_id), Body=body)

    async def get(self, claim_id: ClaimId) -> bytes | None:
        try:
            resp = await self._call(self.client.get_object, Bucket=self.bucket, Key=str(claim_id))
        except self.client.exceptions.NoSuchKey:
            return None
        return await asyncio.to_thread(resp["Body"].read)

    async def _call(self, fn, /, **kwargs):
        if self.limiter is None:
            return await asyncio.to_thread(fn, **kwargs)
        async with self.limiter:
            return await asyncio.to_thread(fn, **kwargs)

# composition root (module scope in Lambda)
_session = boto3.session.Session()
_cfg = Config(max_pool_connections=16, connect_timeout=3, read_timeout=10,
              retries={"mode": "standard", "total_max_attempts": 3})
_s3 = _session.client("s3", config=_cfg)
_runner = asyncio.Runner()

def handler(event, context):            # stays sync (Lambda requirement)
    return _runner.run(app_main(event, store=S3ClaimDocumentStore(_s3, BUCKET)))
```

Conventions to codify in `CODING_STANDARDS.md` (candidates):

- Core code imports no `boto3`/`botocore`. Ports are `async def` Protocols.
- Adapters: exactly one thread hop per boto3 call (`asyncio.to_thread`), translate botocore `ClientError` into domain errors, and return domain or dataclass types, not raw response dicts.
- Clients only. `boto3.resource` and module-level `boto3.client()` are banned in concurrent code (a lint rule or grep check).
- One shared `botocore.config.Config` with explicit timeouts, retry mode and `max_pool_connections` ≥ the concurrency bound.
- Lambda handlers are sync, with a module-level `asyncio.Runner`. Idempotency sits at the sync edge.
- Strands tools and AgentCore entrypoints are `async def` and call ports. No direct boto3 calls on the loop.
- A blocking-call detector in tests: run tests with `asyncio` debug mode (`PYTHONASYNCIODEBUG=1`), which logs callbacks slower than `loop.slow_callback_duration` (100 ms). That catches a missed `to_thread`.

## 7. Testing implications

- **Unit tests of the core** use in-memory fakes of the async ports. They need no threads and no boto3, and run under `pytest` with the anyio or pytest-asyncio plugin.
- **Adapter tests** use `botocore.stub.Stubber` on the real client (works across `to_thread`, because the client object is the same) or a local emulator (Floci/moto) via `endpoint_url`. Adapter tests verify the request shape and error translation.
- Because `to_thread` copies context, tests that assert on Logger keys or correlation IDs see them inside the worker.
- Test cancellation and timeout paths explicitly. The boto3 call still completes after cancellation, so assert idempotent outcomes rather than "the call did not happen".
- In Lambda-style tests, invoke the sync handler **twice** with the module-level runner to catch "Event loop is closed" and loop-bound-state bugs.

## Open questions surfaced

- **Free-threaded Python (3.13t/3.14t):** does it change any of this? boto3 thread-safety claims predate free-threading, and Lambda support for free-threaded builds is unverified.
- **Executor policy:** one shared "aws-io" `ThreadPoolExecutor` per process, or the default executor resized via `set_default_executor`? This needs a small benchmark on 1-2 vCPU Lambda.
- **Idempotency in async cores:** is the sync-edge restriction acceptable, or do we need an async idempotency port of our own (DynamoDB conditional writes behind the adapter)?
