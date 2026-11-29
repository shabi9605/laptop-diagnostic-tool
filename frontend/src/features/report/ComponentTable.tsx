import type { AikenComponent } from "../../types";

const TONE: Record<string, string> = { Working: "ok", Failed: "bad" };
const LABEL: Record<string, string> = { "Not Applicable": "Not tested" };

export function ComponentTable({ components }: { components: AikenComponent[] }) {
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label="Component list">
      <table>
        <thead><tr>
          <th scope="col">Category</th><th scope="col">Component</th><th scope="col">Size</th>
          <th scope="col">Speed</th><th scope="col">Details</th><th scope="col">Test</th>
        </tr></thead>
        <tbody>{components.map((c, i) => (
          <tr key={i}>
            <th scope="row">{c.Category}</th>
            <td>
              {[c.Manufacturer, c.Model].filter(Boolean).join(" · ") || "–"}
              {c.Serial && <div className="mono muted">{c.Serial}</div>}
            </td>
            <td className="num">{c.Size || "–"}</td>
            <td className="num">{c.Speed || "–"}</td>
            <td>{[c.Info1, c.Info2, c.Info3].filter(Boolean).map((t) => <div key={t}>{t}</div>)}</td>
            <td>
              <span className={`badge ${TONE[c.Tested] ?? ""}`}>{LABEL[c.Tested] ?? c.Tested}</span>
              {c.TestComment && <div className="muted small">{c.TestComment}</div>}
            </td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}
