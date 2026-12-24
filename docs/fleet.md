# Scoped agent queues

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

Use the IDs printed by your queue. Dependencies must already exist in the same project. Up to 24 outstanding jobs share the usual resource limits. A batch runs one or two processes according to hardware and preferences, with a 120-second deadline and no more than 1,200 output tokens each. Each worker gets an approved prompt, an empty working directory and a single inference request. There is no agent tool loop. A provider might still process an accepted request after client cancellation.

* Architect, planner, reviewer, tester and security (security auditor) analyze one file. The tester proposes cases. Run /test for actual execution.
* Developer and documentation each propose one replacement in an existing file. Only one writer may hold a path. Cancel a conflicting job before changing its goal. For a dependent reader of the same file the proposed copy is used. Direct dependencies contribute brief reports. Check these when authorizing transfers between servers.
* Confirm every prompt in each batch. Ctrl+C stops the workers. After a disconnect, /fleet retry attempts failed and queued jobs, with fresh approval. Already completed results are retained. /fleet cancel ID cancels that job and its unstaged dependents.
* /fleet stage previews up to eight edits, rechecks the original files and saves a pending proposal in this chat. Even in direct mode you must use /apply. /discard clears the proposal and /undo reverses applied edits. If the source changed, review the new file and requeue. Reports, goals, assignments and proposed content persist in the local project database. Removing a node does not erase its past jobs.

## Several computers

1. Register the other computer's model server with `/nodes add` and select it with `/nodes connect NAME`. See [nodes](nodes.md) and [Linux inference nodes](linux-node.md).
2. Run `/fleet allow src` to let it receive jobs about that folder. Repeat with a local model selected to include this computer. Up to four can take part.
3. Add jobs as usual, then run `/fleet share`. It lists what each computer may take and asks once.

A free computer takes the next job whose files it may read, so a slow one does not delay the rest. A job that depends on others also carries short reports about their files, so the computer needs permission for those too. If a computer stops answering, its job returns to the queue and another one can take it. After two failures in a row it is set aside until the next run. If PatchDawn itself closes, `/fleet share` continues with the unfinished jobs. Each result is saved once.

Use `/fleet machines` to see permissions, `/fleet data [MACHINE]` to see which files each one received, and `/fleet deny MACHINE` to remove a permission. Registering a server again under the same name needs a new permission.

This was tested with several servers on one Mac that disconnected, went silent or came back. Separate computers and a PS4 Slim have not been tried.
