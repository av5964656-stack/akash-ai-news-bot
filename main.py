import os
import requests
import json
import time

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")

MODEL = "meta-llama/llama-3.3-70b-instruct"


def ask_json(prompt):
  headers = {
      "Authorization": f"Bearer {OPENROUTER_API_KEY}",
      "Content-Type": "application/json",
  }
  payload = {
      "model": MODEL,
      "messages": [{"role": "user", "content": prompt}],
  }
  for _ in range(3):
    try:
      response = requests.post(
          "https://openrouter.ai/api/v1/chat/completions",
          headers=headers,
          json=payload,
      )
      response.raise_for_status()
      r = (
          response.json()["choices"][0]["message"]["content"]
          .strip()
          .strip('"')
      )
      if r.startswith("json"):
        t = r[4:]
      else:
        t = r
      return json.loads(t)
    except Exception as e:
      print("retry", e)
      time.sleep(3)
  raise RuntimeError("OpenRouter failed")
