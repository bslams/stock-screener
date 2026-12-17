# Instagram setup (posts, Reels, Stories)

## What goes to Instagram

Once `INSTAGRAM_USER_ID` is set, every job that posts to Facebook also posts to Instagram:

| Facebook output | Instagram output | Code |
|---|---|---|
| Text post **with a card image** (news, market, movers, quote, concept, proof, ...) | Photo post (same caption) + photo **Story** | `fb_post.publish` |
| Text post **without** an image | Skipped. Instagram has no text-only posts | `fb_post.publish` |
| Reel + Story (market / topic / quote / concept / results ... videos) | **Reel** (`ig_reel`) + **Story** (`ig_story`) | `video_post.publish` |
| Long video teaser (story, weekly, proof-long, concept-long, house roundup) | Teaser as a **Reel** (`instagram`) | `weekly_video.teaser_posts`, `story_video` |

Repeat check: each Instagram post leaves a mark in Upstash Redis (`stock-screener:ig-posted:<kind>:<date line>`), so a rerun skips what is already up. `--force` posts again.
If `INSTAGRAM_USER_ID` is empty, Instagram is skipped with a log line and nothing fails.

## Setup

Goal: two values for `jobs/ig_post.py`:

| Value | Looks like | Where it goes |
|---|---|---|
| `INSTAGRAM_USER_ID` | `17841400000000000` | GitHub secret + `.env` |
| `INSTAGRAM_ACCESS_TOKEN` | `EAAG...` (Page token that never expires) | GitHub secret + `.env` |

`instagram` is already in the default `*_DESTINATIONS` of the long-video jobs. If you set one of those GitHub variables yourself, add `instagram` to it.

Time needed: about 20 minutes. Do it on a computer, except Part A, which is done in the phone app.

---

## Part A: Make the IG account Professional (Instagram app on your phone)

1. Open Instagram and log in to the account the videos should go to.
2. Tap your **profile picture** (bottom right).
3. Tap **☰** (top right), then **Settings and privacy**.
4. Scroll to **For professionals** and tap **Account type and tools**.
5. Tap **Switch to professional account**, then **Continue** through the intro screens.
6. Pick a category, for example *Education* or *Financial Service*. Turn **Display on profile** off if you don't want it shown. Tap **Done**.
7. Choose **Business** and tap **Next**. Creator also works, but Business is the safer choice for the API.
8. Contact info: you can tap **Don't use my contact info**.
9. When it asks **Connect to Facebook**, tap **Connect** and choose **your Page**. If you skipped it, do Part B.

Check: your profile now has a **Professional dashboard** button.

> If the account is **Private**, make it Public first (Settings, then **Account privacy**). Professional accounts must be public.

## Part B: Link IG to the Facebook Page (computer)

Skip this part if step 9 in Part A already linked them.

1. Go to <https://www.facebook.com> and log in as the Page admin.
2. Click your profile picture (top right), then **See all profiles**, then your **Page**. You are now acting as the Page.
3. Click your profile picture again, then **Settings & privacy**, then **Settings**.
4. In the left menu, find **Linked accounts** (in the new Pages experience it is under *Permissions*, then **Linked accounts**).
5. Click **Instagram**, then **Connect account**.
6. Leave **Allow access to Instagram messages in Inbox** on and click **Continue**.
7. Log in to Instagram in the popup and click **Confirm**.

Check: go to <https://business.facebook.com>, then **Settings** (gear icon), then **Accounts**. You should see both the **Pages** entry and your **Instagram accounts** entry.

## Part C: Add Instagram to your Meta app (developers.facebook.com)

Use the same app that made your current `FACEBOOK_PAGE_ACCESS_TOKEN`.

1. Go to <https://developers.facebook.com/apps> and open your app.
2. Write down the **App ID** from the top bar.
3. Click **App settings**, then **Basic**. Next to **App secret**, click **Show**, enter your password, and copy it. Never commit this value.
4. In the left menu, click **Use cases**, then **Add use case** (in the old layout: **Add product**).
   - New layout: pick **"Manage messaging & content on Instagram"**. Choose **API setup with Facebook login**, not "Instagram login".
   - Old layout: find **Instagram Graph API** and click **Set up**.
5. Open that use case and click **Customize** (or go to **Permissions**). Click **Add** next to each of these:
   - `instagram_basic`
   - `instagram_content_publish`
   - `pages_show_list`
   - `pages_read_engagement`
   - `business_management`

   `pages_manage_posts` should already be there from the Facebook posting.
6. Keep the app in **Development mode**. You don't need to change anything; this is just how to check it:
   - **New dashboard**: the status next to the app name at the top says **Unpublished**, and the left menu has a **Publish** item you have **not** clicked. Unpublished means Development mode.
   - **Old dashboard**: the top bar has an **App Mode** switch showing **Development** (the other option is **Live**).

   In Development mode these permissions work for anyone with a role on the app, and you are the admin. You don't need App Review. **Don't publish the app or switch it to Live**, because that would require App Review for the Instagram permissions.

> If your personal FB account isn't an admin of the app, add it under **App roles**, then **Roles**, then **Add people**, as an **Administrator**.

## Part D: Get a short-lived token (Graph API Explorer)

