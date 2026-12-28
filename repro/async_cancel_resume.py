import asyncio,operator,json,importlib.metadata,platform
from typing import Annotated,TypedDict
from langgraph.graph import START,StateGraph
from langgraph.checkpoint.memory import InMemorySaver
class S(TypedDict):
    log:Annotated[list[str],operator.add]
async def run(durability, parallel, topology):
    reached=asyncio.Event(); release=asyncio.Event(); n={"body":0,"route":0,"sink":0}
    async def node(s):
        n["body"]+=1
        return {"log":["body"]}
    async def other(s):return {"log":["parallel"]}
    async def router(s):
        n["route"]+=1
        if n["route"]==1:
            reached.set()
            await release.wait()
        return "sink"
    async def route_node(s):
        await router(s)
        return {"log":["route"]}
    async def sink(s):
        n["sink"]+=1
        return {"log":["sink"]}
    g=StateGraph(S).add_node("body",node).add_node("sink",sink).add_edge(START,"body")
    if parallel:g.add_node("other",other).add_edge(START,"other")
    if topology=="conditional":g.add_conditional_edges("body",router,["sink"])
    else:g.add_node("route_node",route_node).add_edge("body","route_node").add_edge("route_node","sink")
    c=g.compile(checkpointer=InMemorySaver())
    cfg={"configurable":{"thread_id":f"{durability}-{parallel}-{topology}"}}
    t=asyncio.create_task(c.ainvoke({"log":[]},cfg,durability=durability))
    await asyncio.wait_for(reached.wait(),timeout=5)
    # Let other node finish; cancellation only after observed router entry.
    await asyncio.sleep(0.05)
    t.cancel()
    try: await t
    except asyncio.CancelledError: pass
    pending=list((await c.aget_state(cfg)).next)
    release.set()
    result=await c.ainvoke(None,cfg,durability=durability)
    return {"durability":durability,"parallel":parallel,"topology":topology,"pending_before_resume":pending,"result":result,"calls":n}
async def main():
    rows=[]
    for d in ["sync","async","exit"]:
        for p in [False,True]:
            for top in ["conditional","node"]:
                rows.append(await run(d,p,top))
    assert len(rows)==12
    for row in rows:
        expected_sink=0 if row["topology"]=="conditional" and row["parallel"] and row["durability"] in ("sync","async") else 1
        assert row["calls"]["sink"]==expected_sink, row
        if row["topology"]=="node": assert row["calls"]["body"]==1 and row["calls"]["route"]==2, row
    print(json.dumps({"python":platform.python_version(),"platform":platform.system()+" "+platform.machine(),"langgraph":importlib.metadata.version("langgraph"),"checkpoint":importlib.metadata.version("langgraph-checkpoint"),"results":rows},indent=2))
asyncio.run(main())
