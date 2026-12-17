# Tools

Python 3. Install `pycryptodome` for the package reader and `pefile capstone` for the executable tools.

Environment:

- `RL_GAME_DIR`: the game's install folder (the one holding `Binaries` and `TAGame`).
- `RL_KEYS`: a text file with one base64 AES-256 key per line. No keys ship with this repository. `extract/find_key.py RocketLeague.exe SomePackage.upk` scans the executable for the key that decrypts a package header. Community key lists for the package format also work.
- `RL_EXE`: optional, overrides `$RL_GAME_DIR/Binaries/Win64/RocketLeague.exe`.

## extract

| Script | Does |
|---|---|
| `rlupk.py` | Package reader: AES-ECB header, zlib chunks, name, import and export tables, tagged properties. |
| `dump.py PACKAGE PREFIX` | Prints the properties of every export whose full name starts with PREFIX. |
| `ue3script.py PACKAGE REGEX` | Decompiles the UnrealScript of matching functions. `--stats` checks every function decodes. |
| `findexport.py NAME FILE...` | Which packages define an export of that name. |
| `upk_header.py PACKAGE` | Header summary. |
| `find_key.py EXE PACKAGE [STEP]` | Finds the header key in the executable. |
| `hitboxes.py` | Every car body's hitbox preset, read from `TAGame.upk`, `Startup.upk`, the `body_*_SF.upk` packages and `Coalesced_INT.bin`, written as JSON (`data/hitboxes.json`). |

Examples:

    python3 extract/dump.py $RL_GAME_DIR/TAGame/CookedPCConsole/TAGame.upk Archetypes.CarComponents.CarComponent_Dodge
    python3 extract/ue3script.py $RL_GAME_DIR/TAGame/CookedPCConsole/TAGame.upk '^Car_TA\.HasDodgeInput$'
    python3 extract/hitboxes.py > ../data/hitboxes.json

## re

| Script | Does |
|---|---|
| `natives.py NAME [--dis N]` | Finds native exec functions through the GNatives name table and disassembles them. |
| `ann.py VA N [--noret]` | Disassembles N instructions from a virtual address and prints the float behind each RIP-relative load. |
| `fields.py PACKAGE CLASS` | A class's properties in export order (reverse of their memory order). |
| `xref_disp.py 0xDISP` | Instructions that write to `[reg + DISP]`, for matching a field offset to its writers. |