1. Go to <https://developers.facebook.com/tools/explorer>.
2. On the right side:
   - **Meta App**: pick your app.
   - **User or Page**: **User Token**.
   - **Permissions**: use **Add a permission** to tick all of these:
     `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `instagram_basic`,
     `instagram_content_publish`, `business_management`
3. Click **Generate Access Token**. A Facebook popup opens. This popup is where most mistakes happen:
   - On the **"Choose the Pages"** screen, select **Opt in to current Pages only** and tick **your Page**.
   - On the **"Choose the Instagram accounts"** screen, tick **your IG account**. If you skip this, the token can't post to IG.
   - On the **"Choose the businesses"** screen, tick your business, or skip it if you don't have one.
   - Leave every permission switch **on**. Click **Save**, then **Got it**.
4. Copy the long token in the **Access Token** box. It starts with `EAA...` and is valid for about 1 hour, so do Part E right away.

Quick check: in the Explorer query box, type
`me/accounts?fields=name,instagram_business_account{id,username}` and click **Submit**.
Your Page should appear with an `instagram_business_account` entry. If it doesn't, go back to Part A or Part B.

## Part E: Run the helper (it gets everything for you)

In the repo folder:

```powershell
python -m jobs.ig_post --setup --app-id <APP_ID> --app-secret <APP_SECRET> --token <SHORT_TOKEN>
```

It does the following:
1. Exchanges the short token for a 60-day user token.
2. Uses that to get the **Page token that never expires**.
3. Reads the **Instagram user id** linked to the Page.
4. Checks the token's permissions and whether it expires, and tests that publishing access works.

Good output looks like this:

```
1) long-lived user token: OK

2) Page: My Page (id 1234567890)
   Instagram: @myig (id 17841400000000000)
   token expires: never
   missing permissions: none
   publish check: OK

   --- put these in GitHub Secrets / .env ---
   FACEBOOK_PAGE_ID=1234567890
   INSTAGRAM_USER_ID=17841400000000000
   INSTAGRAM_ACCESS_TOKEN=EAAG...
```

If it reports errors, see Troubleshooting below.

<details><summary>Doing it by hand instead (browser)</summary>

1. 60-day user token:
   `https://graph.facebook.com/v21.0/oauth/access_token?grant_type=fb_exchange_token&client_id=APP_ID&client_secret=APP_SECRET&fb_exchange_token=SHORT_TOKEN`
   Copy the `access_token` from the reply.
2. Page token and IG id:
   `https://graph.facebook.com/v21.0/me/accounts?fields=id,name,access_token,instagram_business_account{id,username}&access_token=LONG_USER_TOKEN`
3. Check the token:
   `https://graph.facebook.com/v21.0/debug_token?input_token=PAGE_TOKEN&access_token=APP_ID|APP_SECRET`
   You want `expires_at: 0` and `instagram_content_publish` in `scopes`.
</details>

## Part F: Save the values

### GitHub
1. Open the repo **bslams/stock-screener**, then **Settings**, then **Secrets and variables**, then **Actions**.
2. On the **Secrets** tab, click **New repository secret** and add:
   - `INSTAGRAM_USER_ID` = the `1784...` id
   - `INSTAGRAM_ACCESS_TOKEN` = the Page token from Part E
3. Variables: you don't need to change anything. `instagram` is in the defaults. If you have set `STORY_DESTINATIONS`, `WEEKLY_VIDEO_DESTINATIONS`, `PROOF_LONG_DESTINATIONS`, `CONCEPT_LONG_DESTINATIONS` or `HOUSE_ROUNDUP_DESTINATIONS` yourself on the **Variables** tab, add `instagram` to each of them.

Every posting workflow in `.github/workflows/` already passes both values to its job.

> Optional: the new Page token also works for Facebook. You can replace `FACEBOOK_PAGE_ACCESS_TOKEN` with it and leave `INSTAGRAM_ACCESS_TOKEN` empty, because the code falls back to the FB token.

### Local `.env`
```
INSTAGRAM_USER_ID=17841400000000000
INSTAGRAM_ACCESS_TOKEN=EAAG...
```

## Part G: Test

```powershell
python -m jobs.story_video --dry-run              # makes the video; check [instagram] in out/story/story.txt
python -m jobs.story_video --only instagram       # real Reel on IG; prints the permalink
python -m jobs.story_video --list                 # the story now lists instagram
```

Or in GitHub, go to **Actions**, open the story workflow, and click **Run workflow** to run it from GitHub.

## Troubleshooting

| Message | Cause | Fix |
|---|---|---|
| `no Instagram linked` / no `instagram_business_account` | IG isn't a Professional account, or isn't linked to the Page | Part A, then Part B |
| `missing permissions: instagram_content_publish` | The permission wasn't added to the app, or was unticked in the popup | Part C step 5, then Part D again |
| `(#10) Application does not have permission` | The IG account wasn't ticked in the popup | Part D step 3, second screen |
| `(#190) Error validating access token` | The short token expired after 1 hour, or your password changed | Part D again |
| `(#200) ... not authorized` | Your FB user has no role on the app | Part C note (App roles) |
| `Instagram couldn't process the video: ERROR` | The video doesn't meet IG's format rules | It must be mp4 H.264/AAC, 9:16, 3–90 s. `STORY_TEASER_SECONDS` defaults to 88. |
| `(#9) ... rate limit` | You posted more than 50 Reels in 24 hours | Wait a day |

The Page token stays valid until you change your FB password, remove the app, or lose admin rights on the Page. If any of these happen, redo Parts D–F.
