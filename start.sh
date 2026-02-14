#!/bin/bash
# Startup script for India Market Intelligence Dashboard
# Runs both FastAPI backend and Streamlit frontend
#
# On Railway: PORT is set by Railway (public-facing port).
#   - Streamlit runs on $PORT (public)
#   - FastAPI runs on 8000 (internal only)
# Locally: defaults to FastAPI=8000, Streamlit=8501

echo "Starting India Market Intelligence Dashboard..."

# FastAPI always runs on internal port 8000
FASTAPI_PORT=8000

echo "Starting FastAPI backend on port ${FASTAPI_PORT}..."
uvicorn backend.api.main:app --host 0.0.0.0 --port ${FASTAPI_PORT} &
FASTAPI_PID=$!

# Wait for backend to start
sleep 3

# Streamlit gets the public PORT on Railway, or 8501 locally
STREAMLIT_PORT=${PORT:-8501}

# Tell Streamlit where the API is
export API_BASE_URL="http://localhost:${FASTAPI_PORT}"

echo "Starting Streamlit frontend on port ${STREAMLIT_PORT}..."
streamlit run streamlit_app.py \
    --server.port ${STREAMLIT_PORT} \
    --server.address 0.0.0.0 \
    --server.headless true \
    --browser.gatherUsageStats false \
    &
STREAMLIT_PID=$!

echo "Dashboard running!"
echo "  API (internal): http://localhost:${FASTAPI_PORT}"
echo "  UI (public):    http://localhost:${STREAMLIT_PORT}"

# Wait for any process to exit
wait -n $FASTAPI_PID $STREAMLIT_PID

# If one exits, kill the other
kill $FASTAPI_PID $STREAMLIT_PID 2>/dev/null
