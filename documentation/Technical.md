# Technical guide

## Source map

- core/settings.py and urls.py configure Django, storage and routes.
- desk/models.py and migrations define recordings and events.
- desk/views.py handles authenticated uploads, background jobs, media, search and CSV export.
- desk/engine.py samples frames, runs YOLO11n and ByteTrack, applies event rules and saves annotated evidence.
- desk/phase.py implements camera inference, alert polling and recording management.
- desk/insights.py matches questions to example intents and filters saved events. Ask Vista has no external LLM.
- templates/ holds Django HTML, CSS and JavaScript. play.html draws overlays from saved tracking coordinates.
- private/ holds local uploads and evidence. db.sqlite3 and .key appear at startup.
- desk/tests.py covers access, event logic, tracking gaps, search and record management.

## Manual Windows setup from this directory's parent

    py -3.12 -m venv venv
    venv\Scripts\python.exe -m pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
    venv\Scripts\python.exe -m pip install -r requirements.txt
    venv\Scripts\python.exe manage.py test
    venv\Scripts\python.exe launch.py

For Linux use Python 3.12 and venv/bin/python. Launch from the directory containing manage.py.

## Interpretation

The detector supplies object boxes. The rules use normalized centers, time in place and person counts. An initial observation inside the rectangle can count as entry. A stationary bag with no nearby detected person can trigger a possible abandonment alert. Review the source before drawing conclusions. Automated tests do not establish real-world accuracy. The single background worker is intended for a local demonstration. Restarting the server during a job interrupts processing.
