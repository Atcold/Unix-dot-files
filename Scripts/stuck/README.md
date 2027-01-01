# stuck

`stuck` says why a Mac is slow in plain words and offers to quit the app behind it. It samples the load, the CPU, and macOS's memory pressure for a second, then prints one verdict, five coloured measures (programs waiting, CPU busy, memory pressure, compressed memory, and swap), and the three apps holding the most memory and CPU. Processes are grouped by the app macOS holds responsible for them, so the dozens of Chrome helpers count as one Google Chrome and a web view counts as the app that shows it.

The verdict is one of four cases:

- **Out of memory**: macOS reports memory pressure and processes queue for it while the CPU sits idle. The fix is to quit the app holding the most memory.
- **CPU hog**: the CPU is busy almost all the time. The fix is to quit the app using the most CPU.
- **Waiting on disk**: processes queue while the CPU and memory are fine, usually because of sync or scanning; it passes by itself.
- **Healthy**: nothing is holding the Mac up.

When it blames an app, `stuck` asks what to do: `q` asks the app to quit, so it saves its tabs and documents, `f` force quits it and loses unsaved work, and Enter leaves it running. It never offers system processes such as WindowServer.

## Example

```
$ stuck
  Verdict   OUT OF MEMORY — apps are waiting for memory, not for the CPU
            Quit Google Chrome (2.7G) and it should recover.
  ...
  Quit Google Chrome?  q quit · f force quit · Enter leave it
```

## Install

`make install stuck` from `Scripts/` links it into `~/.local/bin`. It needs only macOS and Python 3.12 or later.
