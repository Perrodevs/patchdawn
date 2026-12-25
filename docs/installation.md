# Install PatchDawn from a trusted checkout

[En español](#instalación-en-español) · macOS and Linux · Python 3.12–3.15

From the root of a **trusted source checkout**, run this once to install the matching stable release from GitHub. This is a local preview. Keep the source folder for removal.

```sh
sh tools/bootstrap/install.sh
```

Confirm the displayed release before downloading it. Enter cancels. The script looks for a supported Python, including versioned commands such as `python3.14`. If it cannot find one, it stops before downloading anything. Choose a compatible Python from python.org on macOS or your Linux package manager and rerun the command. The script never runs a package manager, installs a model or edits your shell settings.

It fetches the release for the exact `VERSION` in this checkout. A checkout ahead of the latest published release will stop. A checkout behind it selects that older release. The installed features come from the release ZIP. To work from your reviewed local sources instead, use `python3 -I install.py` with a compatible Python, then `python3 -I install.py --check` with the same interpreter. The local installer also supports `--native` for the optional Rust index.

## What gets checked

1. The repository identity, stable tag, asset name, URL, byte length and SHA-256 fingerprint in the GitHub API must match. Downloads respect PatchDawn's offline mode.
2. `SHA256SUMS.txt` must contain the one expected line. The ZIP bytes must match the digest **before** the installer opens the archive. These two checks share a trust source. They cannot protect against a compromised publisher.
3. Only installer and runtime sources are extracted to a temporary location. Links, duplicate paths and paths outside the release are rejected.
4. The installer runs in isolated Python mode. Its `--check` and `~/.local/bin/patchdawn --version` must both succeed before the bootstrap reports verification. If the final check fails after replacement, inspect the installed version before retrying. A failed check does not undo a replacement.

If `patchdawn` is missing from your shell's search path, use `~/.local/bin/patchdawn`. For this terminal only, you can run `export PATH="$HOME/.local/bin:$PATH"`.

## Get a first answer

At the interactive prompt, you decide whether to check for LM Studio on port 1234 and Ollama on port 11434. Both checks use the loopback address. Start your local server and load a chat model first. PatchDawn filters out models marked as remote and suggests an available model if a catalog estimate fits your RAM. Sizes assume quantized models. Actual memory use depends on the model file and context length.

Pick a number. Approving the test sends one fixed greeting with no tools, project files or chat history. It may load the model into memory. PatchDawn shows a completed reply and asks separately whether to save the selection. Skipping or losing the connection leaves your old selection in place. Use `/setup` in PatchDawn to select a model later and `/doctor` to check your configuration.

## Go back or remove

- Run `patchdawn rollback` to swap to the saved launcher. Reinstalling the same version keeps a different older version when available.
- The installer creates `~/.local` and `~/.local/bin` with permissions no wider than 755 even when the shell uses `umask 0002`. If someone else owns a folder or can write to it, PatchDawn installs and says that `patchdawn rollback` will not work. A link to a private folder of yours is fine. Only change permissions if you own the folders and know that they are meant for your exclusive use. Never use `sudo` to install PatchDawn.
- Close PatchDawn, then run `python3 -I install.py --remove` from the reviewed checkout. This removes the recognized command, its managed shortcuts and rollback copy. **Press Enter to keep your data**. Noninteractive removal always keeps it.
- For a recognized, private default store only, typing `DELETE` at the separate prompt permanently removes known session files, settings and internal database backups from `~/.local/share/continuum-code`. Back them up first. Custom `CONTINUUM_HOME` paths, projects, exports, subfolders and unrecognized files remain. Linked files, busy sessions or changed contents can stop cleanup. Removal happens one file at a time. Close editors as well. A process that already has an open file can still write to it. If cleanup stops, check the reported private `.removal-…` folder for a file captured during a concurrent save. Keep it for review. Files removed earlier are not restored.

## Instalación en español

En macOS o Linux, abre la raíz de una copia de confianza del código y ejecuta `sh tools/bootstrap/install.sh`. Si falta Python 3.12–3.15, elige una versión compatible e inténtalo de nuevo. El script no instala Python. Con tu permiso descarga la versión estable indicada en tu copia y verifica la suma antes de abrir el ZIP. Si falla, revisa el mensaje. Para consultar la versión usa `~/.local/bin/patchdawn --version`.

Enciende LM Studio u Ollama y carga un modelo de chat. Si aceptas la búsqueda, elige un número y autoriza el saludo de prueba. Guardar el modelo es opcional. Puedes cambiarlo después con `/setup`.

Para volver a la versión guardada usa `patchdawn rollback`. Para desinstalar, cierra PatchDawn y ejecuta `python3 -I install.py --remove` desde esta copia. **Enter conserva tus datos**. Escribir `DELETE` en la segunda pregunta borra las conversaciones, los ajustes y los respaldos internos reconocidos en la carpeta predeterminada. Haz una copia antes. Se conservan proyectos, exportaciones, archivos desconocidos, subcarpetas y ubicaciones personalizadas. La limpieza avanza archivo por archivo. Cierra también los editores. Si hay conflicto, revisa la carpeta privada `.removal-…` que indica el mensaje. Puede contener una edición reciente. Los archivos ya eliminados no se recuperan automáticamente.
