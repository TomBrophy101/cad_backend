# Clone Catcher — Detection API (`cad_backend`)

FastAPI back-end service for **Clone Catcher**, a cloud-native account impersonation and clone detection platform. Evaluates candidate accounts against existing identities using Unicode homoglyph normalization, credential fingerprinting, and IP/User-Agent telemetry scoring.

## Live Deployment & Companion Repositories

- **Live API & Swagger Docs:** `[https://cad-backend-tb.onrender.com/docs](https://cad-backend-tb.onrender.com/docs)`
- **Front-End Console (`cad_frontend`):** [`TomBrophy101/cad_frontend`](https://github.com/TomBrophy101/cad_frontend) (`[https://cad-frontend-1rw7.onrender.com](https://cad-frontend-1rw7.onrender.com)`)
- **Cloud Deployment & IaC (`cad_deployment`):** [`TomBrophy101/cad_deployment`](https://github.com/TomBrophy101/cad_deployment)

## Local Setup & Testing

```bash
# Create and activate a virtual environment (Debian/Ubuntu)
apt update -y && apt install -y python3.15-venv
python3.15 -m venv venv
source venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Run static linting and automated pytest suite
flake8 app tests
pytest -v tests

# Start the local development server
uvicorn app.main:app --reload