import React, { useState } from "react";

function Section({ title, items }) {
  // Normalize text for comparison: decode HTML entities, remove punctuation, collapse whitespace
  const normalizeText = (text) => {
    if (!text) return "";
    // Decode HTML entities by creating a temporary element
    const tempDiv = document.createElement("div");
    tempDiv.innerHTML = text;
    const decoded = tempDiv.textContent || tempDiv.innerText || "";
    // Remove punctuation and collapse whitespace
    return decoded.replace(/[^\w\s]/g, " ").replace(/\s+/g, " ").trim();
  };

  return (
    <>
      <h3>{title}</h3>
      {(!items || items.length === 0) && <p>No items.</p>}
      {items &&
        items.map((it, i) => {
          // Only show summary if it's different from the title
          const titleText = it.title || "";
          const summaryText = it.summary || "";
          const showSummary = summaryText && normalizeText(summaryText) !== normalizeText(titleText);

          return (
            <p key={i} style={{ marginBottom: 20 }}>
              <a href={it.link} target="_blank" rel="noreferrer">
                {titleText}
              </a>
              {typeof it.popularity === "number" && (
                <span className="badge" style={{ marginLeft: 6 }}>
                  🔥 {it.popularity}
                </span>
              )}
              {showSummary && (
                <>
                  <br />
                  {summaryText}
                </>
              )}
            </p>
          );
        })}
    </>
  );
}

const CATEGORY_TAG = { world: "\u{1F30D} World", crypto: "\u20BF Crypto" }; // stocks: no tag

function CategoryTag({ category }) {
  const tag = CATEGORY_TAG[category];
  return tag ? <span className="news-tag">{tag}</span> : null;
}

// "+N related": same-theme stories folded into this one (jobs/notify.py top_news).
function RelatedNote({ related }) {
  const [open, setOpen] = useState(false);
  if (!related || related.length === 0) return null;
  return (
    <>
      {" "}
      <button type="button" className="related-btn" onClick={() => setOpen(!open)}>
        +{related.length} related {open ? "▴" : "▾"}
      </button>
      {open && (
        <ul className="related-list">
          {related.map((r, i) => (
            <li key={i}>
              <a href={r.link} target="_blank" rel="noreferrer">{r.title}</a>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

// Copy-to-clipboard button; shows "Copied" for 1.5 s.
function CopyButton({ text }) {
  const [done, setDone] = useState(false);
  const copy = () => {
    navigator.clipboard
      .writeText(text)
      .then(() => {
        setDone(true);
        setTimeout(() => setDone(false), 1500);
      })
      .catch(() => {});
  };
  return (
    <button type="button" className="copy-btn" onClick={copy}>
      {done ? "Copied ✓" : "Copy"}
    </button>
  );
}

// Thai Facebook / TikTok drafts from the same AI call; copy and post by hand.
function SocialDrafts({ social }) {
  const script = social.tiktok_script || {};
  const scriptText = [
    "Hook (0-3 s): " + (script.hook || ""),
    ...(script.points || []).map((p, i) => `Point ${i + 1}: ${p}`),
    "Ending: " + (script.outro || ""),
  ].join("\n");
  return (
    <details className="social-drafts">
      <summary>Social post drafts (Thai) · AI, check before posting</summary>
      <div className="social-head">
        <b>Facebook</b>
        <CopyButton text={social.facebook || ""} />
      </div>
      <pre>{social.facebook}</pre>
      <div className="social-head">
        <b>TikTok: on-screen script</b>
        <CopyButton text={scriptText} />
      </div>
      <pre>{scriptText}</pre>
      <div className="social-head">
        <b>TikTok: caption</b>
        <CopyButton text={social.tiktok_caption || ""} />
      </div>
      <pre>{social.tiktok_caption}</pre>
    </details>
  );
}

// AI summaries (jobs/ai_news.py): 1) a brief across all ranked stories,
// 2) a short summary under each of the top 10.
function AiNews({ ai }) {
  const stories = ai.stories || [];
  const detailed = stories.filter((s) => s.summary);
  const rest = stories.filter((s) => !s.summary);
  return (
    <>
      {ai.brief && ai.brief.length > 0 && (
        <div className="ai-brief">
          <h3>
            Today in brief{" "}
            <span style={{ fontWeight: 400, color: "var(--muted)" }}>
              · AI, from the top {stories.length} stories; numbers = story ranks below
            </span>
          </h3>
          <ul>
            {ai.brief.map((b, i) => <li key={i}>{b}</li>)}
          </ul>
          {ai.takeaway && <div><b>Takeaway:</b> {ai.takeaway}</div>}
        </div>
      )}
      <h3>Top {detailed.length} stories (AI summary)</h3>
      <ol className="ai-stories">
        {detailed.map((s) => (
          <li key={s.rank}>
            <CategoryTag category={s.category} />
            <a href={s.link} target="_blank" rel="noreferrer">{s.title}</a>{" "}
            <span className="muted" style={{ fontSize: 11 }}>({(s.sources || []).slice(0, 3).join(", ")})</span>
            <RelatedNote related={s.related} />
            {s.basis !== "article" && (
              <span
                className="ai-basis"
                title="The article could not be read (blocked or paywalled); this summary is from the headline and RSS text only"
              >
                headline only
              </span>
            )}
            <p>{s.summary}</p>
          </li>
        ))}
      </ol>
      {rest.length > 0 && (
        <p>
          Also in the brief:{" "}
          {rest.map((s, i) => (
            <span key={s.rank}>
              {i > 0 && " · "}
              {s.rank}. <CategoryTag category={s.category} />
              <a href={s.link} target="_blank" rel="noreferrer" style={{ fontWeight: 400 }}>{s.title}</a>
            </span>
          ))}
        </p>
      )}
      <p style={{ fontSize: 11 }}>
        AI summaries ({ai.model || "Google Gemini"}, {ai.generated_at}) can contain mistakes; open the story to check.
      </p>
      {ai.social && ai.social.facebook && <SocialDrafts social={ai.social} />}
    </>
  );
}

export default function NewsPanel({ news }) {
  if (!news) return null;

  // Prefer per-source sections; fall back to legacy investing/yahoo keys.
  const sections =
    news.sections && news.sections.length
      ? news.sections
      : [
          { source: "Investing.com", items: news.investing },
          { source: "Yahoo Finance", items: news.yahoo },
        ];

  return (
    <div className="news">
      {news.ranking && (
        <p style={{ fontSize: 11, color: "var(--muted)" }}>
          Ranked by {news.ranking}
        </p>
      )}
      {news.ai && news.ai.stories && news.ai.stories.length > 0 && <AiNews ai={news.ai} />}
      {sections.map((sec) => (
        <Section
          key={sec.source}
          title={`${sec.source} — Top Topics`}
          items={sec.items}
        />
      ))}
    </div>
  );
}
