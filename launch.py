"""Set up the local database, then open Vista when Django accepts requests."""
import os
import socket
import time
import threading
import webbrowser
from pathlib import Path

def open_browser():
    for _ in range(60):
        try:
            with socket.create_connection(('127.0.0.1', 8010), timeout=1):
                pass
        except OSError:
            time.sleep(.5)
        else:
            webbrowser.open('http://127.0.0.1:8010/')
            return

def main():
    os.chdir(Path(__file__).resolve().parent)
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
    import django
    django.setup()
    from django.core.management import call_command
    from django.contrib.auth import get_user_model
    with socket.socket() as check:
        try:
            check.bind(('127.0.0.1', 8010))
        except OSError:
            raise SystemExit('Port 8010 is busy. Stop any older Vista server with Ctrl+C and try again.')
    call_command('migrate',interactive=False)
    if not get_user_model().objects.filter(is_superuser=True).exists():
        print('Create your local admin account. Password typing is hidden.')
        call_command('createsuperuser',interactive=True)
    print('Open http://127.0.0.1:8010/ and keep this window open.')
    threading.Thread(target=open_browser,daemon=True).start()
    call_command('runserver','127.0.0.1:8010',use_reloader=False,insecure_serving=True)

if __name__=='__main__':
    main()
