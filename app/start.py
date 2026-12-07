import os
import uvicorn
from app.main import app, startup

if __name__ == "__main__":
    # Prepare schema and seed once before worker processes start.
    startup()
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000,
                workers=max(1, int(os.getenv("WEB_CONCURRENCY", "4"))))
