# Setup

## Google Gemini API key (AI text + TTS voice)

Every job uses one Gemini API key from Google AI Studio for the AI text (`GEMINI_MODEL`, default `gemini-flash-latest`) and for the Thai TTS voice in the videos. There are two optional backup keys, `GEMINI_API_KEY_2` and `GEMINI_API_KEY_3`. When the first key's quota refuses a request (HTTP 429), the request is sent again with the second key, then the third (`jobs/ai_news.py`).

### 1. Create the key

1. Open https://aistudio.google.com and sign in with a Google account.
   - For each backup key (`GEMINI_API_KEY_2`, `GEMINI_API_KEY_3`), use a **different Google account**. The quota counts per project, so each key brings its own free quota.
2. Accept the terms the first time you sign in.
3. Click **Get API key** in the left sidebar (or go to https://aistudio.google.com/apikey).
4. Click **Create API key**. When it asks for a project, choose **Create API key in new project**, or pick an existing Google Cloud project.
5. Copy the key. Older keys start with `AIza...` and newer ones with `AQ.`; both work. Keep it private: never commit it and never paste it into chats or issues.

Do **not** enable billing on that project. Without billing the key stays on the free tier and nothing can be charged.

### 2. Free TTS quota

Each TTS model allows **10 requests per day per project** on the free tier. The count resets at midnight Pacific time, which is 15:00 Thailand time in winter. The video jobs try the models in this order (`TTS_MODELS` in `jobs/market_video.py`), and every one of them is free:

| Model | Free tier |
|---|---|
| `gemini-2.5-flash-preview-tts` | 10 requests/day |
| `gemini-3.8-flash-tts` | 10 requests/day |
| `gemini-3.1-flash-tts-preview` | 10 requests/day |
| `gemini-3.8-flash-lite-tts` | 10 requests/day |
| `gemini-2.5-pro-preview-tts` | paid only, not used |

A video uses about 5 to 7 requests, one per spoken part. See `docs/post-schedule.md` for how the daily quota is shared between the videos.

Optional GitHub variables: `VIDEO_TTS_MODEL` (a model to try first), `VIDEO_TTS_VOICE` (default `Charon`) and `VIDEO_TTS_SPEED` (default `1.5`).

### 3. Add the key for local runs

Copy `.env.example` to `.env` (it is gitignored) and fill in:

```
GEMINI_API_KEY=your first key
GEMINI_API_KEY_2=key from the second account (optional)
GEMINI_API_KEY_3=key from the third account (optional)
```

`jobs/config.py` loads `.env` automatically.

### 4. Add the key to GitHub Actions

The workflows read `secrets.GEMINI_API_KEY`, `secrets.GEMINI_API_KEY_2` and `secrets.GEMINI_API_KEY_3`. Add them in either of two ways:

- **Website:** go to the repo, then **Settings → Secrets and variables → Actions → New repository secret**. Use the name `GEMINI_API_KEY` (or `GEMINI_API_KEY_2` / `GEMINI_API_KEY_3`), paste the key, and save.
- **Terminal**, from the repo folder. It asks you to paste the key, so the key stays out of your shell history:

  ```
  gh secret set GEMINI_API_KEY
  gh secret set GEMINI_API_KEY_2
  gh secret set GEMINI_API_KEY_3
  ```

### 5. Check that it works

- In AI Studio, open **Create prompt**, choose a TTS model (or **Generate speech**), type a short Thai sentence and click **Run**. If you hear audio, the key's project can use TTS.
- Run one video job locally, or start its workflow by hand, and look at its log for `got no voice (text-to-speech quota used up?)`.
- See how much of the quota each model has used under **Usage / Rate limits** in AI Studio.
