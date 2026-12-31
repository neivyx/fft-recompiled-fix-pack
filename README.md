# Fix pack for Final Fantasy Tactics Recompiled v0.1.0

Three fixes and three optional settings for [NJH-1001's Final Fantasy Tactics Recompiled](https://github.com/NJH-1001/FinFanTacRecomp). You need your own copy of that project, already set up with your own disc.

It exists because saves were freezing for players and the project has had no update since September 2026. All credit for the game port goes to NJH-1001, and for the engine to the psxrecomp team. This pack is unofficial. If the project takes in these fixes, use the project instead.

## What it changes

| | |
|---|---|
| **Save freeze** | The game no longer hangs at "Checking Memory card" when a card has a save on it. |
| **Keyboard settings** (Mac, Linux) | `keybinds.ini` is now read. Before, it was ignored. |
| **Widescreen** | Story scenes no longer drop to 4:3 when no characters are on screen. |

It also asks about three settings, which you can change later in the launcher:

- widescreen (16:9) in battles and story scenes
- faster loading: 4x disc drive, while the game itself keeps its normal speed
- sharper picture: OpenGL at 4x, which needs a fair graphics card

## Install

1. Back up your `saves` folder. The pack does not touch it, but it costs nothing.
2. Close the game.
3. Start the installer and give it the game's folder when it asks.
   - **Windows:** double-click `Install Fixes.bat`.
   - **Mac and Linux:** run `python3 install_fixes.py` in a terminal, from this folder.

It rebuilds the game with the kit's own tools, so it can take several minutes. If anything fails, it puts the original files back.

To remove it, run the same command with `--undo`:

    python3 install_fixes.py --undo

On Windows: `"Install Fixes.bat" --undo` in a Command Prompt.

## Tested

On an Apple Silicon Mac, starting from a fresh v0.1.0: install, loading a save that froze before, saving over it, and undo. **Not yet tested on Windows, Linux or an Intel Mac.** Widescreen is unchecked in later maps, big spells and win or lose screens.

## No game files here

This pack holds only the changes and an installer. It has no disc data, game code, BIOS or saves, and please do not post any.

## License

`patches/1` and `patches/2` change psxrecomp, which is under the PolyForm Noncommercial License 1.0.0 (`LICENSE-psxrecomp.txt`), so they are under the same license: free to use and share, not to sell. `patches/3` changes a settings file that belongs to NJH-1001's project, which states no license.

Made with help from Claude. Not affiliated with Square Enix or Sony.
