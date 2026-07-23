import React from "react";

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
