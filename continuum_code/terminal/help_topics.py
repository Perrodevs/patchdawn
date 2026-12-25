"""Offline guides for the command pager and the line interface."""

from continuum_code.terminal import console_view
from continuum_code.terminal.language import t

# Keep complete commands on their own lines for copying and speech output.
TOPICS = {
    "chats": """Find a conversation

Open saved chats for this profile
and project. Type a title or words
you wrote. A chat without a title
shows its first message.
/chats

Use arrows to select, Enter to open,
Esc to return or Ctrl+U to clear.
Tab shows favorites, pending
changes or archived chats.
Ctrl+F marks a favorite.
Ctrl+A archives or brings back.
Ctrl+T filters by date.
Ctrl+L filters by model.
In line mode, use the /resume
command shown next to the chat.

Try a word you remember.
/chats pizza

See messages in the open chat.
/history
Open the first message.
/history 1
Find a word in this chat.
/history search pizza

After sending a message, give the
chat a memorable name.
/rename Pizza ideas
Start a fresh conversation.
/new

Keep a chat at hand, or hide it.
Nothing is deleted. Repeat the
command to undo.
/favorite
/archive

Try another idea in a copy. The
original chat stays the same.
/fork

List chats in line mode.
/sessions favorites
/sessions week
/sessions model qwen
/sessions projects
Reopen your named chat.
/resume Pizza ideas

Each profile has separate chats.
Use /profile to switch profiles.""",
    "start": """Getting started

Write what you want. For example
"change the theme" or "I want to
study my notes". PatchDawn asks
before it opens anything. Answer no
to send the message to the AI.

Use C at startup to chat without a
project. Use P to pick a profile.
Find a saved chat or learn the keys.
/chats
/help chats

Choose a project. Pick Isolated to
review proposed edits before writing.
/status

Choose your AI.
/setup
Check that everything works.
/doctor
Check it each time you open it.
/doctor auto on
See which models suit this Mac.
/fit
Compare models with short tasks.
/eval run
Check consistency over three runs.
/eval run --repeat 3

Describe a small change. Review the
proposal and approve tests in a copy.
/diff
/test
If tests need installed packages,
approve one command for the project.
/test setup
See type and lint errors as well.
/check setup

Apply only changes you want to keep.
/apply

For read-only work, use /plan.
For all commands, use /help all.""",
    "model": """Choose a model

Start LM Studio or Ollama. Load a
model and start its local server.
Choose a server and save a model.
/setup

Change models on this server.
/model
Switch providers for this session.
/provider

See where messages go before
sending anything.
/privacy
Check the current profile and model.
/status""",
    "theme": """Change the look

Preview a background and choose it.
/theme
Return to the infinity logo.
/theme Original

Change the size, style and colors
of the PatchDawn banner.
/settings Banner

Turn off the animated background.
/ambient off
Bring it back.
/ambient on""",
    "goals": """Run a goal one step at a time

Ask a local model for a draft.
/goal draft Add input validation
Or write the plan yourself.
/goal new Add input validation

Replace 1 with your goal ID. Review
the files and set a model call limit.
/goal show 1
/goal budget 1 6
/goal accept 1

Acceptance grants no permissions.
Confirm just the next ready step.
/goal next 1
Or run the remaining steps in memory
and review one result at the end.
/goal auto 1 10
Reset a discarded step to try again.
/goal retry 1 2

Check applied steps when needed.
/goal verify 1
If decisions conflict, review them
before proceeding.
/memory conflicts

Preview a private copy of the plan.
/export goal 1""",
    "workspaces": """Work with two projects

Your starting folder is home. Choose
a second folder and name it api.
/workspace add api
/workspace list

Make home depend on api. This orders
changes without granting access.
/workspace depends home api
/workspace graph

Grant edits only when needed.
/workspace access api edit
/workspace access home edit

Test proposals in their own projects.
Use their chat IDs to make a plan.
/workspace plan home:12 api:11

Replace 1 with the plan ID. Check
the files and approve each folder.
/workspace check 1
/workspace diff 1
/workspace apply-verified 1

Checks apply per project. Test how
the two projects work together too.""",
    "changes": """Review and save changes

Read the proposal first.
/diff

Keep, reject or comment on each part.
Test the selection again afterwards.
/pick
/test
/apply

Commit files you choose. You confirm
the files and message first.
/commit

Work on a branch or in a second
folder. Nothing is pushed.
/branch new search-box
/branch copy search-box""",
    "recovery": """Recover work after interruption

Inspect saved chats and tasks first.
/chats
/tasks

Replace each number with the right
chat, task or plan ID.
Reopen a chat and inspect its edits.
/resume 3
/diff

Resume an unfinished task or cancel
it to keep the work already saved.
/continue 7
/cancel 7

List turns, then preview a rewind.
/rewind
/rewind 2 chat
/rewind 2 files
/rewind 2 both
The original chat stays available.
Undo the last rewind before editing.
/rewind undo

Check backups before undoing writes.
/backups
/rollback 7

For a partial multi-project change,
check the plan before retrying.
/workspace check 1
To undo that plan, review and confirm
the rollback in each affected folder.
/workspace rollback 1""",
    "permissions": """Choose approvals for this chat

Open the menu or use a shortcut.
/permissions

Review tests and edits.
/permissions ask

Run built-in tests in a copy.
Apply passing edits and new files.
/permissions auto

Also allow untested project edits
and approved checks in a copy.
/permissions full

All modes ask before a repair adds
files. Network permissions remain
separate. New chats reset access.
/status
/plan""",
    "privacy": """Control what leaves the project

Check the model and permissions.
/status
Review project choices and sources.
/memory project
/memory history

Pause project memory. Chats are
still saved locally.
/memory off
Resume indexing future decisions.
/memory on

Retire a choice and keep its source.
/memory retract 2
To erase a choice and its indexed
predecessors, use /memory forget ID.
The original chats remain.

Refuse every outside connection and
test that it works.
/offline on
/offline

List private files in .continuumignore
or .agentignore before starting work.
Check which AGENTS.md rules apply.
/rules

Review every line before saving or
sharing a diff.
/export diff
This saves locally after approval.""",
    "extensions": """Inspect extensions before use

List plugins and check permissions.
/plugins
/plugin check

For the built-in example, inspect the
manifest before enabling it.
/plugin demo
/plugin show quality
/plugin enable quality
/plugin disable quality

MCP is experimental. Connecting runs
server code. Inspect it first and
use only trusted local scripts.
Check tools on the current server.
/mcp list
/mcp disconnect

For reusable instructions, see
/skills

Skills from other tools need your
review before their first use.
/skill show NAME
/skill NAME your task

Their scripts ask every time.
/skill run NAME scripts/file.py""",
    "accessibility": """Reading and keyboard controls

Choose light colors, color-safe
statuses, screen reader text, Vim
keys or macOS alerts.
/settings Accessibility

Screen reader text follows VoiceOver.
Changes apply when you reopen pd.

For line input without color, run
this in your shell before startup.
NO_COLOR=1 patchdawn

For line input with terminal colors
when available, run
CONTINUUM_SIMPLE=1 patchdawn

For still art in the full interface,
start with reduced motion.
CONTINUUM_REDUCE_MOTION=1 patchdawn

In the full interface, press Ctrl+G
at an empty prompt for settings.
Use Tab to change pages and Esc to
go back. In a long review, press
Space to continue or Esc to stop.

Change banner size, style and colors.
/settings Banner
Use global for the project picker.

In line mode, enter a setting number.
Use n or p for the next or previous
page. Press Enter to go back.
/settings""",
    "origins": """Where a line came from

See the message, tests and approval
behind each line of a file.
/why src/app.py
Ask about a single line.
/why src/app.py:12

Walk through a saved chat. Nothing
runs again.
/replay

Explain a change in simple words.
/explain
/explain quiz

Write the code yourself with hints.
/hints on""",
    "away": """Leave plans running

Give every step of a plan its files.
/goal draft Add a search box
Add the plan to the queue.
/away add 1

Set hours, model calls and battery.
/away start 8 calls=200 battery=30

Nothing is applied while you are
away. See what finished or stopped.
/away
Review and approve each plan.
/away review

After a shutdown, start again. It
goes on from the last saved step.""",
    "context": """See what the model reads

Open the panel. It lists each part of
the next message and its size.
/context
Read the exact text of one part.
/context show files

Choose messages. P pins one and X
leaves it out. The chat keeps all.
/context messages
Or type their numbers.
/context pin 3
/context exclude 5-8
/context include 5-8

Leave a file out of chat requests.
/context exclude data.csv

Shorten a long chat, or undo it.
/context compact
/context undo""",
    "memory": """Keep something about you

Nothing is saved unless you type it.
/remember I study at night
See what is saved and its origin.
/remember

Correct a fact or erase it.
/remember edit 1 I study early
/remember forget 1

Each profile has its own facts. Share
one with every profile, or undo it.
/remember share 1
/remember keep 1

Pause it without erasing.
/remember off
/remember on

Only a local model receives them.
Project decisions are separate.
/memory project""",
    "map": """Understand a project

See folders, links between files and
where the program starts.
/map
In full screen, walk between files.
/map browse
See one file.
/map src/app.py

Before a change, see what it reaches
and which tests cover it.
/map impact src/app.py
/map impact total

Web addresses and loops.
/map routes
/map cycles

A link marked guess comes from a name
or a shape, not from an exact import.
Excluded files never appear.""",
    "library": """Ask your own documents

Add a PDF, Word file, slides, notes,
saved web page or transcript.
/library add

Ask, in any language you like.
/library ask What does chapter 2 say?
Every sentence needs a quote that is
really in the document. The rest is
left out. A quote can be real and
still be misread, so check it.
/library cite 1

Choose which documents to use.
/library use 1 3
/library use all

Read, search or erase.
/library open 1 page 2
/library search river mud
/library remove 1

Documents stay on this computer, in
the profile that added them. Only a
local model reads them. Scanned pages
without text cannot be read.""",
    "study": """Study your own documents

Add notes or a book, then make cards.
Each question needs a real quote.
/library add
/study new 10
/study new 5 the digestive system

Go over what is due. Say how it was
and the next date adapts. Type H for
a hint. Esc pauses and keeps the rest.
/study review

Take an exam of up to 10 questions.
Corrections come at the end, and what
you missed goes back to review.
/study exam

See your progress and your cards.
/study progress
/study cards 1

Read the cards before you trust them.
A local model wrote them, so erase the
bad ones.
/study drop 4""",
    "research": """Research with many sources

In a chat you can also write
"search the web for" and your topic,
or type /research and answer.

Quick looks in a few places. Deep
splits the question and looks again.
Verify checks up to 3 statements,
split by a semicolon.
/research quick Why is the sky blue?
/research deep Is coffee healthy?
/research verify Bats are blind

You see the exact words and sites
first. Nothing leaves this computer
unless you say yes. No uses only your
library.

The answer comes first. A note after
each line says how far to trust it. A
check mark means independent sources
agree, not that it is proven. The
model can misread a real quote.

Choose where to look, or add your own
SearXNG search server or forum.
/research sources
/research sources off reddit
/research only=wikipedia TEXT

See every quote and rating, or study
what it could support.
/research open 1
/study research 1
/research cache clear""",
    "models": """Choose a model with facts

See speed, results and memory. Each
line says measured, estimate or
no data.
/tune

Answer two questions and get a
suggestion. You confirm the change.
/tune setup
/tune compare MODEL MODEL

Measure code skills with 30 tasks.
/eval run

Turn your own fix into a case. The
tests must fail before and pass
after it.
/eval case add
/eval case run
/eval case

See what your computer can hold.
/fit

Nothing here leaves this computer.""",
    "machines": """Share work between computers

Register the other computer and
select its model.
/nodes help
/nodes connect NAME

Let it receive jobs about a folder.
/fleet allow src
Add jobs and share them.
/fleet add reviewer | FILE | GOAL
/fleet share

If a permission expired, renew it.
/fleet allow
Files only travel encrypted. Use an
https:// address, or this tunnel in
another terminal and 127.0.0.1:18080.
ssh -N -L 18080:127.0.0.1:1234 PC

See what each computer received.
/fleet data
Take a permission back.
/fleet deny NAME""",
    "editor": """Editors, servers and hooks

Add PatchDawn to an editor with ACP
support. Use this command there.
patchdawn acp

Add an installed MCP server and only
the access it needs.
/mcp add NAME --read docs -- COMMAND
/mcp servers

Run your formatter after applying.
/hook add ruff format {files}
/hook""",
}

