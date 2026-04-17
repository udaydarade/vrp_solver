# VRP Solver

A Vehicle Routing Problem solver with a web-based UI.  
Supports TSP, mVRP, VRPTW, and TD-VRPTW depending on the configured constraints.

## Setup

### 1. Go to the project directory

```bash
cd ~/Desktop/ceproject
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
```

### 3. Activate the virtual environment

```bash
source .venv/bin/activate
```

### 4. Install dependencies

```bash
pip install -r backend/requirements.txt
```

## Running the Project

Open two terminals.

### Terminal 1: start the backend

```bash
cd ~/Desktop/ceproject
source .venv/bin/activate
python backend/app.py
```

The backend will run at:

```text
http://localhost:5000
```

### Terminal 2: start the frontend

```bash
cd ~/Desktop/ceproject/frontend
python3 -m http.server 8000
```

Open this in your browser:

```text
http://localhost:8000
```

## Development Workflow

If you change backend code, stop the backend with `Ctrl+C` and run it again.

If you want auto-reload during development, you can use:

```bash
cd ~/Desktop/ceproject/backend
flask --app app run --debug
```

If you change frontend code, just refresh the browser.

## Important

Make sure `frontend/app.js` points to:

```javascript
http://localhost:5000
```

If you get a CORS error, ensure this is in `backend/app.py`:

```python
from flask_cors import CORS
CORS(app)
```

## Deactivating the Environment

When you are done:

```bash
deactivate
```

## Project Structure

```text
ceproject/
├── backend/
│   ├── app.py
│   ├── models/
│   ├── solver/
│   └── utils/
└── frontend/
    ├── index.html
    ├── style.css
    └── app.js
```