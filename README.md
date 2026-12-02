# NexaTech Systems

NexaTech is a computer sales application with a custom PC builder. Customers can select simulated hardware, check compatibility and stock, and save printable quotations in Kenyan shillings (KES).

The app uses HTML, Tailwind CSS and JavaScript, with a Python Flask backend, Cloud Firestore, and Firebase Authentication.

## Run locally

From the project folder in PowerShell, install dependencies with Python 3.14 and Node.js 24.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --cache .npm
npm.cmd run build:css
```

For a local demo with SQLite, seed the catalog and start Flask.

```powershell
.\.venv\Scripts\python.exe -m flask --app wsgi catalog seed
.\.venv\Scripts\python.exe -m flask --app wsgi run
```

Open the [PC builder](http://127.0.0.1:5000/builder).

## Firebase

Enable Email/Password sign-in and configure Google Application Default Credentials for your Firebase project. Then start Flask from the same PowerShell session.

```powershell
$env:NEXATECH_FIREBASE_PROJECT_ID = 'your-firebase-project-id'
$env:NEXATECH_FIREBASE_WEB_API_KEY = Read-Host 'Firebase Web API key'
.\.venv\Scripts\python.exe -m flask --app wsgi firebase catalog-seed
.\.venv\Scripts\python.exe -m flask --app wsgi run
```

## Checks

Run `.\.venv\Scripts\python.exe -m pytest -q` for local tests. GitHub Actions builds Tailwind and runs the full suite with Firebase emulators.

Inter is bundled under the [SIL Open Font License 1.1](frontend/static/fonts/OFL-Inter.txt). Hardware artwork was generated with OpenAI ImageGen.
