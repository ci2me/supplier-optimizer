# Supplier Optimizer

Web app that finds the **cheapest way to buy a required number of units** across suppliers, within **budget**, **quality**, and **delivery** limits. Built with Flask, Pyomo, and GLPK.

## Problem

You need **N units**. Each supplier offers:

| Field | Description |
|-------|-------------|
| Name | Supplier label |
| Unit price | Cost per unit (€) |
| Units available | Maximum you can buy from them |
| Delivery days | Lead time |
| Quality score | 0–10 rating |

Constraints:

- **Units required** — total units purchased ≥ N
- **Budget** — total spend ≤ budget
- **Min. average quality** — weighted mean quality of units purchased ≥ threshold
- **Max delivery** — only suppliers who deliver within N days can be used

The solver **minimises total cost** by choosing how many units to buy from each supplier (integer allocation).

When no plan exists (e.g. budget €500 but 10 units cost at least €2,500), the API returns a **plain-language explanation** of which constraint is blocking a solution.

## Stack

- **Backend:** Python 3.11+, Flask
- **Optimisation:** Pyomo + [GLPK](https://www.gnu.org/software/glpk/)
- **Frontend:** HTML + plain CSS (no build step)
- **Deploy:** Render or Railway (Gunicorn)

## Project structure

```
supplier-optimizer/
├── app.py              # Flask routes
├── solver.py           # Pyomo model
├── templates/
│   └── index.html
├── static/
│   └── style.css
├── requirements.txt
└── README.md
```

## Local setup

### 1. Install GLPK

GLPK must be on your `PATH` so Pyomo can call it.

**Windows (winget):**

```powershell
winget install GnuWin32.Glpk
```

Or install via [MSYS2](https://www.msys2.org/) / WSL and ensure `glpsol` is available.

**macOS:**

```bash
brew install glpk
```

**Linux (Debian/Ubuntu):**

```bash
sudo apt-get install glpk-utils
```

Verify:

```bash
glpsol --version
```

### 2. Python environment

```bash
cd supplier-optimizer
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Run

```bash
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

Production-style:

```bash
gunicorn app:app --bind 0.0.0.0:$PORT
```

## API

`POST /api/solve`

```json
{
  "units_required": 10,
  "budget": 5000,
  "min_avg_quality": 7,
  "max_delivery_days": 14,
  "suppliers": [
    {
      "name": "Supplier A",
      "unit_price": 200,
      "units_available": 5,
      "delivery_days": 10,
      "quality_score": 8.5
    }
  ]
}
```

**200** — feasible optimum; **422** — infeasible (response includes a `message` explaining why, e.g. budget too low).

## Deploy on Render

1. Push this folder to a GitHub repo.
2. [Render](https://render.com) → **New Web Service** → connect repo.
3. Settings:
   - **Build command:** `pip install -r requirements.txt && apt-get update && apt-get install -y glpk-utils` (use Render’s native environment or a `Dockerfile` if you prefer).
   - **Start command:** `gunicorn app:app --bind 0.0.0.0:$PORT`
   - **Environment:** `PORT` is set by Render automatically.

For GLPK on Render, a small **Dockerfile** is often easiest:

```dockerfile
FROM python:3.12-slim
RUN apt-get update && apt-get install -y glpk-utils && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD gunicorn app:app --bind 0.0.0.0:${PORT:-5000}
```

## Deploy on Railway

1. Push to GitHub.
2. [Railway](https://railway.app) → **New Project** → deploy from repo.
3. Add a `Dockerfile` (as above) or use Nixpacks with a `nixpacks.toml` that installs `glpk`.
4. Set start command: `gunicorn app:app --bind 0.0.0.0:$PORT`.

## Model notes

- Decision variables `q[i]` — integer units bought from supplier *i* (0 … units available).
- Binary `y[i]` — 1 if supplier *i* is used (links delivery and capacity).
- Objective: minimise `Σ unit_price[i] · q[i]`.
- Demand: `Σ q[i] ≥ units_required`.
- Budget: `Σ unit_price[i] · q[i] ≤ budget`.
- Quality: `Σ (quality[i] − min_avg) · q[i] ≥ 0` (weighted average quality ≥ min).
- Delivery: if `q[i] > 0`, supplier *i* must deliver within `max_delivery_days`.

## License

MIT — use and adapt freely.
