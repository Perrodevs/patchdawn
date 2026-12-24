# PatchDawn 10.0.0 for macOS and Linux

## Know where every line came from

- **Ask why.** `/why FILE` shows the message, plan, tests and approval behind each line. `/replay` walks through a saved chat.
- **Go back.** `patchdawn rollback` returns to the version you had before.
- **Leave work running.** `/away` runs a queue of plans with limits on hours, calls and battery. Nothing is applied until you review it.
- **Learn.** `/explain` goes through a change line by line. `/hints on` guides you while you write the code.
- **Use several computers.** `/fleet share` gives jobs to your other computers, each with its own permission.
- **Connect more.** `patchdawn acp` works with editors, `/mcp add` limits third-party servers and `/hook` runs your formatter after applying.
- **Linux.** The same console and permissions, with isolation from the Linux kernel.

## Not yet confirmed

- No editor has been tried with `patchdawn acp`. Its messages follow the official schema.
- Linux was tested on Debian 13 and Alpine 3.25 on ARM in virtual machines, without Git, Node or Rust. Other distributions, x86-64 and a physical computer are pending.
- Sharing between computers was tested with several servers on one Mac, not with separate machines.
- `/away` was tested with short queues and forced shutdowns, not for a whole night.
- Nobody has completed a full change with VoiceOver.
- This version has no publisher signature and no outside security review.

## Install or upgrade

Your chats and settings stay in place. If you change an Accessibility option, version 6.5.1 and earlier cannot read that settings file. Those versions also ignore the new tables. See [upgrade and rollback instructions](UPGRADING.md) and [earlier changes](CHANGELOG.md).

Close older sessions, back up your project and local session data, verify the ZIP checksum and extract the archive. From its folder run the following commands with Python 3.12 through 3.15.

~~~sh
python3 -I install.py
python3 -I install.py --check
export PATH="$HOME/.local/bin:$PATH"
patchdawn
~~~

Press F for Finder and Enter for Isolated mode. Use /setup and /doctor to configure your local model. Type /chats to reopen a conversation. Existing messages and personal instructions keep their original language.

Review SECURITY.md before testing projects or connecting extensions. External providers are optional. Browser checks require Chrome and a separate Playwright environment. Screenshot review depends on local vision support. MCP is experimental. Bundled server checks do not establish compatibility with third-party servers.
