# API Documentation

The Citation Finder 2 application exposes a dedicated backend endpoint that processes case descriptions and returns Server-Sent Events (SSE).

## `POST /api/search`

This endpoint accepts a JSON payload containing the user's free-text case description, and returns an `application/x-ndjson` stream containing real-time logs and the final matched citation.

### Request Body

```json
{
  "search_string": "State of Haryana v. Bhajan Lal\nCourt: Supreme Court of India\nDescription: Laid down illustrative guidelines for quashing of FIR..."
}
```

### Response Format Stream (Newline-Delimited JSON)

The server yields multiple individual JSON strings separated by newlines representing the progression of the backend agent.

**Log Event:**
```json
{"type": "log", "message": "Extracting search terms from description..."}
```

**Success Event (The matched link):**
```json
{"type": "link", "url": "https://indiankanoon.org/doc/850589/"}
```

**Terminal Event (End of stream):**
```json
{"type": "complete", "status": "success"}
```
*(Status can be `success`, `not_found`, or `error`)*

---

## Example Usage (Python Client)

To consume this endpoint programmatically, you must read the HTTP response as a stream using a library like `requests`. 
Because the application yields SSE JSON strings, you iterate over the lines.

### `test_client.py`

```python
import requests
import json
import sys

def find_citation():
    url = "http://localhost:8000/api/search"
    
    payload = {
        "search_string": (
            "State of Haryana v. Bhajan Lal\n"
            "Court: Supreme Court of India\n"
            "Description: Laid down illustrative guidelines for quashing of FIR..."
        )
    }
    
    print("Initiating Search...")
    try:
        # stream=True is required to see events as they are generated
        with requests.post(url, json=payload, stream=True) as response:
            response.raise_for_status()
            
            for line in response.iter_lines():
                if line:
                    decoded_line = line.decode('utf-8')
                    try:
                        data = json.loads(decoded_line)
                        if data.get("type") == "log":
                            print(f"[LOG] {data.get('message')}")
                        elif data.get("type") == "link":
                            print(f"\n[SUCCESS] found perfect match: {data.get('url')}\n")
                        elif data.get("type") == "error":
                            print(f"\n[ERROR] {data.get('message')}\n")
                        elif data.get("type") == "complete":
                            print(f"[STATUS] finished with state: {data.get('status')}")
                    except json.JSONDecodeError:
                        print("Failed to parse event:", decoded_line)
                        
    except Exception as e:
        print("Failed to connect to the server:", str(e))

if __name__ == "__main__":
    find_citation()
```

### Instructions to Run
Assuming your server is running (`uvicorn main:app`), simply execute the test snippet:
```bash
python test_client.py
```
