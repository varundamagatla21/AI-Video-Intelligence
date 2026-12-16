# Vista — AI Video Intelligence and Surveillance Analytics

This folder includes the base project, playback upgrade and Phase 2. Do not run the older installers.

## First start on Windows

1. Install 64-bit Python 3.12 if it is missing. Extract the whole ZIP to a new, writable folder such as C:\Projects\AI-Video-Intelligence. Keep the folder together.
2. If you want your existing Vista recordings and account, follow documentation/Keep-your-data.txt BEFORE launching. For a new copy, skip this step.
3. Stop other Vista servers with Ctrl+C. Double-click Start.bat. First setup needs internet and may take several minutes. It builds venv locally and installs the CPU packages. The model is already included.
4. On a new database, create your own administrator username. Email is optional. Enter your password twice. Windows hides it while typing.
5. Keep the terminal open. Visit http://127.0.0.1:8010/ if your browser does not open. Login and choose Analyze video, then Run demo.
6. Wait for Complete and click Play. For real footage choose Analyze upload with a file in sample_videos. See documentation/Demo.md.

## Next time

Double-click Start.bat again. Wait for analysis to finish before pressing Ctrl+C to stop. If you move the project, recreate the virtual environment in the new location. Never share a used project directory. Share the original clean ZIP instead.

## Troubleshooting

- For port 8010 already in use, stop the earlier server before launching.
- If installation stops, check the internet connection and Python version. Run Start.bat again. To rebuild, close Vista and rename only the generated venv directory to venv-old.
- To reset an account password open Command Prompt beside manage.py and run venv\Scripts\python.exe manage.py changepassword YOUR_USERNAME
- For browser playback use Chrome and H.264 MP4 or WebM. Videos must be at most 150 MB. Large files can take time on CPU.
- Use this development build locally with trusted files and users. All signed-in users can read recordings. Assign upload and management permissions from Admin. The default database is SQLite. If PGDATABASE is set, the configuration instead requests PostgreSQL, which requires a configured server and psycopg.

See documentation/Technical.md for manual setup and the source map. See documentation/Credits.md for model and clip attribution.
