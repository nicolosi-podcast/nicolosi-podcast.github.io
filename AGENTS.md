# Podcast operating instructions

- Podcast: Николай. Запутанная частица; studio: Всё в порядке.
- Follow the user's migration order. Do not research alternative hosting.
- GitHub Pages serves only generated feed.xml. S3 stores public MP3 and covers.
- Never commit credentials, drafts, audio masters, archives, local logs or unpublished material.
- YAML contains PUBLIC metadata only. Keep iCloud archive separate from this repository.
- Preserve every published GUID and publication date. published.yaml is append-only identity history.
- INTRO (2c6766ba-f5fa-48e3-9d1d-746b22cd8c82) must remain a trailer.
- Keep the old episode (a98ae9a7-61f0-4a0b-b308-ff25897607a3) until migration is verified and user approves replacement. Replacement audio gets a new GUID.
- Never overwrite published S3 object keys. Preserve original bytes; inspect with FFmpeg, never transcode automatically.
- Do not measure loudness or True Peak: the user opted out. Use FFprobe for format, duration and bitrate only.
- publish.py defaults to review only. An explicit user approval is required for upload/publication. Never type its approval phrase on the user's behalf without approval of that concrete episode.
- Pushes run checks only. Deploy via workflow_dispatch with PUBLISH only after the user's explicit approval of the prepared feed. No automatic rerun after media/metadata changes without checking approval still applies.
- Do not configure Mave 301 until the new public RSS passes external validators, HEAD/Range and listening checks. Do not submit a new podcast to directories.
- Keep Mave and redirect for at least four weeks after switch; longer if free. Do not delete Mave podcast.
- Provider migration: change storage configuration and media URLs, keep feed_url, GUIDs, publication dates and audio hashes.
- Routine validation: python generate_rss.py; python validate.py. Use --full-hash after migration or media upload, not every routine check.
- Do not claim Podbase, Cast Feed Validator, real player seeking or Russia availability have passed without evidence.
- Keep status updates concise. Read only the files needed; avoid repeating research or full archive scans.
