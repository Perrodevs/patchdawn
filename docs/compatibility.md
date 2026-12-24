# What series 10 keeps

Every 10.x version follows these rules. The source checkout has a frozen list in `tests/contract/series10.json` as of 10.0.0, and the test suite fails if an entry disappears.

| You use | What stays |
|---|---|
| Commands | Every `/` command of 10.0.0 keeps its name and purpose. New ones may appear. |
| Command line | `patchdawn`, `patchdawn acp`, `patchdawn rollback`, `patchdawn --version` and the options of `install.py`. |
| Saved data | The database keeps format 3 and its columns. Any 10.x version can open data from another one. New tables may appear. |
| Settings | The settings file keeps format 10. Options and values are not removed. |
| Files | `AGENTS.md`, `.gitignore`, `.agentignore`, `.continuumignore`, API 1 plugins and `SKILL.md` folders. |
| Variables | `CONTINUUM_HOME`, `CONTINUUM_OFFLINE` and `PATCHDAWN_NO_UPDATE`. Optional keys for research are `CONTINUUM_RESEARCH_GITHUB`, `CONTINUUM_RESEARCH_BRAVE`, `CONTINUUM_RESEARCH_REDDIT_ID` and `CONTINUUM_RESEARCH_REDDIT_SECRET`. |

## What may change

- The wording and look of the console. Do not read it with another program. Use `patchdawn acp` for that.
- Internal Python modules.
- Models, their answers and the instructions PatchDawn sends them.
- A behavior that turns out to be unsafe. The change will be in the changelog.

A setting value added in a later 10.x version is not known to an earlier one. If you go back after choosing it, the earlier version keeps the file and uses its defaults until you choose again.
