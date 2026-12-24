# Your first chat in PatchDawn

[Español](guia.md) · [Install PatchDawn](../README.md#start-a-conversation) · [Command reference](reference.md#command-guide)

Try finding a conversation you never named. All you need for the practice run is a browser. The simulator uses sample answers and leaves your files alone.

## Simulator

1. [Download the project ZIP](https://github.com/Perrodevs/patchdawn/archive/refs/heads/main.zip). The 10.0.0 installer is a separate download and does not include the guide.
2. Extract the whole folder. Inside it, open **docs → index.html** in your browser. Keep the other files next to it so the lessons and animations load.
3. Choose **EN** at the top, then **Simulated terminal**. On a phone, open the menu first.

Already have a copy of the repository on your Mac? From its top folder run `open docs/index.html`.

## Find an unnamed chat

Enter each line separately in the simulated terminal. Press **Enter** after each one.

```text
pd
c
Why does Saturn have rings?
/new
/chats Saturn
```

**Look for `/resume 1`** in a fresh simulator. Run it, then type `/history` to read the exchange. You found the conversation with a word you wrote.

| When you want to… | Use |
| --- | --- |
| Find a chat across saved conversations | `/chats Saturn` |
| Read messages in the open chat | `/history` |
| Name the open chat | `/rename Astronomy` |
| Open that chat later | `/resume Astronomy` |

In the installed app, use the arrow keys and **Enter** to open a search result. If the list is empty, clear the filter with **Ctrl+U** and check that you have the same profile and project open.

## Try the first mission

Choose **Academy → Open PatchDawn**. Use `pwd` to see the current folder, `pd` to launch the assistant and `c` to chat without opening a project. There are 18 missions, including fixing a broken checkout and testing a change before applying it.

## Connect your own model

After [installation](../README.md#start-a-conversation), start a model in Ollama or start the local server in LM Studio with a model loaded. In your computer’s Terminal run `patchdawn`, press **C** and **Enter**, then use `/setup` to select the server and model. Check the connection with `/status`.

[Get help with setup](reference.md#troubleshooting-and-maintenance) · [Try a code change](reference.md#try-a-first-change) · [Change the background](reference.md#personalize-the-terminal)
