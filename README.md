# CineWave Agent API

The **CineWave Agent API** is a FastAPI-based service that connects to the [`cinewave-core-api`](../cinewave-core-api/). It enables interaction with movie data, showtimes, booking functionality, and more — powering the AI agent operations on the CineWave web portal ([`cinewave-portal`](../cinewave-portal/)).

## ✨ Features

* **CineAgent** is a virtual AI agent that provides information about the company, manages movie bookings, and assists with all cinema-related services.
* Connects to the [`cinewave-core-api`](../cinewave-core-api/) for real-time data
* Chat-style interaction through REST API calls.
* Supports core CineWave functionalities:

  * List movies
  * View showtimes
  * Manage bookings
  * And more — all from your http(s) calls.
* Modular and maintainable **FastAPI** project structure
* Interactive API docs available at `/docs`

## 📁 Folder Structure

```text
cinewave-agent-api/
├── config/                # Agent and related configuration and constants
├── models/                # Pydantic models (ChatMessage, ChatHistory, etc.)
├── services/              # Business logic and DB operations
├── routers/               # API route definitions
├── .env.example           # Example environment configuration
├── .gitignore             # Files to exclude from version control
├── main.py                # FastAPI app entry point
├── README.md              # Project documentation
└── requirements.txt       # Project dependencies
```

## 🚀 Getting Started

### 1. Create a virtual environment

```bash
python -m venv .venv
```

### 2. Activate the virtual environment

#### 🔵 On **macOS/Linux**

```bash
source .venv/bin/activate
```

#### 🔵 On **Windows** (CMD)

```cmd
.venv\Scripts\activate.bat
```

#### 🔵 On **Windows** (PowerShell)

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Copy the `.env.example` file and rename it to `.env`, then fill in the required values.

```bash
cp .env.example .env  # On Windows: use copy .env.example .env
```

> [!NOTE]  
> You can copy and modify from a `.env.example` if provided.

### 5. Start the Core API

Make sure the [`cinewave-core-api`](../cinewave-core-api/) is running and accessible.

### 6. Start the Server

Since [`cinewave-core-api`](../cinewave-core-api/) is already running on the default FastAPI port (`8000`), we need to run this API on a different port, as configured in the `.env` file (`FAST_API_PORT=9000`).

#### 🔧 Development Server

```bash
fastapi dev main.py --port 9000
```

#### 🚀 Production Server

```bash
fastapi run main.py --port 9000
```

> [!IMPORTANT]
> ✅ This ensures both APIs can run concurrently without port conflicts.

### 7. Access the API

Visit: [http://localhost:9000/docs](http://localhost:9000/docs)
This opens the interactive **Swagger UI** for testing endpoints.

## 📝 License

This project is licensed under the [MIT License](https://github.com/dileepadev/cinewave-demo-agent-api/blob/main/LICENSE)
