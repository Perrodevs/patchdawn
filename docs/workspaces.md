# Multi-project workspaces

The current project anchors a workspace under the alias `home`. Ordinary messages and commands always use that original project. A bare `/workspace` still selects the editing mode. Use `/workspace help` for the scoped commands.

## Attach and inspect

```text
/workspace add api
/workspace add site
/workspace depends site api
/workspace graph
/workspace index api calculate
/workspace refs site calculate
/workspace deps api pricing.py
/workspace git site
```

Choose each project in Finder or supply its folder after the alias. Up to 16 non-overlapping roots, including home, can belong to a workspace. Registration stores the resolved path and directory identity in the private session database. Each folder starts with read access and sharing disabled. If a root is moved or replaced, review and reattach it. Removing a member with `/workspace remove api` detaches it and its edges while preserving the folder and chats.

Dependencies are explicit. The example makes the site depend on the API, so changes to the API come first. Cycles are rejected. Use `/workspace unlink site api` to remove that edge. A dependency grants no data access.

The index commands inspect disk snapshots subject to each project's own exclusions. Each index has its own cache. Git status uses the existing restricted command and requires a standalone Git repository at that root.

## Ask or stage

```text
/workspace switch api
/workspace chat Which pricing rules are enforced?
/workspace access api edit
/workspace stage Add a nonnegative price check to pricing.py
/workspace chats api
/workspace switch site
/workspace access site edit
/workspace stage Update the pricing form to reject negative amounts
/workspace switch home
```

Switch selects the target of workspace commands only. A scoped chat gets its own local chat ID and only that project's context. Each model request asks for permission and uses the selected local model. A chat can analyze, while stage can create a pending proposal. Neither can execute tools or apply changes. Plan mode blocks staging and application. To stage or integrate in home, explicitly grant `/workspace access home edit`. Revoke with `/workspace access home read`.

After a proposal is staged, use `/workspace new` to start a different scoped conversation. Saved chat IDs stay with their projects. Open that project directly and use `/resume ID` to run tests and review a proposal independently.

## Approve a shared question

```text
/workspace sharing api on
/workspace sharing site on
/workspace share api:pricing.py site:pricing.ts | Are the validation rules consistent?
/workspace sharing api off
/workspace sharing site off
```

This operation accepts two to four explicitly named files across at least two projects, up to 4,000 bytes each. Quote paths containing spaces. Only the selected files and question are shared with the local model after approval. The answer stays out of the chat history. The model server may keep its own logs. Use only a trusted server.

## Review and recover

Use the actual chat IDs printed by stage or listed by `/workspace chats NAME`. Replace the example plan number with the one printed by the first command.

```text
/workspace plan site:12 api:11
/workspace diff 1
/workspace apply 1
```

The plan records the order, project identities, chat revisions and source fingerprints. Review the combined changes and verification status before approving each project. A denial prevents all writes for that attempt. The tool makes no Git commit or push.

Cross-project application uses a journal per file. An interruption can leave a partially applied plan. Use `/workspace plan` to list saved plans, then `/workspace recover 1` to inspect and approve remaining work or `/workspace rollback 1` to reverse applied edits in reverse order. Keep the same aliases registered until recovery is complete. Newer or conflicting edits can block execution. Inspect `/backups` within the affected project before resolving a conflict.
