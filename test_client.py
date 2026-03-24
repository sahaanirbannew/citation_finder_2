import requests
import json

def find_citation():
    url = "http://localhost:8000/api/search"
    
    payload = {
        "search_string": (
            "State of Haryana v. Bhajan Lal\n"
            "Court: Supreme Court of India\n"
            "Description: Laid down illustrative guidelines for quashing of FIR/criminal proceedings under Section 482 Cr.P.C. or Article 226 of the Constitution."
        )
    }
    
    print("Initiating Search (Connecting to", url, ")...")
    try:
        # stream=True allows us to read Server-Sent Events iteratively
        with requests.post(url, json=payload, stream=True) as response:
            response.raise_for_status()
            
            for line in response.iter_lines():
                if line:
                    decoded_line = line.decode('utf-8')
                    try:
                        data = json.loads(decoded_line)
                        if data.get("type") == "log":
                            print(f" > {data.get('message')}")
                        elif data.get("type") == "link":
                            print(f"\n[🎯 SUCCESS] 100% Match Identified: {data.get('url')}\n")
                        elif data.get("type") == "error":
                            print(f"\n[❌ ERROR] {data.get('message')}\n")
                        elif data.get("type") == "complete":
                            print(f"--- Search Complete (Status: {data.get('status')}) ---")
                    except json.JSONDecodeError:
                        print("Failed to parse event:", decoded_line)
                        
    except Exception as e:
        print("Failed to connect to the server. Is it running? Error:", str(e))

if __name__ == "__main__":
    find_citation()
