import logging
import json
import asyncio
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from tools import (
    extract_search_terms,
    perform_google_search,
    filter_kanoon_links,
    parallel_scrape_and_match
)

# Setup basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Citation Finder 2")

# We mount static if we need it, though currently all CSS is in index.html.
# app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")

class SearchRequest(BaseModel):
    search_string: str

@app.get("/", response_class=HTMLResponse)
async def serve_ui(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/api/search")
async def find_citation_stream(req: SearchRequest):
    """
    Stream Server-Sent Events (SSE) while processing the citation finding logic.
    """
    search_string = req.search_string

    async def event_generator():
        # A tiny wrapper to put synchronous logic in async stream
        # and provide a yield_callback.
        loop = asyncio.get_running_loop()
        import queue
        q = queue.Queue()

        def sync_log_callback(msg: str):
            q.put(msg)

        def worker():
            try:
                sync_log_callback(json.dumps({"type": "log", "message": "Extracting search terms from description..."}))
                query = extract_search_terms(search_string)
                sync_log_callback(json.dumps({"type": "log", "message": f"Generated Google query: {query}"}))
                
                for offset in [0, 10]:
                    sync_log_callback(json.dumps({"type": "log", "message": f"Executing Google search (Batch {offset//10 + 1}/2)..."}))
                    raw_links = perform_google_search(query, num_results=10, start=offset)
                    
                    if raw_links:
                        sync_log_callback(json.dumps({"type": "log", "message": "Raw results retrieved:\n" + "\n".join("  - " + link for link in raw_links)}))
                    else:
                        sync_log_callback(json.dumps({"type": "log", "message": "No raw links found in this batch."}))
                    
                    filtered_links = filter_kanoon_links(raw_links)
                    if filtered_links:
                        sync_log_callback(json.dumps({"type": "log", "message": "Valid Indian Kanoon URLs for scraping:\n" + "\n".join("  - " + link for link in filtered_links)}))
                        sync_log_callback(json.dumps({"type": "log", "message": "Starting parallel scraping and 100% semantic matching..."}))
                        
                        matched_url = parallel_scrape_and_match(search_string, filtered_links, yield_callback=sync_log_callback)
                        
                        if matched_url:
                            sync_log_callback(json.dumps({"type": "link", "url": matched_url}))
                            sync_log_callback(json.dumps({"type": "complete", "status": "success"}))
                            return
                        else:
                            sync_log_callback(json.dumps({"type": "log", "message": f"No 100% match found in batch {offset//10 + 1}."}))
                    else:
                        sync_log_callback(json.dumps({"type": "log", "message": "No valid Indian Kanoon URLs present in this batch."}))

                # Executed only if both loops exhaust without returning
                sync_log_callback(json.dumps({"type": "error", "message": "No matching cases found after evaluating top 20 candidates."}))
                sync_log_callback(json.dumps({"type": "complete", "status": "not_found"}))
                    
            except Exception as e:
                logger.error(f"Worker thread error: {e}")
                sync_log_callback(json.dumps({"type": "error", "message": str(e)}))
                sync_log_callback(json.dumps({"type": "complete", "status": "error"}))
            finally:
                q.put(None) # Sentinel

        # Run the synchronous logic in an executor thread
        task = loop.run_in_executor(None, worker)

        # Continually read from queue and yield to client
        while True:
            try:
                # Use a small sleep to prevent blocking the event loop instantly
                item = await loop.run_in_executor(None, q.get, True, 0.1)
                if item is None:
                    break
                yield f"{item}\n"
            except queue.Empty:
                await asyncio.sleep(0.01)

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