ABOUT = {
    "library": "/library",
    "study": "/study",
    "research": "/research",
    "models": "/tune /fit /eval",
    "context": "/context /compact",
    "memory": "/remember /memory",
    "map": "/map /index /refs /deps",
    "chats": "/chats /history /resume /rename /new /sessions /favorite /archive /fork",
    "model": "/setup /model /provider /doctor /fit",
    "theme": "/theme /ambient /effects /settings",
    "accessibility": "/settings_Accessibility",
    "goals": "/goal",
    "workspaces": "/workspace",
    "changes": "/diff /pick /apply /discard /test /check",
    "recovery": "/undo /rewind /tasks /continue /cancel /rollback /backups",
    "permissions": "/permissions",
    "privacy": "/privacy /offline",
    "extensions": "/skills /skill /plugins /plugin",
    "origins": "/why /replay",
    "away": "/away",
    "machines": "/fleet /nodes",
    "editor": "/hook /mcp",
}


def about(text):
    """Name the guide that explains a suggested command, if there is one."""
    exact, name = text.strip().replace(" ", "_"), text.partition(" ")[0]
    for wanted in (exact, name):
        for topic, names in ABOUT.items():
            if wanted in names.split():
                return topic
    return ""


def show(topic):
    """Page one topic or list known names without echoing untrusted input."""
    key = topic.strip().lower()
    if key in TOPICS:
        console_view.details(t(TOPICS[key]).splitlines())
        return
    title = t("Offline help") if key in ("", "topics") else t("Unknown help topic")
    console_view.details(
        [title, t("Choose a guide."), "", *("/help " + name for name in TOPICS)]
    )
