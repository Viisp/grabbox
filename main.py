import sys

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        from grabbox.selftest import run

        run(*sys.argv[sys.argv.index("--selftest") + 1:][:4])
    else:
        from grabbox.app import run

        run()
