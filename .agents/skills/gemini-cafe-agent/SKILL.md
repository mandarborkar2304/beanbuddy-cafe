---
name: gemini-cafe-agent
description: Integrates the official google-genai Python SDK using gemini-2.5-flash for the BeanBuddy café pet mascot, menu recommendations, and live room sentiment. Use when implementing AI endpoints or prompt logic.
---

# Gemini API Integration Rules
1. Always use the current `google-genai` SDK (`from google import genai`), initializing `client = genai.Client()` which reads `GEMINI_API_KEY` from the environment.
2. Default model: `gemini-2.5-flash` for low-latency responses (<1.5s) suitable for real-time café chat and speech bubbles.
3. Use Pydantic `response_schema` with `application/json` when returning structured actions (e.g., `greeting`, `recommended_drink`, `assigned_table_id`, `pet_mood`).
4. Keep speech bubble responses under 25 words so they fit cleanly over 2D canvas avatars without clipping.
