#!/bin/bash
# Startup script for India Market Intelligence Dashboard
# Runs both FastAPI backend and Streamlit frontend

echo "Starting India Market Intelligence Dashboard..."

# Start FastAPI backend in background
echo "Starting FastAPI backend on port ${PORT:-8000}..."
uvicorn backend.api.main:app --host 0.0.0.0 --port ${PORT:-8000} &
FASTAPI_PID=$!

# Wait a moment for backend to start
sleep 3

# Start Streamlit frontend
echo "Starting Streamlit frontend on port ${STREAMLIT_PORT:-8501}..."
streamlit run streamlit_app.py \
    --server.port ${STREAMLIT_PORT:-8501} \
    --server.address 0.0.0.0 \
    --server.headless true \
    --browser.gatherUsageStats false \
    &
STREAMLIT_PID=$!

echo "Dashboard running!"
echo "  API: http://localhost:${PORT:-8000}"
echo "  UI:  http://localhost:${STREAMLIT_PORT:-8501}"

# Wait for any process to exit
wait -n $FASTAPI_PID $STREAMLIT_PID

# If one exits, kill the other
kill $FASTAPI_PID $STREAMLIT_PID 2>/dev/null
