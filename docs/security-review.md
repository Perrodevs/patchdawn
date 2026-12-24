# For an outside security reviewer

No outside person has reviewed PatchDawn. This page helps someone start.

## What must hold

1. Nothing is written to the project without an approval that the user gave for it, or a mode the user chose.
2. Nothing leaves the computer without approval, and nothing at all leaves in offline mode.
3. Project code, hooks and MCP servers cannot read private files, use the network or outlive the run, beyond what was granted.
4. Text from models, projects, skills, servers and other computers cannot grant permissions.
5. An interruption at any moment leaves each file either unchanged or completely written, and undoable.

## Where to look

| Boundary | Code | Tests |
|---|---|---|
| Writes, undo and recovery | `memory/storage.py`, `memory/rewind.py`, `workspace/workspace.py` | `tools/soak.py`, `tools/rewind_soak.py` |
| Test isolation on macOS and Linux | `security/sandbox.py`, `security/linux_sandbox.py`, `execution/project_tests.py` | `test_project_tests`, `test_linux_sandbox` |
| Network and offline mode | `security/network.py`, `models/providers.py`, `integrations/nodes/` | `test_network`, `test_node_transport` |
| Approvals | `core/app.py` from `integrate` to `apply`, `agents/away.py` | `test_away`, `test_origins` |
| Extensions | `integrations/open_skills.py`, `integrations/mcp/`, `workspace/hooks.py` | `test_open_skills`, `test_mcp_servers`, `test_hooks` |
| Editor protocol | `integrations/editor.py` | `test_editor` |
| Other computers | `agents/fleet_machines.py`, `agents/fleet_workers.py` | `test_fleet_machines` |
| Install, update and rollback | `install.py`, `core/updates.py`, `core/previous.py` | `test_updates`, `test_rollback` |

Paths are relative to `continuum_code/` and `tests/`. Run everything with `python3 -B verify.py`. It needs no network or model.

## Known limits

- Releases have no publisher signature. The update digest comes from the same service as the file.
- `sandbox-exec` is deprecated by Apple. Neither it nor Linux namespaces equal a virtual machine.
- Credential detection is heuristic. The local database is not encrypted.
- Test code can print a false result. A pass is evidence, not proof.
- Memory and disk use of tests are not limited outside the optional container.

See [SECURITY.md](../SECURITY.md) for details and how to report a problem.
