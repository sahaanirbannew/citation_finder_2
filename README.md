# Citation Finder 2

Citation Finder 2 is a FastAPI-based web application that leverages the Google GenAI SDK to automatically find the correct, official Indian Kanoon judgment links for legal cases based on a user's free-form description.

## Features
- **Intelligent Query Generation:** Uses an LLM to extract case and court names and convert them into an optimized Google Search query.
- **Reliable Google Searching:** Integrates with SerpApi to execute Google searches safely, querying for up to 20 links (in two batches of 10).
- **Domain Normalization:** Automatically recognizes and sanitizes alternative domains (like `future.indiankanoon.org`) to valid root links.
- **Parallel Processing:** Scrapes multiple candidate URLs concurrently for maximum speed.
- **100% Match Verification:** Employs an LLM to semantically verify that the scraped court judgment precisely matches the user's description.
- **Real-Time Streaming:** Uses Server-Sent Events (SSE) to stream live progress directly to the frontend UI, including a live updating timer.
- **Beautiful UI:** Provides a clean, responsive interface matching the requested blue, white, and yellow color scheme.

## Installation

1. Clone or navigate into this directory.
2. Ensure you have Python 3.9+ installed.
3. Install the dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Configure your environment variables. You must provide a valid `GEMINI_API_KEY` inside `.env`:
   ```env
   GEMINI_API_KEY=your_google_api_key_here
   GEMINI_MODEL=gemini-2.5-flash
   ```

## Running the Application

Start the FastAPI application natively using `uvicorn`:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Once running, navigate to `http://localhost:8000` in your web browser to access the graphical user interface.
