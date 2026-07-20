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
            <br />
            {it.summary}
          </p>
        ))}
    </>
  );
}

export default function NewsPanel({ news }) {
  if (!news) return null;
  return (
    <div className="news">
      <Section title="Investing.com — Top Topics" items={news.investing} />
      <Section title="Yahoo Finance — Top Topics" items={news.yahoo} />
    </div>
  );
}

