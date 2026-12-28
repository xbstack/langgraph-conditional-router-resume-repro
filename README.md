# LangGraph conditional-router resume reproduction

This experiment independently verifies the behavior reported in LangGraph issue #8834: when a node writes state successfully but its conditional-edge router raises, resuming with `invoke(None, same_config)` returns normally without retrying the router or executing the downstream node.

## Environment

- Python 3.10.2
- `langgraph==1.2.11`
- `langgraph-checkpoint-sqlite==3.1.1`
- `InMemorySaver` and `SqliteSaver`
- No model, API key, network request, or custom saver is used by the reproduction itself.

## Run

From this directory:

```bash
./run.sh
```

From the XBSTACK monorepo checkout:

```bash
bash experiments/langgraph-conditional-router-resume-repro/run.sh
```

A successful run prints both `REPRO_CONFIRMED` and `WORKAROUND_CONFIRMED`. The runner writes structured evidence into `logs/`.

## Reproduced behavior

The control case raises once inside an ordinary node. Resume retries that node, evaluates the router, calls `sink`, and returns `{"value": 2}`.

The failure case raises once inside the conditional router after the node state update. Resume returns `{"value": 1}` with `route=1`, `sink=0`, no pending task, and no second router call. The same result is reproduced with both `InMemorySaver` and `SqliteSaver`.

## Verified application-level workaround

`fixed/workaround.py` moves the fallible routing work into a normal `router_node`. The conditional edge becomes a pure selector that only reads `route_decision` from state.

In the tested failure case, the checkpoint now exposes `pending_before=["router_node"]`. Resuming retries that node, evaluates the pure selector, executes `sink`, and reaches `value=2`. Both tested savers pass this workaround fixture.

This is an application-level containment pattern, not an upstream LangGraph patch.

## Evidence boundary

This repository confirms the published-package behavior on LangGraph 1.2.11 for synchronous `StateGraph.invoke` with the two savers above. It does not establish behavior for async execution, other persistence backends, subgraphs, LangGraph Platform execution, or a future fixed release.

As checked on 2026-09-11, upstream issue #8834 remained open and this repository had not verified a released framework fix.

## 2026-12-28: asynchronous cancellation and parallel-node control

Independent follow-up to [#8834](https://github.com/langchain-ai/langgraph/issues/8834#issuecomment-8144101381), on released LangGraph 1.3.3 / checkpoint 4.4.2, using the local `InMemorySaver` only. No model, credentials, network call or provider side effect is exercised.

```bash
uv run --no-project --with langgraph==1.3.3 --with langgraph-checkpoint==4.4.2 python repro/async_cancel_resume.py
```

The fixture uses an event to establish entry into an awaiting router, waits briefly for the independent sibling, cancels the task, records pending state, releases the gate, and resumes the same thread. It runs 12 conditions across durability modes, parallel versus single branch, and conditional-edge versus ordinary routing node.

| Routing topology | Parallel sibling | Durability | Pending before resume | Sink executions |
|---|---|---|---|---|
| conditional edge | yes | sync / async | empty | 0 |
| conditional edge | yes | exit | body | 1 |
| conditional edge | no | sync / async / exit | body | 1 |
| ordinary route node | yes or no | sync / async / exit | route_node | 1 |

In the successful conditional-edge controls, the body executed twice even though only one body update remained in graph state. A separate ordinary routing node keeps the preceding body at one invocation in all six controls. This is an application-level containment pattern, not a framework fix. It does not verify external effect idempotency, distributed savers, hosted cancellation, or the upstream patch. Each matrix row is one controlled local execution, not a production failure-rate measurement.

Actual machine/runtime details and all 12 rows: [logs/async-cancel-resume-20261228.json](logs/async-cancel-resume-20261228.json). AI assisted the reproduction and drafting; the recorded output comes from executing the fixture above.

## References

- Upstream issue: https://github.com/langchain-ai/langgraph/issues/8834
- XBSTACK English write-up: https://www.xbstack.com/en/ai/langgraph-conditional-router-resume-skips-downstream/?utm_source=github&utm_medium=referral&utm_campaign=langgraph_conditional_router_resume&utm_content=repository_readme&ref=github
- XBSTACK Chinese write-up: https://www.xbstack.com/ai/langgraph-conditional-router-resume-skips-downstream/?utm_source=github&utm_medium=referral&utm_campaign=langgraph_conditional_router_resume&utm_content=repository_readme_zh&ref=github
