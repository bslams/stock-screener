import React from "react";

function Section({ title, items }) {
  return (
    <>
      <h3>{title}</h3>
      {(!items || items.length === 0) && <p>No items.</p>}
      {items &&
        items.map((it, i) => (
          <p key={i}>
            <a href={it.link} target="_blank" rel="noreferrer">
              {it.title}
            </a>
            {typeof it.popularity === "number" && (
              <span className="badge" style={{ marginLeft: 6 }}>
                🔥 {it.popularity}
              </span>
            )}
            <br />
            {it.summary}
          </p>
        ))}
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
