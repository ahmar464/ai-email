"use client";

export function Tabs({
  tabs,
  active,
  onChange,
}: {
  tabs: { key: string; label: string }[];
  active: string;
  onChange: (key: string) => void;
}) {
  return (
    <div style={{ display: "flex", gap: 8, borderBottom: "1px solid #222" }}>
      {tabs.map((t) => (
        <button
          key={t.key}
          onClick={() => onChange(t.key)}
          style={{
            padding: "8px 12px",
            borderBottom:
              active === t.key ? "2px solid #4ade80" : "2px solid transparent",
            color: active === t.key ? "#e5e7eb" : "#9ca3af",
            fontWeight: 600,
          }}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}
