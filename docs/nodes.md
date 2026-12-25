# Inference nodes

PatchDawn speaks the OpenAI-compatible models and chat completions protocol. Enter the base path, including any prefix. An empty path defaults to `/v1`. Examples for installed servers follow.

~~~text
/nodes add studio http://127.0.0.1:1234/v1
/nodes add ollama http://127.0.0.1:11434/v1 stream=off
/nodes add lab https://gpu.example.org/v1 key=CONTINUUM_NODE_LAB timeout=120 context=16384
/nodes
/nodes status studio
/nodes models studio
/nodes benchmark studio
/nodes connect studio
/model
/provider
/nodes remove studio
~~~

Registration persists across projects in the local session database. Use a dedicated environment variable beginning with `CONTINUUM_NODE_` for the bearer token. Never paste tokens into a command, URL or model name. Use verified HTTPS or an SSH tunnel. HTTP permits private destinations including mDNS and Tailscale, but bearer credentials over HTTP require numeric loopback. The machine's resolver must support the chosen name.

Connections and model choices are temporary. Discovery is a user-approved GET. A benchmark sends a fixed prompt and measures overall time to a valid reply. Check the context preview on each inference. It may include previous messages. Remote models receive no automatic workspace excerpts or project memory. Interrupt with Ctrl+C. Use status to check connectivity again after failure. Failed generation is never automatically replayed at the transport layer.

By default the server must support JSON schema and complete SSE framing. Use `stream=off` for buffered responses. The CLI assembles streaming fragments before validating any proposed edits. Set `tools=on` only for a server/model pair that supports forced function calls. The sole function, `submit_result`, describes a structured result subject to normal edit checks. It grants no shell or filesystem access. Profile hints apply to all models at that registration. Use separate aliases for different profiles.

## Routing, Mesh and distributed inference

* Routing chooses one model server for a request.
* [PatchDawn Mesh](fleet.md) distributes separate approved jobs across machines. Each machine runs a complete request using its own model. Mesh requires HTTPS or numeric loopback even if a catalog can otherwise be reached over a private network.
* Distributed inference would split the computation of a single model across servers. PatchDawn does not provide this and does not pool RAM or GPU memory across machines.

## Choosing a model

`/router manual` (default) keeps your chosen chat model. `/router auto` scores installed local models and nodes explicitly connected in this chat. `/router economy` favors inexpensive requests. `/router local-only` drops node selections and blocks external inference, including reviews and node probes. The policy persists per project. Existing local role overrides in `/route` stay separate. Use `/router prefer` to favor the current model for this chat, `/router clear` to forget that preference and `/router preview TASK` to inspect a choice without sending a prompt.

Scoring uses a task heuristic, input capacity, catalog response time, and operator-supplied node hints (`tools`, `reasoning`, `ram` in available MiB and `cost` in USD per million tokens). It considers up to four local models per provider, prioritizing your choices. Results seen on this computer count too, from `/eval` and from receipts of the project. The model in use stays unless another one did better by more than chance, and the choice prints its reason. These are estimates. Check availability again with `/nodes status NAME`. The normal context budget and approval still apply. Unknown external availability, a failed prompt or exhausted context never triggers a blind fallback to another server. Built-in cloud accounts remain manual. Each request runs on one server with its own model weights.

## Infrastructure

`/monitor` opens a passive snapshot in the terminal. It displays the last observations for this process, including discovery latency, model samples, active calls, failures and output rate when a provider reports token counts. End-to-end time includes network and prompt processing. An unknown rate means no reliable count was supplied. These readings describe client requests, not the full load on each server.

Use `/benchmark` for the selected local model or `/benchmark NAME [MODEL]` for a registered node. Confirm the short fixed prompt separately from discovery. Use `/doctor` to check the installation and configuration. Only `/monitor NAME` requests the optional [Node Agent hardware protocol](node-agent.md), after confirmation.
