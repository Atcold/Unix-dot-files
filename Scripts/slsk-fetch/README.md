# slsk-fetch

Queues one good copy of each song in a list through [slskd](https://github.com/slskd/slskd)'s API, and writes the songs that have arrived as an `.m3u` playlist, which Navidrome imports from the music folder.

    slsk-fetch songs.csv [--limit N] [--dry-run] [--playlist NAME]

`songs.csv` has the columns `artist` and `title`. The script starts one search per song, two seconds apart, and keeps FLAC files and MP3 files of 320 kbps or more whose name contains the title and whose path names the artist. It skips tributes, covers, and karaoke. Of the files left, it queues FLAC before MP3, then a user with a free upload slot, then the fastest upload.

Every outcome goes to `~/.local/state/slsk-fetch/results.csv`. The next run skips songs marked `queued`, `unsure`, or `rejected`. A song marked `missing` is searched again by title alone, and a file found that way whose path doesn't name the artist is queued as `unsure`, for a listen before trusting it. To reject a wrong file, set its status to `rejected`.

## Install

    ln -s ~/.settings/Scripts/slsk-fetch/slsk-fetch.py ~/.local/bin/slsk-fetch

## Settings

- `~/.config/slsk-fetch/key`: an slskd API key (mode 600), also listed under `web.authentication.api_keys` in `slskd.yml`.
- slskd's API at `http://127.0.0.1:5030`, and its downloads folder at `~/Music/soulseek/downloads`, are set at the top of the script.
