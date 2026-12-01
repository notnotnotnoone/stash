"""Generate pre-computed embeddings for demo data.

Run this once to create demo_embeddings.json, which bundles the embeddings
so users don't need an OpenAI API key to try the demo.
"""

import json
from pathlib import Path

from demo import demo_seed
import stash.db as db

OUTPUT_FILE = Path(__file__).parent / "demo_embeddings.json"


def main():
    print("Generating embeddings for demo data...")
    
    embeddings = {}
    
    for box in demo_seed.BOXES:
        for item in box["items"]:
            text = db.embed_text(item["name"], item.get("attributes", []))
            print(f"  Embedding: {item['name']}")
            vec = db.embed(text)
            key = f"{box['box_id']}:{item['name']}"
            embeddings[key] = vec
    
    with open(OUTPUT_FILE, "w") as f:
        json.dump(embeddings, f)
    
    print(f"\nSaved {len(embeddings)} embeddings to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
