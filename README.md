# Open Coding Lite

Ejen AI untuk coding, terus dalam Termux. Dia boleh baca projek awak, edit fail, dan run command, guna Gemini API. Ringan: Python sahaja, tak perlu pip.

> Projek ini (kod dan README) dibina sepenuhnya oleh Claude AI (Anthropic). Ia bukan produk rasmi Anthropic, Google atau OpenCode.

Masih versi awal. Kalau jumpa bug, buka Issue.

## Pasang (satu baris)
Perlukan API key Gemini dan Python 3.10+.

Windows (PowerShell):

    irm https://raw.githubusercontent.com/RC7-scripter/Opencoding-Lite-UwU4/main/install.ps1 | iex

Termux, Linux, macOS:

    curl -fsSL https://raw.githubusercontent.com/RC7-scripter/Opencoding-Lite-UwU4/main/install.sh | bash

Lepas tu taip `ocl`. 30+ tools dan 30+ skills dah siap (`/skills`).

## Cara guna

    mkdir cuba
    cd cuba
    ocl

Kemudian taip arahan biasa, contohnya:

    buat hello.py yang print hai, lepas tu run

Sebelum tulis fail atau run command, dia akan minta izin. Taip `y` untuk benarkan.

Nak chat dalam browser phone? Guna `ocl --web`.

## Command

| Command | Fungsi |
|---|---|
| `/help` | senarai command |
| `/doctor` | semak struktur projek dan tools yang tersedia |
| `/test` | kesan dan jalankan test suite projek yang disokong |
| `/plan`, `/build` | baca sahaja, atau boleh ubah |
| `/undo` | batalkan edit fail terakhir (bukan kesan command) |
| `/auto` | terus benarkan edit fail |
| `/init` | buat `AGENTS.md` untuk projek |
| `/sessions`, `/resume ID`, `/new` | urus sesi |
| `/compact` | ringkaskan sejarah chat |
| `/model NAMA` | tukar model |
| `/skills`, `/todo`, `/tokens`, `/mcp` | lihat maklumat |
| `!command` | run command shell sendiri |
| `@fail` | lampirkan fail |
| `/exit` | keluar (terminal) |

## Skills dan command sendiri

- Skill: letak fail `.md` dalam `~/.ocl/skills/` atau `.ocl/skills/`. Baris pertama ialah penerangan.
- Command: `.ocl/commands/nama.md`, panggil dengan `/nama`. `$ARGS` diganti dengan teks selepasnya.

## Tetapan (`~/.ocl/config.json`)

    {
      "allow": ["git status"],
      "mcp": {
        "demo": {"command": ["python", "/data/data/com.termux/files/home/open-coding-lite/tests/fake_mcp.py"]}
      }
    }

`allow` ialah command tepat yang tak perlu tanya izin. MCP hanya sokong server stdio (tools sahaja); server yang guna protokol 2026-07-28 sahaja tak disokong.

## Kalau ada masalah

- Key ditolak: `rm ~/.ocl/key`, run `ocl` semula.
- Model tak jumpa: `ocl --models`, lepas tu `ocl --model NAMA`.
- HTTP 429: kena had API. Tunggu sekejap.
- Kemas kini: `ocl update`.

## Keselamatan

Baca dulu setiap command sebelum benarkan, sebab ia boleh capai apa sahaja yang Termux boleh. Jangan kongsi link `--web` atau API key. Isi fail yang dibaca ejen akan dihantar ke Gemini API.

## Lesen

MIT

## Ciri agent
- `/team tugas`: architect, reviewer dan tester (baca sahaja) bantu agent utama.
- `/debug command`: run, cari punca, baiki, run semula (maksimum 3 kali).
- `/memory`, `/forget`: nota projek, disimpan dalam `~/.ocl`, bukan dalam repo.
- Tools `project_map` dan `quality_check`: imbasan ringkas, bukan jaminan kod selamat.
- Skill `roblox`: panduan Luau. Ejen tak boleh kawal Roblox Studio.
