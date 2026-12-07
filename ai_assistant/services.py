
import os
from google import genai

API_KEY = os.getenv("GEMINI_API_KEY")

client = genai.Client(api_key=API_KEY)


def ask_gemini(message):
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=message
    )

    return response.text
