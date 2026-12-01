# Strike Witches: Hakugin no Tsubasa — English patch (Xbox 360)

A full English translation of the Japanese Xbox 360 game *Strike Witches: Hakugin no Tsubasa*
(ストライクウィッチーズ -白銀の翼-, CyberFront, 2010).

- All story scenes in all five routes, plus the base-room conversations
- Menus, options, the base room, results screens and the in-game story controls
- English menu and results graphics

This repository contains **no game files**. You apply the patch to your own copy of the game and its title update.
Every file is checked before and after patching.

Tested on real hardware (RGH console, Aurora).

## Installation

### What you need

- An RGH/JTAG Xbox 360.
- The game files from your own Japanese disc (the folder that contains `default.xex` and `media`).
- Title update 81 for the game: `TU_11KC1UJ_0000004000000.0000000000081` (copy it from your console or your backup).
- A Windows PC with **Python 3** ([python.org](https://www.python.org/downloads/)). When you install it, tick
  **"Add python.exe to PATH"**.
- **xdelta3** for Windows ([download](https://github.com/jmacd/xdelta-gpl/releases)).

### Steps

1. **One time only:** open Command Prompt and type `pip install pycryptodome`, then press Enter.
2. Download `strike-witches-360-english-1.0.zip` from the [Releases](../../releases) page and unzip it.
3. Put the xdelta3 program in that unzipped folder and rename it to **`xdelta3.exe`**.
4. Copy the game folder from your console to your PC.
5. Open Command Prompt in the unzipped folder (type `cmd` in the File Explorer address bar and press Enter).
   Type `python apply.py ` (with a space at the end), drag the **game folder** into the window, add a space, drag the
   **title update file** into the window, and press Enter. It looks like this:

   ```
   python apply.py "D:\Games\Strike Witches" "D:\TU\TU_11KC1UJ_0000004000000.0000000000081"
   ```

6. Wait for `Successfully patched ... files`.
7. Copy the patched game folder to your console.
8. In Aurora, **turn off the title update** for this game. It is now built into the game.

### If something goes wrong

- If a file isn't the version the patch expects, the patcher stops and tells you which file.
- **To undo:** the originals are saved in a folder next to your game folder called `<game folder>_backup`.

## Technical details

### Why a TU step?

The English menu text lives in `default.xex`, which the title update replaces. `bake_tu.py` builds the updated
`default.xex` from your disc file and your title update. The English xdelta is then applied on top of that, so the
patch never has to carry the game's code. You can read `bake_tu.py` and `lib\` before you run them. They need only
the Python standard library plus `pycryptodome` (reading the title update needs AES).

`apply.py` also accepts `--xdelta <path>` if xdelta3 is somewhere else (it also looks on your PATH).

### Files

| File | What it does |
|---|---|
| `apply.py` | Checks your files, builds the TU-updated `default.xex`, applies every patch, verifies the results |
| `bake_tu.py` | Builds the TU-updated `default.xex` on its own (`python bake_tu.py <default.xex> <TU file> <out.xex>`) |
| `patches\` | One xdelta per changed file |
| `manifest.txt` | `path`, SHA-1 before and SHA-1 after for every patched file (separated by `\|`) |
| `make_release.py`, `verify_release.py` | Used to build and check this release (they expect the author's folders) |

## Credits

- **Kirby0Louise** — the original Xbox 360 English fan patch (route 1 and menus). Its menu graphics and route 1 work
  are the base of this patch.
- **Halcon Negro** — the PSP English translation, *Strike Witches: Silver Wings Texture Pack* 1.0
  ([GBAtemp thread](https://gbatemp.net/threads/strike-witches-silver-wings-psp-texture-pack.633540/),
  [GameBrew](https://www.gamebrew.org/wiki/Strike_Witches_-_Silver_Wings_Texture_Pack_PSP)). Its story translation is
  the main source of the English story text in routes 2 to 5.
- The base-room conversations, which the PSP pack doesn't cover, were translated fresh for this patch.
- *Strike Witches: Hakugin no Tsubasa* © CyberFront. This is an unofficial fan project, not affiliated with the
  rights holders. Please buy the game.

## License

- The scripts are MIT (`LICENSE`).
- `lib/stfs.py`, `lib/xexcommon.py`, `lib/xexpatch.py` and `lib/xexbuild.py` follow Xenia's code
  (BSD, `lib/LICENSE-xenia.txt`).
- `lib/lzx.py` is a port of libmspack's LZX decoder (LGPL-2.1, `lib/LICENSE-libmspack-LGPL-2.1.txt`).
- The patches contain only the translation work. The game itself is not included.
