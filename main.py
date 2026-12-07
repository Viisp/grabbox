import sys

if __name__ == "__main__":
    from grabbox import updater

    updater.activate()          # yt-dlp plus récent téléchargé par GrabBox : avant tout import de yt_dlp
    if "--update-ytdlp" in sys.argv:
        print(updater.check(force=True) or "déjà à jour", updater.active_version())
        sys.exit(0)
    if "--selftest" in sys.argv:
        from grabbox.selftest import run

        run(*sys.argv[sys.argv.index("--selftest") + 1:][:4])
    else:
        from grabbox.app import run

        run()
