# Your first chat in PatchDawn

[Español](guia.md) · [Install PatchDawn](../README.md#start-a-conversation) · [Command reference](reference.md#command-guide)

Try finding a conversation you never named. All you need for the practice run is a browser. The simulator uses sample answers and leaves your files alone.

## Simulator

[Open the simulated terminal](https://perrodevs.github.io/patchdawn/#/en/terminal) to practice without installing PatchDawn. To use it offline, [download the project ZIP](https://github.com/Perrodevs/patchdawn/archive/refs/heads/main.zip), extract the entire folder and open **docs → index.html**. Keep the folder together. Choose **EN** and then **Simulated terminal**.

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

From 10.2.0 the installed app also has `/favorite` to mark the open chat, `/archive` to hide it without deleting it and `/fork` to continue in a copy. Repeat `/favorite` or `/archive` to undo.

## If you forgot the command

In PatchDawn 10.1.0 or later, type `/help find a chat about Saturn`. In full screen, press **Enter** once to put `/chats Saturn` on the input line for review. Press **Enter** again to search. Pick a chat with the arrows and press **Enter** to open it. An unnamed chat shows a hint about `/rename`.

Help recognizes English and Spanish phrases without calling a model. Try `/help cambiar el fondo` to find the background command. In line mode, type the suggested command yourself.

## If your chat is missing

In the app, check the profile and project above the list. In Companion, only the profile appears. Search checks titles and your own messages. If only the model mentioned Saturn, try a word you typed.

- Choose **Clear the search** or press **Ctrl+U** to remove the filter. Your chats stay saved.
- Use **Choose another profile to look in** to repeat the search in a profile you select. Each profile’s results stay separate.
- If you used a different project, reopen its folder with `/project`.
- An archived chat leaves the list and the search. Press **Tab** in `/chats` until you see archived chats.

## Try the first mission

Choose **Academy → Open PatchDawn**. Use `pwd` to see the current folder, `pd` to launch the assistant and `c` to chat without opening a project. There are 18 missions, including fixing a broken checkout and testing a change before applying it.

## Connect your own model

After [installation](../README.md#start-a-conversation), start a model in Ollama or start the local server in LM Studio with a model loaded. In your computer’s Terminal run `patchdawn`, press **C** and **Enter**, then use `/setup` to select the server and model. Check the connection with `/status`.

[Get help with setup](reference.md#troubleshooting-and-maintenance) · [Try a code change](reference.md#try-a-first-change) · [Change the background](reference.md#personalize-the-terminal)
