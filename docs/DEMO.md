# Sprint 1 demo: the tablet and the laptop (BE-08)

The back end runs on a laptop. The tablet runs the Remini app and reaches the laptop over the same
Wi-Fi. Photos load from the laptop, faces are read on the tablet, and only the results are saved
(NFR-4).

## Before the review (about 10 minutes)

**1. One network for both.** Put the laptop and the tablet on the same Wi-Fi. University Wi-Fi
often stops devices from reaching each other, so a phone hotspot is the safer choice. On a
hotspot the laptop usually keeps the same IP each time.

**2. The database** (on the laptop, in `Remini-BE`, with the virtual environment active):

```powershell
docker compose up -d
alembic upgrade head
python -m scripts.seed --reset
```

`--reset` deletes earlier test sessions and adds her 8 past sessions again (the newest is
yesterday), so the dashboard has a history and the new card is easy to spot at the top. Leave it
out to keep the sessions saved from the app; add `--no-history` for an empty dashboard.

**3. The laptop's IP and the lines to use:**

```powershell
python -m scripts.network_info
```

It prints the laptop's IP on this network and the exact lines for steps 4 to 6. Copy its
`MEDIA_BASE_URL=...` line into `.env`, and write the IP in the README (*Tablet demo*).

**4. Start the server** so other devices can reach it. No `--reload` for the demo:

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The first time, Windows asks about the firewall: allow **Private networks**. If the Wi-Fi is set
as Public, change it in *Settings → Network & internet → Wi-Fi → (the network) → Network profile
type → Private*.

**5. Check from the tablet's browser.** Both must open (the script prints them with the real IP):

- `http://<IP>:8000/health` shows `{"status":"ok"}`
- `http://<IP>:8000/media/01-old-house-jeddah.jpg` shows a photo

**6. Run the app on the tablet** (front-end team), with the line the script printed:

```bash
flutter run --dart-define=API_URL=http://<IP>:8000 --dart-define=TEST_PATIENT_ID=a1b2c3d4-0000-0000-0000-000000000001
```

Add `--dart-define=FAKE_CAMERA=true` if real reactions (ARP-84) aren't ready: the app then reads
made-up reactions.

## The demo

1. The dashboard shows فاطمة and her 8 past sessions (none with `--no-history`).
2. Start a session. The camera check passes and the photos load one by one from the laptop.
3. While each photo shows, the tablet reads her reaction. The camera picture never leaves the
   tablet.
4. End the session. The app sends the results and the server saves them.
5. The summary shows how many photos got each reaction.
6. Back on the dashboard, the new session has its own card.
7. **Proof of NFR-4**, on the laptop:

   ```powershell
   python -m scripts.check_no_images
   ```

   It shows that no table can hold an image, lists the last session's reaction rows (only the
   result, model version and time for each photo), and ends with `PASS`.

## If something goes wrong

| Problem | Fix |
|---|---|
| The tablet can't open `/health` | Same Wi-Fi on both? Firewall allowed for Private networks, and the Wi-Fi set to Private? If it still fails, use a phone hotspot. |
| `/health` opens but photos don't | `MEDIA_BASE_URL` still has `127.0.0.1` or an old IP. Run `python -m scripts.network_info`, fix `.env`, restart the server. |
| The IP changed (new network, restart) | Run the script again, update `.env`, restart the server, and run the app again with the new `API_URL`. |
| The app shows made-up data | The app still reads its mock data instead of the API: the front end needs its `HttpPatientApi`. |
| The app finds no patient | `TEST_PATIENT_ID` isn't the seeded patient, or the seed wasn't run (step 2). |
| A page waits, then shows an error | The database isn't running: `docker compose up -d`. |
| An installed APK can't reach the laptop | Internet access is declared only for debug builds: the front end must add it to the main `AndroidManifest.xml`, or use `flutter run`. |
