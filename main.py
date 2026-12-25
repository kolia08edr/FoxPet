import sys

from fox.updater import run_if_asked

if __name__ == "__main__":
    code = run_if_asked()
    if code is None:
        from fox.app import run

        code = run()
    sys.exit(code)
