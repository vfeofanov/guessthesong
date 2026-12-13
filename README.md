# DIY music timeline cards

Make your own "guess the year" music cards: a QR code on the front, artist / year / title on the back.
Scanning a card with the player page plays the song (full track on Spotify, or a 30-second Deezer preview)
without showing what it is.

## 1. Put the player page online (once)

The QR codes point to `docs/index.html`, so it needs a public HTTPS address. Easiest is GitHub Pages:

1. Create a GitHub repository and push this folder.
2. Repository → Settings → Pages → "Deploy from a branch", branch `main`, folder `/docs`.
3. Your player is now at `https://<your-username>.github.io/<repo-name>/`.

Any static host (Netlify, Cloudflare Pages, …) works too. Decide the address **before** printing:
it is baked into every QR code.

## 2. Make the cards

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# a) Export your Spotify playlist as CSV at https://exportify.net
# b) Find Deezer matches and original release years:
.venv/bin/python prepare_songs.py my_playlist.csv -o songs.csv

# c) Open songs.csv in a spreadsheet and check rows with a note in the "check" column.
#    Fix "year", "artist" or "title" as needed (the "check" column itself is ignored).

# d) Build the printable PDF:
.venv/bin/python make_cards.py songs.csv --base-url https://<your-username>.github.io/<repo-name>/ -o cards.pdf
```

You can also write `songs.csv` by hand. Columns: `artist,title,year,spotify_id,deezer_id`.
Either ID can be left empty, but a card needs at least one.

**Printing:** double-sided, *flip on long edge*, 100% scale. Print one test sheet first and hold it
against a light to check the fronts and backs line up. Cards are 65 mm squares, 12 per A4 sheet
(change with `--size`). For Chinese/Japanese titles pass a font that has those characters, e.g.
`--font "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"`.

## 3. Play

Open the player page on the DJ's phone, choose **Spotify** or **Deezer preview** at the top, tap
**Scan card** and point the camera at a card. Scanning with the phone's normal camera app also works,
but then each card opens a new browser tab.

- **Deezer preview:** works immediately, no account needed. Plays 30 seconds.
- **Spotify:** full songs, needs Spotify Premium and a one-time setup:
  1. Create an app at [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard)
     (tick "Web API" and "Web Playback SDK").
  2. Add the player address (exactly as shown in the page's ⚙️ settings) as a Redirect URI.
     For local testing use `http://127.0.0.1:<port>/`, Spotify doesn't accept `localhost`.
  3. In the player's ⚙️ settings paste the Client ID and press *Connect Spotify*.

  On a computer, songs play in the browser itself. Phone browsers can't do that, so the page remote-controls
  the **Spotify app**: open it once (play and pause anything), then pick the phone under "Play on".
  Keep the player page on screen during the game: the Spotify app, notifications and the lock screen
  show the song name. Spotify limits how many people can log in to an app in development mode, but only
  the DJ's account needs to.

If a card has no version in the selected source, the player switches to the other one automatically and
says so.
