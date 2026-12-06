# M6 operator graphs

Generated with `ros2 run cai_operator operator_ask.py --mermaid [--team]`. Dotted edges are conditional
(a function of the state picks them); solid edges always run.

## Multi-agent team (`team=True`): supervisor -> trace_analyst / historian -> supervisor -> writer

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	router(router)
	reporter_prepare(reporter_prepare)
	analyst_prepare(analyst_prepare)
	investigator_prepare(investigator_prepare)
	llm_write(llm_write)
	check(check)
	repair(repair)
	fallback(fallback)
	finish(finish)
	supervisor(supervisor)
	trace_analyst(trace_analyst)
	historian(historian)
	__end__([<p>__end__</p>]):::last
	__start__ --> router;
	analyst_prepare --> llm_write;
	check -.-> fallback;
	check -.-> finish;
	check -.-> repair;
	fallback --> finish;
	historian --> supervisor;
	investigator_prepare --> llm_write;
	llm_write -.-> check;
	llm_write -.-> fallback;
	repair --> llm_write;
	reporter_prepare --> llm_write;
	router -. &nbsp;analyst&nbsp; .-> analyst_prepare;
	router -. &nbsp;reporter&nbsp; .-> reporter_prepare;
	router -. &nbsp;investigator&nbsp; .-> supervisor;
	supervisor -.-> historian;
	supervisor -. &nbsp;writer&nbsp; .-> investigator_prepare;
	supervisor -.-> trace_analyst;
	trace_analyst --> supervisor;
	finish --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

Subgraph of each specialist (trace_analyst shown; historian has recall):

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	plan(plan)
	tools(tools)
	__end__([<p>__end__</p>]):::last
	__start__ --> plan;
	plan -.-> __end__;
	plan -.-> tools;
	tools --> plan;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

## Single agent (`team=False`): plan <-> tools / recall

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	router(router)
	reporter_prepare(reporter_prepare)
	analyst_prepare(analyst_prepare)
	investigator_prepare(investigator_prepare)
	llm_write(llm_write)
	check(check)
	repair(repair)
	fallback(fallback)
	finish(finish)
	plan(plan)
	tools(tools)
	recall(recall)
	__end__([<p>__end__</p>]):::last
	__start__ --> router;
	analyst_prepare --> llm_write;
	check -.-> fallback;
	check -.-> finish;
	check -.-> repair;
	fallback --> finish;
	investigator_prepare --> llm_write;
	llm_write -.-> check;
	llm_write -.-> fallback;
	plan -. &nbsp;answer&nbsp; .-> investigator_prepare;
	plan -.-> recall;
	plan -.-> tools;
	recall --> plan;
	repair --> llm_write;
	reporter_prepare --> llm_write;
	router -. &nbsp;analyst&nbsp; .-> analyst_prepare;
	router -. &nbsp;investigator&nbsp; .-> plan;
	router -. &nbsp;reporter&nbsp; .-> reporter_prepare;
	tools --> plan;
	finish --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```
