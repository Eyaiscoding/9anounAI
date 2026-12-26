"""
Simple server launcher script
Run this after ingesting data
"""
import sys
import uvicorn
from app.config import settings

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

if __name__ == "__main__":
    print("=" * 60)
    print("🏛️  QanounAI Legal API Server")
    print("=" * 60)
    print(f"Server: http://{settings.api_host}:{settings.api_port}")
    print(f"Swagger Docs: http://{settings.api_host}:{settings.api_port}/docs")
    print(f"Ollama: {settings.ollama_base_url}")
    print("=" * 60)
    print("\nStarting server...\n")
    
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.api_reload,
        log_level=settings.log_level.lower(),
        access_log=False
    )
