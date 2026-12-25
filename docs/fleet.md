# PatchDawn Mesh and project queues

Use `/model`, `/setup` or `/nodes connect NAME` to select a model before adding each job. The assignment records that model. A connected node must still match its original registration, even after restart. Built-in cloud accounts are excluded. The automatic chat router never overrides a role assignment.

~~~text
/fleet add architect | app.py | Explain the input boundary
/fleet list
/fleet add developer | app.py | Reject empty names | 1
/fleet add reviewer | app.py | Check the error handling | 2
/fleet add tester | app.py | Specify boundary cases | 1,2
/fleet run
/fleet show 3
/fleet stage
/diff
/test
/apply
~~~

Use the IDs printed by your queue. Dependencies must already exist in the same project. A project starts with 24 outstanding slots. A project with a current Mesh grant has 50. The usual resource limits still apply. A batch runs one or two processes according to hardware and preferences, with a 120-second deadline and no more than 1,200 output tokens each. Each worker gets an approved prompt, an empty working directory and a single inference request. There is no agent tool loop. A provider might still process an accepted request after client cancellation.

* Architect, planner, reviewer, tester and security (security auditor) analyze one file. The tester proposes cases. Run /test for actual execution.
* Developer and documentation each propose one replacement in an existing file. Only one writer may hold a path. Cancel a conflicting job before changing its goal. For a dependent reader of the same file the proposed copy is used. Direct dependencies contribute brief reports. Check these when authorizing transfers between servers.
* Confirm every prompt in each batch. Ctrl+C stops the workers. After a disconnect, /fleet retry attempts failed and queued jobs, with fresh approval. Already completed results are retained. /fleet cancel ID cancels that job and its unstaged dependents.
* /fleet stage previews up to eight edits, rechecks the original files and saves a pending proposal in this chat. Even in direct mode you must use /apply. /discard clears the proposal and /undo reverses applied edits. If the source changed, review the new file and requeue. Reports, goals, assignments and proposed content persist in the local project database. Removing a node does not erase its past jobs.

## Several computers

Use Mesh when you have independent jobs to run on different computers. For example, let a local model review the whole project and a lab machine review only `src`.

~~~text
/fleet allow .
/nodes add lab https://gpu.example.org/v1 key=CONTINUUM_NODE_LAB timeout=30
/nodes connect lab
/fleet allow src
/fleet heartbeat lab
/fleet machines
/fleet add reviewer | src/app.py | Find edge cases
/fleet add planner | src/api.py | Plan input validation
/fleet share
/fleet log
/fleet data lab
~~~

Start with the local model selected. Substitute your own endpoint, environment variable name and files. Select a model from the catalog if prompted. The dot permits every eligible project file, including future files. Use a narrower path if possible. A grant applies to the selected model on one machine for this project. Each new `/fleet allow` replaces that machine's scope. A dependency carries permission requirements for all upstream files, including files mentioned through earlier reports. A machine must be allowed to read them all.

* Use HTTPS for remote machines. Plain HTTP is limited to numeric loopback, such as a trusted tunnel on `127.0.0.1`. A computer of your network registered as `http://192.168…` answers chats that you approve, but receives no jobs, because they send your files unencrypted. [Open a tunnel](linux-node.md) or use its HTTPS address, register it again and allow it. The name `local` is reserved for this computer. Set credentials only in the named environment variable. The client opens no listening ports.
* `/fleet deny lab` revokes access. Removing and registering a node again expires its grants even at the same URL. Older grants without a registration binding require approval once more. Type `/fleet allow` alone to see them all and renew them with one answer. A computer whose address or settings changed needs its own `/fleet allow FILE or FOLDER`. PatchDawn checks the registered configuration and project permission at dispatch and again before accepting the response. A URL and catalog cannot attest to a physical computer or detect a model swapped behind an unchanged HTTPS service.
* `/fleet heartbeat [MACHINE]` asks before checking model catalogs. `/fleet machines` shows the most recent observation, its age and latency without contacting anyone. After 60 seconds the display marks the observation stale. A shared run starts with new catalog checks. Only approved destinations participate. No background polling occurs.
* The coordinator assigns one job per idle machine, up to four machines. Single-worker and low-power modes limit this to one. It favors fewer recent failures, then shorter observed response times, using catalog latency until the first valid reply. This measures client-visible load. It does not inspect other processes or estimate GPU utilization.
* Each attempt has the `timeout` of its machine, 90 seconds unless you chose another with `/nodes add`, and never more than what is left of the command budget. A job has two attempts at most. The worker closes before another machine takes over. A failed job gets at most one alternate machine per run. Two successive failures set a machine aside for that run. Use `/fleet share` again to continue queued and failed jobs with fresh approval. With a 20-call limit and no retries, 50 jobs take three approved runs.
* A valid result is saved once. A late or duplicate reply cannot replace it. Empty or invalid results fail and a manual change to the original blocks the proposal. A completed report is an unverified model response. It proves neither test success nor a change to your files. Review each proposal before staging and applying.

## Stopping work and inspecting the record

From another terminal in the same project, use `/fleet cancel ID` to stop an active shared job and cancel unstaged dependent jobs. The coordinator checks for stops while awaiting results. An accepted stop wins over a reply. Ctrl+C interrupts the entire batch and leaves unfinished assignments available for review and retry. After a crash the next queue operation recovers interrupted jobs and honors pending stops.

For registered nodes, a stop also requests [remote cancellation](node-agent.md#optional-cancellation). Acknowledgment depends on the operator's endpoint. Without it, the server may finish generating after the local worker has stopped. A disconnect can leave the remote outcome unknown. A reassignment may therefore repeat computation remotely. The coordinator accepts one result only and has no authority to apply a model's edits automatically.

`/fleet log [ID]` shows the last 100 matching events for this project, including failed attempts, stops and acknowledgments. `/fleet data [MACHINE]` lists up to 100 attempted transfers with file paths, prompt bytes and outcomes. An attempt record does not prove the server received the data. Neither record contains the prompt, credentials or reply text.

## What the tests cover

`tests/unit/test_mesh.py` simulates two nodes and 50 jobs, disconnects, timeouts, malformed results, registration changes, cancellation and recovery. No listener, child process or model is required for these simulations. Multi-computer behavior is **not verified on hardware** (no comprobado en hardware).
